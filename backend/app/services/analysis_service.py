import os
import uuid
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.recording import Recording, RecordingChannel, ProcessingJob, RecordingStatus, ProcessingJobStatus, ProcessingStage
from app.models.audio_segment import AudioSegment, AcousticPattern, PatternOccurrence, SegmentStatus, PatternStatus
from app.models.species import Species, ReferenceRecording
from app.models.unknown_event import UnknownEvent, UnknownEventStatus
from app.models.microphone import Microphone
from app.services.recording_service import RecordingService
from app.services.species_service import SpeciesService
from app.services.detection_service import DetectionService
from app.services.unknown_event_service import UnknownEventService
from app.services.microphone_service import MicrophoneService
from app.audio.processor import AudioProcessor
from app.audio.features import FeatureExtractor
from app.audio.segmentation import AudioSegmenter
from app.audio.spectrogram import SpectrogramGenerator
from app.recognition.engine import RecognitionEngine
from app.core.config import settings

logger = logging.getLogger(__name__)


class AnalysisService:
    """Service for processing recordings and analyzing audio."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.recording_service = RecordingService(session)
        self.species_service = SpeciesService(session)
        self.detection_service = DetectionService(session)
        self.unknown_service = UnknownEventService(session)
        self.microphone_service = MicrophoneService(session)
        self.processor = AudioProcessor()
        self.feature_extractor = FeatureExtractor(
            sample_rate=settings.TARGET_SAMPLE_RATE,
            fmin=settings.MIN_FREQUENCY,
            fmax=settings.MAX_FREQUENCY,
        )
        self.segmenter = AudioSegmenter(
            sample_rate=settings.TARGET_SAMPLE_RATE,
            min_duration=settings.MIN_EVENT_DURATION,
            max_duration=settings.MAX_EVENT_DURATION,
            silence_threshold_db=settings.SILENCE_THRESHOLD_DB,
            min_freq=settings.MIN_FREQUENCY,
            max_freq=settings.MAX_FREQUENCY,
        )
        self.spectrogram_gen = SpectrogramGenerator(
            sample_rate=settings.TARGET_SAMPLE_RATE,
        )
        self.recognition = RecognitionEngine()

    async def process_recording(self, recording_id: int, job_id: str) -> bool:
        """Process a full recording through the analysis pipeline."""
        try:
            recording = await self.recording_service.get_recording(recording_id)
            if not recording:
                logger.error(f"Recording {recording_id} not found")
                return False

            # Update status
            await self.recording_service.update_recording_status(
                recording_id, RecordingStatus.PROCESSING
            )
            await self.recording_service.update_job_progress(
                job_id, status=ProcessingJobStatus.RUNNING, stage=ProcessingStage.DECODING
            )

            # Stage 1: Decode and normalize
            audio_path = recording.file_path
            normalized_path = Path(audio_path).parent / f"{Path(audio_path).stem}_normalized.wav"

            decode_result = await self.processor.decode_audio(
                audio_path, str(normalized_path)
            )
            if not decode_result.get("success"):
                raise Exception(f"Decode failed: {decode_result.get('error')}")

            await self.recording_service.update_recording_audio_info(
                recording_id,
                duration=decode_result["duration_seconds"],
                sample_rate=decode_result["sample_rate"],
                channel_count=decode_result["channels"],
                audio_format=decode_result.get("format", "WAV"),
            )

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.NORMALIZATION, completed_stages=1, progress=12.5
            )

            # Load audio for processing
            y, sr = await self.processor.load_audio(str(normalized_path))

            # Stage 2: Split channels if multi-channel
            if decode_result["channels"] > 1:
                channel_files = await self.processor.split_channels(
                    str(normalized_path), str(Path(normalized_path).parent / "channels")
                )
                for i, ch_path in enumerate(channel_files):
                    ch_info = await self.processor.get_audio_info(ch_path)
                    await self.recording_service.create_channel(
                        recording_id, i, ch_path, ch_info["sample_rate"],
                        ch_info["duration_seconds"]
                    )

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.CHUNKING, completed_stages=2, progress=25
            )

            # Stage 3: Create overlapping chunks for long recordings
            chunks = self.segmenter.create_overlapping_chunks(y, sr)
            logger.info(f"Created {len(chunks)} chunks for recording {recording_id}")

            # Stage 4: Event detection in each chunk
            all_events = []
            for chunk in chunks:
                events = self.segmenter.detect_events(chunk["audio"], sr)
                # Adjust times to global recording time
                for event in events:
                    event["start_time"] += chunk["start_time"]
                    event["end_time"] += chunk["start_time"]
                all_events.extend(events)

            # Merge overlapping events
            merged_events = self._merge_overlapping_events(all_events)
            if not merged_events:
                # Fallback: if no distinct threshold-crossing events were detected, extract representative segments
                logger.info(f"No threshold-crossing events detected. Creating representative segments for recording {recording_id}")
                total_duration = len(y) / sr
                segment_len = min(5.0, total_duration)
                if total_duration > 0 and segment_len > 0:
                    num_samples = min(5, max(1, int(total_duration // segment_len)))
                    step = (total_duration - segment_len) / max(1, num_samples - 1) if num_samples > 1 else 0
                    for i in range(num_samples):
                        st = i * step
                        et = min(total_duration, st + segment_len)
                        merged_events.append({
                            "start_time": st,
                            "end_time": et,
                            "duration": et - st,
                            "mean_energy_db": -50.0,
                            "peak_energy_db": -40.0,
                        })
            logger.info(f"Detected {len(merged_events)} events in recording {recording_id}")

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.EVENT_DETECTION, completed_stages=3, progress=37.5
            )

            # Stage 5: Feature extraction for each event
            segments = []
            for event in merged_events:
                # Extract segment audio
                start_sample = int(event["start_time"] * sr)
                end_sample = int(event["end_time"] * sr)
                segment_audio = y[start_sample:end_sample]

                if len(segment_audio) < sr * 0.05:  # Skip very short
                    continue

                # Save segment
                segment_id = f"seg_{uuid.uuid4().hex[:12]}"
                segment_path = Path(settings.STORAGE_ROOT) / settings.SEGMENTS_PATH / f"{segment_id}.wav"
                segment_path.parent.mkdir(parents=True, exist_ok=True)

                import soundfile as sf
                sf.write(str(segment_path), segment_audio, sr)

                # Extract features
                features = self.feature_extractor.extract_all_features(segment_audio)

                # Generate spectrogram
                spec_path = segment_path.with_suffix(".png")
                self.spectrogram_gen.save_spectrogram_image(
                    segment_audio, str(spec_path), sr
                )

                # Generate embedding
                embedding = await self.recognition.embedding_generator.generate_embedding_from_array(
                    segment_audio, sr
                )

                # Create segment record
                segment = AudioSegment(
                    segment_id=segment_id,
                    recording_id=recording_id,
                    channel_index=0,  # TODO: handle multi-channel
                    start_time_seconds=event["start_time"],
                    end_time_seconds=event["end_time"],
                    duration_seconds=event["duration"],
                    file_path=str(segment_path),
                    file_size_bytes=segment_path.stat().st_size,
                    sample_rate=sr,
                    rms_level_db=event.get("mean_energy_db", -60),
                    peak_level_db=event.get("peak_energy_db", -40),
                    spectral_centroid=features.get("spectral_centroid_mean"),
                    spectral_bandwidth=features.get("spectral_bandwidth_mean"),
                    spectral_rolloff=features.get("spectral_rolloff_mean"),
                    zero_crossing_rate=features.get("zero_crossing_rate_mean"),
                    mfcc_features=features.get("mfcc", [])[:40] if features.get("mfcc") else None,
                    mel_spectrogram_path=str(spec_path),
                    status=SegmentStatus.ANALYZED,
                    embedding=embedding.tolist() if embedding is not None else None,
                    embedding_model=settings.EMBEDDING_MODEL_NAME,
                    extra_metadata={
                        "features": features,
                        "event_info": event,
                    },
                )
                self.session.add(segment)
                segments.append(segment)

            await self.session.commit()
            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.FEATURE_EXTRACTION, completed_stages=4, progress=50
            )

            # Stage 6: Embedding generation (already done above)

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.EMBEDDING_GENERATION, completed_stages=5, progress=62.5
            )

            # Stage 7: Similarity search and pattern matching
            for segment in segments:
                if segment.embedding:
                    matches = self.recognition.find_similar_patterns(segment.embedding, k=5)
                    if segment.extra_metadata is None:
                        segment.extra_metadata = {}
                    segment.extra_metadata["similarity_matches"] = matches

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.SIMILARITY_SEARCH, completed_stages=6, progress=75
            )

            # Stage 8: Clustering and Pattern Discovery
            if segments:
                embeddings = [s.embedding for s in segments if s.embedding]
                metadata = [{"segment_id": s.segment_id, "id": s.id} for s in segments if s.embedding]

                created_patterns = False
                if len(segments) >= settings.CLUSTERING_MIN_CLUSTER_SIZE and embeddings:
                    cluster_result = self.recognition.cluster_patterns(embeddings, metadata)
                    if cluster_result.get("n_clusters", 0) > 0:
                        for cluster_id in range(cluster_result["n_clusters"]):
                            cluster_indices = [
                                i for i, l in enumerate(cluster_result["labels"]) if l == cluster_id
                            ]
                            if not cluster_indices:
                                continue

                            # Get representative segment
                            rep_segment = segments[cluster_indices[0]]

                            avg_dur = sum(segments[i].duration_seconds for i in cluster_indices) / len(cluster_indices)
                            centroids = [segments[i].spectral_centroid for i in cluster_indices if segments[i].spectral_centroid is not None]
                            avg_sc = sum(centroids) / len(centroids) if centroids else None
                            bandwidths = [segments[i].spectral_bandwidth for i in cluster_indices if segments[i].spectral_bandwidth is not None]
                            avg_sb = sum(bandwidths) / len(bandwidths) if bandwidths else None

                            pattern = AcousticPattern(
                                pattern_id=f"pat_{uuid.uuid4().hex[:12]}",
                                name=f"Pattern Group {cluster_id + 1}",
                                cluster_id=cluster_id,
                                representative_segment_id=rep_segment.id,
                                occurrence_count=len(cluster_indices),
                                avg_duration_seconds=avg_dur,
                                avg_spectral_centroid=avg_sc,
                                avg_spectral_bandwidth=avg_sb,
                                centroid_embedding=cluster_result.get("centroids", {}).get(cluster_id),
                                embedding_model=settings.EMBEDDING_MODEL_NAME,
                                status=PatternStatus.DISCOVERED,
                                extra_metadata={
                                    "cluster_size": len(cluster_indices),
                                    "silhouette_score": cluster_result.get("silhouette_score"),
                                },
                            )
                            self.session.add(pattern)
                            await self.session.flush()

                            # Create occurrences
                            for idx in cluster_indices:
                                occurrence = PatternOccurrence(
                                    pattern_id=pattern.id,
                                    audio_segment_id=segments[idx].id,
                                    similarity_score=1.0,
                                    is_representative=(idx == cluster_indices[0]),
                                )
                                self.session.add(occurrence)
                            created_patterns = True

                # If no clusters were generated (e.g. fewer than min_cluster_size segments or DBSCAN marked noise)
                if not created_patterns:
                    for idx, seg in enumerate(segments):
                        pattern = AcousticPattern(
                            pattern_id=f"pat_{uuid.uuid4().hex[:12]}",
                            name=f"Discovered Pattern {idx + 1}",
                            cluster_id=idx,
                            representative_segment_id=seg.id,
                            occurrence_count=1,
                            avg_duration_seconds=seg.duration_seconds,
                            avg_spectral_centroid=seg.spectral_centroid,
                            avg_spectral_bandwidth=seg.spectral_bandwidth,
                            centroid_embedding=seg.embedding,
                            embedding_model=settings.EMBEDDING_MODEL_NAME,
                            status=PatternStatus.DISCOVERED,
                            extra_metadata={
                                "cluster_size": 1,
                                "single_event": True,
                            },
                        )
                        self.session.add(pattern)
                        await self.session.flush()

                        occurrence = PatternOccurrence(
                            pattern_id=pattern.id,
                            audio_segment_id=seg.id,
                            similarity_score=1.0,
                            is_representative=True,
                        )
                        self.session.add(occurrence)

                await self.session.commit()

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.CLUSTERING, completed_stages=7, progress=87.5
            )

            # Stage 9: Finalize
            await self.recording_service.update_recording_status(
                recording_id, RecordingStatus.COMPLETED
            )
            await self.recording_service.update_job_progress(
                job_id,
                status=ProcessingJobStatus.COMPLETED,
                stage=ProcessingStage.FINALIZING,
                completed_stages=8,
                progress=100,
            )

            logger.info(f"Completed processing recording {recording_id}")
            return True

        except Exception as e:
            logger.error(f"Error processing recording {recording_id}: {e}", exc_info=True)
            await self.recording_service.update_recording_status(
                recording_id, RecordingStatus.FAILED, str(e)
            )
            await self.recording_service.update_job_progress(
                job_id, status=ProcessingJobStatus.FAILED, error=str(e)
            )
            return False

    def _merge_overlapping_events(
        self, events: List[Dict[str, Any]], max_gap: float = 0.5
    ) -> List[Dict[str, Any]]:
        """Merge overlapping or nearby events."""
        if not events:
            return []

        # Sort by start time
        events = sorted(events, key=lambda e: e["start_time"])

        merged = [events[0]]
        for event in events[1:]:
            last = merged[-1]
            if event["start_time"] - last["end_time"] <= max_gap:
                # Merge
                last["end_time"] = max(last["end_time"], event["end_time"])
                last["duration"] = last["end_time"] - last["start_time"]
                last["peak_energy_db"] = max(
                    last.get("peak_energy_db", -60),
                    event.get("peak_energy_db", -60)
                )
            else:
                merged.append(event)

        return merged

    async def process_live_audio(
        self,
        microphone_id: int,
        audio_data: bytes,
        timestamp: datetime,
        sequence: int,
    ) -> List[Dict[str, Any]]:
        """Process live audio chunk from microphone stream."""
        # This would be called by the ingestion service
        # For now, return empty detections
        return []

    async def analyze_audio_segment(
        self, segment_id: int
    ) -> Dict[str, Any]:
        """Analyze a single audio segment."""
        result = await self.session.execute(
            select(AudioSegment).where(AudioSegment.id == segment_id)
        )
        segment = result.scalar_one_or_none()
        if not segment:
            return {"error": "Segment not found"}

        # Load audio
        y, sr = await self.processor.load_audio(segment.file_path)

        # Run recognition
        results = await self.recognition.analyze_audio_segment(y, sr, segment.extra_metadata or {})

        return results