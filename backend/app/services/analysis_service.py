import uuid
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any
import numpy as np
import soundfile as sf
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recording import (
    Recording, RecordingChunk, SilenceInterval,
    RecordingStatus, ProcessingJobStatus, ProcessingStage
)
from app.models.audio_segment import (
    AudioSegment, AcousticPattern, PatternOccurrence,
    SegmentStatus, PatternStatus
)
from app.models.species import Species, CallType, ReferenceRecording
from app.models.user import User, Role
from app.services.recording_service import RecordingService
from app.services.species_service import SpeciesService
from app.services.detection_service import DetectionService
from app.services.unknown_event_service import UnknownEventService
from app.services.microphone_service import MicrophoneService
from app.audio.processor import AudioProcessor, PYAV_AVAILABLE
from app.audio.features import FeatureExtractor
from app.audio.segmentation import AudioSegmenter
from app.audio.spectrogram import SpectrogramGenerator
from app.recognition.engine import RecognitionEngine
from app.core.config import settings

logger = logging.getLogger(__name__)


class AnalysisService:
    """Universal, fully offline, streaming & resumable audio analysis and sound discovery service."""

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
            chunk_duration=settings.CHUNK_DURATION_SECONDS,
            overlap=settings.OVERLAP_SECONDS,
        )
        self.spectrogram_gen = SpectrogramGenerator(
            sample_rate=settings.TARGET_SAMPLE_RATE,
        )
        self.recognition = RecognitionEngine()

    async def process_recording(
        self,
        recording_id: int,
        job_id: str,
        resume: bool = True,
        cancel_check=None,
        pause_check=None,
    ) -> bool:
        """
        Process a complete recording from first sample to last sample using O(chunk) streaming RAM.
        Never modifies the original recording. Supports interruption and resumption.
        """
        try:
            recording = await self.recording_service.get_recording(recording_id)
            if not recording:
                logger.error(f"Recording {recording_id} not found")
                return False

            if recording.status == RecordingStatus.COMPLETED and resume:
                # Avoid unnecessary reprocessing of already completed recordings
                existing_segs = await self.session.scalar(
                    select(AudioSegment.id).where(AudioSegment.recording_id == recording_id).limit(1)
                )
                if existing_segs is not None:
                    logger.info(f"Recording {recording_id} already completed; skipping reprocessing")
                    await self.recording_service.update_job_progress(
                        job_id, status=ProcessingJobStatus.COMPLETED,
                        stage=ProcessingStage.FINALIZING, completed_stages=8, progress=100.0
                    )
                    return True

            audio_path = recording.file_path
            if not Path(audio_path).exists():
                raise FileNotFoundError(f"Original recording file missing: {audio_path}")

            await self.recording_service.update_recording_status(recording_id, RecordingStatus.PROCESSING)
            await self.recording_service.update_job_progress(
                job_id, status=ProcessingJobStatus.RUNNING, stage=ProcessingStage.DECODING, progress=5.0
            )

            # Stage 1: Inspect original audio metadata (never modify original)
            info = await self.processor.get_audio_info(audio_path)
            if not info or info.get("duration_seconds", 0.0) <= 0:
                # Validate decodability via PyAV/librosa
                test_iter = self.processor.stream_chunks(
                    audio_path,
                    chunk_duration=settings.CHUNK_DURATION_SECONDS,
                    overlap=settings.OVERLAP_SECONDS,
                    target_sr=settings.TARGET_SAMPLE_RATE,
                )
                first_chunk = next(test_iter, None)
                if first_chunk is None:
                    raise ValueError(f"Unable to decode audio or empty file: {audio_path}")
                info = {
                    "duration_seconds": recording.duration_seconds or first_chunk["duration"],
                    "sample_rate": settings.TARGET_SAMPLE_RATE,
                    "channels": recording.channel_count or 1,
                    "format": recording.audio_format or Path(audio_path).suffix.lstrip(".").upper() or "AUDIO",
                }

            total_duration = float(info.get("duration_seconds", 0.0))
            await self.recording_service.update_recording_audio_info(
                recording_id,
                duration=total_duration,
                sample_rate=info.get("sample_rate", settings.TARGET_SAMPLE_RATE),
                channel_count=info.get("channels", 1),
                audio_format=info.get("format", recording.audio_format or "WAV"),
            )

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.NORMALIZATION, completed_stages=1, progress=12.5
            )

            # Check existing completed chunks for resumption
            existing_chunks_res = await self.session.execute(
                select(RecordingChunk).where(RecordingChunk.recording_id == recording_id)
            )
            existing_chunks = {c.chunk_index: c for c in existing_chunks_res.scalars().all()}

            sr = settings.TARGET_SAMPLE_RATE
            all_raw_events: List[Dict[str, Any]] = []
            all_raw_silence: List[Dict[str, Any]] = []
            chunk_quality_stats: List[Dict[str, Any]] = []

            # Stage 2-4: Stream overlapping chunks from disk (constant RAM even for 30+ hour files)
            # Save extracted event audio slices immediately to segment files during streaming
            segment_dir = Path(settings.STORAGE_ROOT) / settings.SEGMENTS_PATH
            segment_dir.mkdir(parents=True, exist_ok=True)

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.CHUNKING, completed_stages=2, progress=20.0
            )

            chunk_stream = self.processor.stream_chunks(
                audio_path,
                chunk_duration=settings.CHUNK_DURATION_SECONDS,
                overlap=settings.OVERLAP_SECONDS,
                target_sr=sr,
                mono=True,
            )

            max_end_time = 0.0
            for chunk in chunk_stream:
                if cancel_check and cancel_check():
                    await self.session.commit()
                    await self.recording_service.update_job_progress(
                        job_id, status=ProcessingJobStatus.CANCELLED
                    )
                    logger.info(f"Recording {recording_id} job {job_id} cancelled at chunk {chunk['chunk_index']}")
                    return False
                if pause_check and pause_check():
                    await self.session.commit()
                    await self.recording_service.update_job_progress(
                        job_id, status=ProcessingJobStatus.PAUSED
                    )
                    logger.info(f"Recording {recording_id} job {job_id} paused at chunk {chunk['chunk_index']}")
                    return False

                c_idx = chunk["chunk_index"]
                c_start = chunk["start_time"]
                c_end = chunk["end_time"]
                max_end_time = max(max_end_time, c_end)

                existing_c = existing_chunks.get(c_idx)
                if resume and existing_c and existing_c.status == "completed":
                    # Restore chunk events & silence from saved analysis_result
                    saved = existing_c.analysis_result or {}
                    all_raw_events.extend(saved.get("events", []))
                    all_raw_silence.extend(saved.get("silence_intervals", []))
                    if "quality" in saved:
                        chunk_quality_stats.append(saved["quality"])
                    continue

                raw_audio = chunk["audio"]
                # Inspect raw levels and detect silence before conservative gain
                chunk_silence = self.segmenter.detect_silence_intervals(
                    raw_audio, sr=sr, chunk_start_time=c_start
                )
                all_raw_silence.extend(chunk_silence)

                # Prepare standardized analysis copy (never modifies original file)
                std_audio, quality_stats = self.processor.standardize_analysis_copy(raw_audio, sr)
                chunk_quality_stats.append(quality_stats)

                # Detect all sound events (adaptive energy + spectral flux + sliding window fallback)
                chunk_events = self.segmenter.detect_events(
                    std_audio,
                    sr=sr,
                    silence_intervals=chunk_silence,
                    chunk_start_time=c_start,
                    enable_sliding_fallback=True,
                )

                # Write temporary slice files for events found in this chunk so we never hold full audio in RAM
                for ev in chunk_events:
                    rel_s = max(0, int(round((ev["start_time"] - c_start) * sr)))
                    rel_e = min(len(std_audio), int(round((ev["end_time"] - c_start) * sr)))
                    if rel_e - rel_s >= max(64, int(sr * 0.05)):
                        ev_audio = std_audio[rel_s:rel_e]
                        ev["temp_segment_id"] = f"seg_{uuid.uuid4().hex[:12]}"
                        tmp_path = segment_dir / f"{ev['temp_segment_id']}.wav"
                        sf.write(str(tmp_path), ev_audio, sr, subtype="PCM_16")
                        ev["temp_path"] = str(tmp_path)
                        all_raw_events.append(ev)

                # Persist chunk coverage & progress for resumability
                chunk_payload = {
                    "events": chunk_events,
                    "silence_intervals": chunk_silence,
                    "quality": quality_stats,
                }
                if existing_c:
                    existing_c.status = "completed"
                    existing_c.rms_db = quality_stats["rms_db"]
                    existing_c.peak_db = quality_stats["peak_db"]
                    existing_c.noise_floor_db = quality_stats["noise_floor_db"]
                    existing_c.clipping_count = quality_stats["clipping_count"]
                    existing_c.events_detected = len(chunk_events)
                    existing_c.analysis_result = chunk_payload
                else:
                    rc = RecordingChunk(
                        chunk_id=f"chk_{recording_id}_{c_idx:06d}",
                        recording_id=recording_id,
                        chunk_index=c_idx,
                        start_time_seconds=c_start,
                        end_time_seconds=c_end,
                        duration_seconds=chunk["duration"],
                        status="completed",
                        rms_db=quality_stats["rms_db"],
                        peak_db=quality_stats["peak_db"],
                        noise_floor_db=quality_stats["noise_floor_db"],
                        clipping_count=quality_stats["clipping_count"],
                        events_detected=len(chunk_events),
                        analysis_result=chunk_payload,
                    )
                    self.session.add(rc)

                await self.session.commit()

                if total_duration > 0:
                    pct = 20.0 + min(25.0, (c_end / total_duration) * 25.0)
                    await self.recording_service.update_job_progress(
                        job_id, stage=ProcessingStage.EVENT_DETECTION, progress=round(pct, 1)
                    )

            actual_duration = max(total_duration, max_end_time)
            if actual_duration > total_duration:
                await self.recording_service.update_recording_audio_info(
                    recording_id,
                    duration=actual_duration,
                    sample_rate=info.get("sample_rate", sr),
                    channel_count=info.get("channels", 1),
                    audio_format=info.get("format", recording.audio_format or "WAV"),
                )

            # Merge & persist silence intervals across entire recording timeline
            merged_silence = self.segmenter.merge_silence_intervals(all_raw_silence, actual_duration)
            await self.session.execute(
                delete(SilenceInterval).where(SilenceInterval.recording_id == recording_id)
            )
            for idx_s, siv in enumerate(merged_silence):
                self.session.add(SilenceInterval(
                    recording_id=recording_id,
                    interval_index=idx_s,
                    start_time_seconds=siv["start_time"],
                    end_time_seconds=siv["end_time"],
                    duration_seconds=siv["duration"],
                    mean_db=siv["mean_db"],
                    peak_db=siv["peak_db"],
                    interval_type=siv["interval_type"],
                ))

            # Deduplicate overlapping events from chunk overlaps
            deduped_events = self._deduplicate_events(all_raw_events)
            logger.info(
                f"Recording {recording_id}: {len(deduped_events)} events, "
                f"{len(merged_silence)} silence intervals across {actual_duration:.2f}s"
            )

            # Clean up unused temp files from discarded duplicate overlap events
            kept_paths = {e.get("temp_path") for e in deduped_events if e.get("temp_path")}
            for ev in all_raw_events:
                tp = ev.get("temp_path")
                if tp and tp not in kept_paths:
                    try:
                        Path(tp).unlink(missing_ok=True)
                    except Exception:
                        pass

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.EVENT_DETECTION, completed_stages=3, progress=45.0
            )

            # Stage 5: Feature extraction & spectrogram generation per deduplicated event
            # Remove stale segments if re-running from scratch
            existing_seg_res = await self.session.execute(
                select(AudioSegment).where(AudioSegment.recording_id == recording_id)
            )
            existing_segs = existing_seg_res.scalars().all()
            if existing_segs:
                # Reuse or clear only if not yet analyzed
                seg_map = {(round(s.start_time_seconds, 2), round(s.end_time_seconds, 2)): s for s in existing_segs}
            else:
                seg_map = {}

            segments: List[AudioSegment] = []
            segment_audios_for_batch: List[np.ndarray] = []
            segments_needing_embedding: List[AudioSegment] = []

            for ev in deduped_events:
                key = (round(ev["start_time"], 2), round(ev["end_time"], 2))
                if resume and key in seg_map:
                    seg = seg_map[key]
                    segments.append(seg)
                    # Clean temp file if duplicate
                    tp = ev.get("temp_path")
                    if tp and tp != seg.file_path:
                        Path(tp).unlink(missing_ok=True)
                    continue

                seg_path_str = ev.get("temp_path")
                seg_id = ev.get("temp_segment_id") or f"seg_{uuid.uuid4().hex[:12]}"
                if not seg_path_str or not Path(seg_path_str).exists():
                    continue

                # If merged across a chunk boundary or brief gap, re-slice exact full span from source audio
                if ev.get("needs_reslice") and recording.file_path and Path(recording.file_path).exists():
                    resliced = self.processor.extract_span(
                        recording.file_path, ev["start_time"], ev["end_time"], target_sr=sr
                    )
                    if resliced is not None and len(resliced) >= max(64, int(sr * 0.1)):
                        std_span, _ = self.processor.standardize_analysis_copy(resliced, sr)
                        sf.write(seg_path_str, std_span, sr, subtype="PCM_16")

                segment_audio, loaded_sr = sf.read(seg_path_str, dtype="float32")
                if segment_audio.ndim > 1:
                    segment_audio = np.mean(segment_audio, axis=1)

                features = self.feature_extractor.extract_all_features(segment_audio)
                spec_path = Path(seg_path_str).with_suffix(".png")
                self.spectrogram_gen.save_spectrogram_image(segment_audio, str(spec_path), loaded_sr)

                segment = AudioSegment(
                    segment_id=seg_id,
                    recording_id=recording_id,
                    channel_index=0,
                    start_time_seconds=ev["start_time"],
                    end_time_seconds=ev["end_time"],
                    duration_seconds=ev["duration"],
                    file_path=seg_path_str,
                    file_size_bytes=Path(seg_path_str).stat().st_size,
                    sample_rate=loaded_sr,
                    rms_level_db=ev.get("mean_energy_db", -60.0),
                    peak_level_db=ev.get("peak_energy_db", -40.0),
                    spectral_centroid=features.get("spectral_centroid_mean"),
                    spectral_bandwidth=features.get("spectral_bandwidth_mean"),
                    spectral_rolloff=features.get("spectral_rolloff_mean"),
                    zero_crossing_rate=features.get("zero_crossing_rate_mean"),
                    mfcc_features=features.get("mfcc", [])[:40] if features.get("mfcc") else None,
                    mel_spectrogram_path=str(spec_path),
                    status=SegmentStatus.ANALYZED,
                    embedding_model=self.recognition.embedding_generator.model_name,
                    embedding_version=self.recognition.embedding_generator.model_version,
                    extra_metadata={
                        "features": {k: v for k, v in features.items() if k not in ("mel_spectrogram", "mfcc")},
                        "event_info": {k: v for k, v in ev.items() if k not in ("temp_path",)},
                    },
                )
                self.session.add(segment)
                segments.append(segment)
                segment_audios_for_batch.append(segment_audio)
                segments_needing_embedding.append(segment)

            await self.session.flush()
            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.FEATURE_EXTRACTION, completed_stages=4, progress=58.0
            )

            # Stage 6: Batched local acoustic embedding generation (CPU/GPU)
            if segments_needing_embedding:
                embeddings = await self.recognition.embedding_generator.generate_embeddings_batch(
                    segment_audios_for_batch,
                    sr=sr,
                    batch_size=settings.EMBEDDING_BATCH_SIZE,
                )
                for seg, emb in zip(segments_needing_embedding, embeddings):
                    seg.embedding = emb.tolist() if emb is not None else None

            await self.session.commit()
            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.EMBEDDING_GENERATION, completed_stages=5, progress=70.0
            )

            # Stage 7: Acoustic similarity comparison against existing Species Library
            library_refs = await self._load_library_references(exclude_recording_id=recording_id)
            for seg in segments:
                if seg.embedding:
                    matches = self._compare_embedding_against_refs(seg.embedding, library_refs, k=5)
                    if not matches:
                        matches = self.recognition.find_similar_patterns(seg.embedding, k=5)
                    if seg.extra_metadata is None:
                        seg.extra_metadata = {}
                    seg.extra_metadata["similarity_matches"] = matches

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.SIMILARITY_SEARCH, completed_stages=6, progress=80.0
            )

            # Stage 8: Acoustic clustering, unique sound preservation & confidence-based Species Library matching
            created_patterns: List[tuple] = []  # (pattern, [segments])
            if segments:
                # Avoid duplicate patterns if resuming on same segments
                existing_occ_seg_ids = set(
                    (await self.session.execute(
                        select(PatternOccurrence.audio_segment_id).where(
                            PatternOccurrence.audio_segment_id.in_([s.id for s in segments])
                        )
                    )).scalars().all()
                )
                unclustered_segments = [s for s in segments if s.id not in existing_occ_seg_ids]

                if unclustered_segments:
                    embeddings = [s.embedding for s in unclustered_segments if s.embedding]
                    segs_with_emb = [s for s in unclustered_segments if s.embedding]
                    metadata = [{"segment_id": s.segment_id, "id": s.id} for s in segs_with_emb]

                    cluster_result = self.recognition.cluster_patterns(embeddings, metadata, method="hdbscan")
                    labels = cluster_result.get("labels", [])
                    n_clusters = cluster_result.get("n_clusters", 0)

                    # Determine next sequential Sound Pattern number
                    existing_pat_count = await self.session.scalar(select(func.count(AcousticPattern.id))) or 0
                    pat_seq = int(existing_pat_count)

                    # 8a. Create AcousticPattern groups for discovered clusters
                    for cluster_id in range(n_clusters):
                        cluster_indices = [i for i, l in enumerate(labels) if l == cluster_id]
                        if not cluster_indices:
                            continue

                        pat_seq += 1
                        rep_segment = segs_with_emb[cluster_indices[0]]
                        avg_dur = sum(segs_with_emb[i].duration_seconds for i in cluster_indices) / len(cluster_indices)
                        centroids_sc = [segs_with_emb[i].spectral_centroid for i in cluster_indices if segs_with_emb[i].spectral_centroid is not None]
                        avg_sc = sum(centroids_sc) / len(centroids_sc) if centroids_sc else None
                        bandwidths = [segs_with_emb[i].spectral_bandwidth for i in cluster_indices if segs_with_emb[i].spectral_bandwidth is not None]
                        avg_sb = sum(bandwidths) / len(bandwidths) if bandwidths else None

                        pattern = AcousticPattern(
                            pattern_id=f"pat_{uuid.uuid4().hex[:12]}",
                            name=f"Sound Pattern {pat_seq:03d}",
                            cluster_id=cluster_id,
                            representative_segment_id=rep_segment.id,
                            occurrence_count=len(cluster_indices),
                            avg_duration_seconds=avg_dur,
                            avg_spectral_centroid=avg_sc,
                            avg_spectral_bandwidth=avg_sb,
                            centroid_embedding=cluster_result.get("centroids", {}).get(cluster_id),
                            embedding_model=self.recognition.embedding_generator.model_name,
                            status=PatternStatus.CLUSTERED,
                            is_unique=False,
                            extra_metadata={
                                "cluster_size": len(cluster_indices),
                                "silhouette_score": cluster_result.get("silhouette_score"),
                                "recording_id": recording_id,
                                "model_version": self.recognition.embedding_generator.model_version,
                            },
                        )
                        self.session.add(pattern)
                        await self.session.flush()

                        centroid_vec = np.array(pattern.centroid_embedding) if pattern.centroid_embedding else None
                        cluster_segs = []
                        sims = []
                        for idx in cluster_indices:
                            seg = segs_with_emb[idx]
                            seg.status = SegmentStatus.CLUSTERED
                            cluster_segs.append(seg)
                            sim = 1.0
                            if centroid_vec is not None and seg.embedding:
                                v = np.array(seg.embedding)
                                sim = float(np.dot(v, centroid_vec) / (np.linalg.norm(v) * np.linalg.norm(centroid_vec) + 1e-12))
                            sims.append(sim)
                            self.session.add(PatternOccurrence(
                                pattern_id=pattern.id,
                                audio_segment_id=seg.id,
                                similarity_score=round(sim, 4),
                                is_representative=(idx == cluster_indices[0]),
                            ))
                        pm = dict(pattern.extra_metadata or {})
                        pm["avg_group_similarity"] = round(float(np.mean(sims)), 4) if sims else 1.0
                        pattern.extra_metadata = pm
                        created_patterns.append((pattern, cluster_segs))

                    # 8b. Preserve every single-occurrence / unique sound (never discard!)
                    noise_indices = cluster_result.get("noise_indices", [])
                    for n_idx in noise_indices:
                        pat_seq += 1
                        seg = segs_with_emb[n_idx]
                        seg.status = SegmentStatus.UNKNOWN
                        pattern = AcousticPattern(
                            pattern_id=f"pat_{uuid.uuid4().hex[:12]}",
                            name=f"Sound Pattern {pat_seq:03d}",
                            cluster_id=None,
                            representative_segment_id=seg.id,
                            occurrence_count=1,
                            avg_duration_seconds=seg.duration_seconds,
                            avg_spectral_centroid=seg.spectral_centroid,
                            avg_spectral_bandwidth=seg.spectral_bandwidth,
                            centroid_embedding=seg.embedding,
                            embedding_model=self.recognition.embedding_generator.model_name,
                            status=PatternStatus.DISCOVERED,
                            is_unique=True,
                            extra_metadata={
                                "cluster_size": 1,
                                "single_event": True,
                                "avg_group_similarity": 1.0,
                                "recording_id": recording_id,
                                "model_version": self.recognition.embedding_generator.model_version,
                            },
                        )
                        self.session.add(pattern)
                        await self.session.flush()
                        self.session.add(PatternOccurrence(
                            pattern_id=pattern.id,
                            audio_segment_id=seg.id,
                            similarity_score=1.0,
                            is_representative=True,
                        ))
                        created_patterns.append((pattern, [seg]))

                    # Stage A (Sound Discovery) leaves all newly discovered groups awaiting
                    # human review, naming, and transfer to Stage B (Species Library).
                    # Automatic species identification is intentionally disabled here.

                    await self.session.commit()

            # Stage 9: Persist timeline summary & audio quality metadata on recording
            total_silence = sum(s["duration"] for s in merged_silence)
            first_sound = min((s.start_time_seconds for s in segments), default=None)
            last_sound = max((s.end_time_seconds for s in segments), default=None)
            timeline_summary = {
                "recording_start": 0.0,
                "first_sound_time": round(first_sound, 4) if first_sound is not None else None,
                "last_sound_time": round(last_sound, 4) if last_sound is not None else None,
                "recording_end": round(actual_duration, 4),
                "total_silence_seconds": round(total_silence, 4),
                "total_sound_seconds": round(max(0.0, actual_duration - total_silence), 4),
                "silence_interval_count": len(merged_silence),
                "event_count": len(segments),
            }
            rec_meta = dict(recording.extra_metadata or {})
            rec_meta["timeline"] = timeline_summary
            rec_meta["audio_quality"] = {
                "chunks_processed": len(chunk_quality_stats),
                "mean_rms_db": round(sum(q["rms_db"] for q in chunk_quality_stats) / len(chunk_quality_stats), 2) if chunk_quality_stats else -120.0,
                "max_peak_db": round(max(q["peak_db"] for q in chunk_quality_stats), 2) if chunk_quality_stats else -120.0,
                "total_clipping_samples": sum(q["clipping_count"] for q in chunk_quality_stats),
            }
            rec_meta["preprocessing_config"] = {
                "target_sample_rate": sr,
                "chunk_duration_seconds": settings.CHUNK_DURATION_SECONDS,
                "overlap_seconds": settings.OVERLAP_SECONDS,
                "embedding_model": self.recognition.embedding_generator.model_name,
                "embedding_version": self.recognition.embedding_generator.model_version,
                "offline_mode": settings.OFFLINE_MODE,
            }
            recording.extra_metadata = rec_meta
            await self.session.commit()

            await self.recording_service.update_job_progress(
                job_id, stage=ProcessingStage.CLUSTERING, completed_stages=7, progress=90.0
            )

            # Finalize
            await self.recording_service.update_recording_status(recording_id, RecordingStatus.COMPLETED)
            await self.recording_service.update_job_progress(
                job_id,
                status=ProcessingJobStatus.COMPLETED,
                stage=ProcessingStage.FINALIZING,
                completed_stages=8,
                progress=100.0,
            )

            logger.info(f"Completed universal offline analysis for recording {recording_id}")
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

    def _deduplicate_events(
        self,
        events: List[Dict[str, Any]],
        iou_threshold: float = 0.40,
        containment_threshold: float = 0.60,
        max_gap: float = 0.40,
        max_duration: float = 30.0,
    ) -> List[Dict[str, Any]]:
        """
        Deduplicate overlapping and nested events produced across chunk overlaps or
        multi-method detection, and merge brief intra-call gaps without exceeding max_duration.
        """
        if not events:
            return []

        sorted_events = sorted(
            events,
            key=lambda e: (e["start_time"], -(e["end_time"] - e["start_time"])),
        )
        kept: List[Dict[str, Any]] = []

        for ev in sorted_events:
            ev_dur = max(1e-6, ev["end_time"] - ev["start_time"])
            merged = False
            for k in kept:
                k_dur = max(1e-6, k["end_time"] - k["start_time"])
                inter_start = max(k["start_time"], ev["start_time"])
                inter_end = min(k["end_time"], ev["end_time"])
                inter = max(0.0, inter_end - inter_start)
                union = max(k["end_time"], ev["end_time"]) - min(k["start_time"], ev["start_time"])
                iou = inter / union if union > 0 else 0.0
                containment = inter / min(k_dur, ev_dur)
                forward_gap = ev["start_time"] - k["end_time"]

                # Nested/overlapping duplicate -> always merge
                is_overlap_dup = iou >= iou_threshold or containment >= containment_threshold
                # Brief gap continuation -> merge only if total duration stays bounded
                is_gap_cont = (0.0 <= forward_gap <= max_gap) and (union <= max_duration)

                if is_overlap_dup or is_gap_cont:
                    old_start, old_end = k["start_time"], k["end_time"]
                    new_start = min(old_start, ev["start_time"])
                    new_end = max(old_end, ev["end_time"])
                    # Prefer longer underlying audio file if not re-slicing
                    if not k.get("temp_path") and ev.get("temp_path"):
                        k["temp_path"] = ev["temp_path"]
                        k["temp_segment_id"] = ev.get("temp_segment_id")
                    elif ev.get("temp_path") and ev_dur > k_dur and containment >= containment_threshold:
                        k["temp_path"] = ev["temp_path"]
                        k["temp_segment_id"] = ev.get("temp_segment_id")
                    if new_start < old_start - 0.05 or new_end > old_end + 0.05:
                        k["needs_reslice"] = True
                    k["start_time"] = new_start
                    k["end_time"] = new_end
                    k["duration"] = new_end - new_start
                    k["peak_energy_db"] = max(k.get("peak_energy_db", -120.0), ev.get("peak_energy_db", -120.0))
                    k["mean_energy_db"] = max(k.get("mean_energy_db", -120.0), ev.get("mean_energy_db", -120.0))
                    merged = True
                    break

            if not merged:
                kept.append(dict(ev))

        return kept

    def _merge_overlapping_events(
        self, events: List[Dict[str, Any]], max_gap: float = 0.5
    ) -> List[Dict[str, Any]]:
        """Legacy helper preserved for compatibility."""
        return self._deduplicate_events(events, max_gap=max_gap)

    async def process_live_audio(
        self,
        microphone_id: int,
        audio_data: bytes,
        timestamp: datetime,
        sequence: int,
    ) -> List[Dict[str, Any]]:
        """Process live audio chunk from microphone stream."""
        return []

    async def _load_library_references(self, exclude_recording_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Load all identified Species Library reference embeddings from the local database."""
        from sqlalchemy.orm import selectinload

        refs: List[Dict[str, Any]] = []
        seen_keys = set()

        res = await self.session.execute(
            select(ReferenceRecording).options(
                selectinload(ReferenceRecording.audio_segment),
                selectinload(ReferenceRecording.species),
                selectinload(ReferenceRecording.call_type),
            )
        )
        for ref in res.scalars().all():
            seg = ref.audio_segment
            sp = ref.species
            if not seg or not seg.embedding or not sp:
                continue
            if exclude_recording_id and seg.recording_id == exclude_recording_id:
                continue
            vec = np.asarray(seg.embedding, dtype=np.float32)
            norm = float(np.linalg.norm(vec))
            if norm <= 1e-12:
                continue
            refs.append({
                "reference_id": ref.id,
                "species_id": sp.id,
                "species_name": sp.common_name,
                "scientific_name": sp.scientific_name,
                "call_type_id": ref.call_type_id,
                "call_type_name": ref.call_type.name if ref.call_type else None,
                "embedding": vec / norm,
            })
            seen_keys.add(("ref", ref.id))

        # Also include verified AcousticPattern centroids not yet represented
        pat_res = await self.session.execute(
            select(AcousticPattern)
            .options(selectinload(AcousticPattern.verified_species), selectinload(AcousticPattern.verified_call_type))
            .where(AcousticPattern.verified_species_id.isnot(None))
        )
        for pat in pat_res.scalars().all():
            if not pat.centroid_embedding or not pat.verified_species:
                continue
            if (pat.extra_metadata or {}).get("recording_id") == exclude_recording_id:
                continue
            vec = np.asarray(pat.centroid_embedding, dtype=np.float32)
            norm = float(np.linalg.norm(vec))
            if norm <= 1e-12:
                continue
            refs.append({
                "reference_id": None,
                "pattern_id": pat.id,
                "species_id": pat.verified_species.id,
                "species_name": pat.verified_species.common_name,
                "scientific_name": pat.verified_species.scientific_name,
                "call_type_id": pat.verified_call_type_id,
                "call_type_name": pat.verified_call_type.name if pat.verified_call_type else None,
                "embedding": vec / norm,
            })

        return refs

    @staticmethod
    def _compare_embedding_against_refs(
        embedding: List[float], refs: List[Dict[str, Any]], k: int = 5
    ) -> List[Dict[str, Any]]:
        """Compute cosine similarity against loaded Species Library references."""
        if not refs or not embedding:
            return []
        q = np.asarray(embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q))
        if q_norm <= 1e-12:
            return []
        q = q / q_norm

        scored = []
        for r in refs:
            rv = r["embedding"]
            if rv.shape != q.shape:
                continue
            sim = float(np.dot(q, rv))
            scored.append({
                "species_id": r["species_id"],
                "species_name": r["species_name"],
                "species_scientific_name": r.get("scientific_name"),
                "call_type_id": r.get("call_type_id"),
                "call_type_name": r.get("call_type_name"),
                "reference_id": r.get("reference_id"),
                "similarity_score": round(sim, 4),
            })
        scored.sort(key=lambda x: x["similarity_score"], reverse=True)
        return scored[:k]

    async def _resolve_default_user_id(self) -> int:
        u = (await self.session.execute(select(User).limit(1))).scalar_one_or_none()
        if u:
            return u.id
        role = (await self.session.execute(select(Role).limit(1))).scalar_one_or_none()
        if not role:
            role = Role(name="researcher", description="Local Researcher", permissions={})
            self.session.add(role)
            await self.session.flush()
        u = User(email="local@wildecho.ai", username="local_researcher", hashed_password="!", role_id=role.id)
        self.session.add(u)
        await self.session.flush()
        return u.id

    async def _match_pattern_to_species_library(
        self,
        pattern: AcousticPattern,
        segments: List[AudioSegment],
        library_refs: List[Dict[str, Any]],
        recording_id: int,
    ) -> None:
        """
        Confidence-based matching of a discovered acoustic pattern against existing Species Library:
        - >= AUTO_MATCH_HIGH_CONFIDENCE_THRESHOLD: Auto-associate & save new clips under existing Species entry (deduplicated).
        - >= AUTO_MATCH_UNCERTAIN_THRESHOLD: Mark as CANDIDATE_SPECIES for human verification.
        - Below threshold: Retain as unidentified acoustic pattern.
        """
        if not pattern.centroid_embedding or not library_refs:
            return

        matches = self._compare_embedding_against_refs(pattern.centroid_embedding, library_refs, k=3)
        if not matches:
            return

        best = matches[0]
        sim = best["similarity_score"]
        meta = dict(pattern.extra_metadata or {})
        meta["library_matches"] = matches
        meta["match_confidence"] = sim

        if sim >= settings.AUTO_MATCH_HIGH_CONFIDENCE_THRESHOLD:
            # High-confidence match: link to existing Species entry & save deduplicated clips
            species_id = best["species_id"]
            call_type_id = best.get("call_type_id")
            if not call_type_id:
                ct = (await self.session.execute(
                    select(CallType).where(CallType.species_id == species_id).limit(1)
                )).scalar_one_or_none()
                if not ct:
                    ct = CallType(
                        call_type_id=f"ct_{uuid.uuid4().hex[:12]}",
                        species_id=species_id,
                        name="Default Call",
                        description="Auto-created default call type",
                        is_primary=True,
                    )
                    self.session.add(ct)
                    await self.session.flush()
                call_type_id = ct.id

            pattern.verified_species_id = species_id
            pattern.verified_call_type_id = call_type_id
            pattern.human_label = best["species_name"]
            pattern.is_biological = True
            pattern.sound_category = "wildlife"
            pattern.status = PatternStatus.MATCHED_TO_SPECIES

            meta["auto_matched"] = True
            meta["match_status"] = "auto_matched"
            meta["matched_species_name"] = best["species_name"]
            meta["matched_reference_id"] = best.get("reference_id")
            pattern.extra_metadata = meta

            user_id = await self._resolve_default_user_id()
            for seg in segments:
                seg.status = SegmentStatus.MATCHED
                exists = (await self.session.execute(
                    select(ReferenceRecording.id).where(
                        ReferenceRecording.species_id == species_id,
                        ReferenceRecording.audio_segment_id == seg.id,
                    )
                )).scalar_one_or_none()
                if not exists:
                    ref = ReferenceRecording(
                        reference_id=f"ref_{uuid.uuid4().hex[:12]}",
                        species_id=species_id,
                        call_type_id=call_type_id,
                        audio_segment_id=seg.id,
                        source_recording_id=recording_id,
                        quality_score=sim,
                        is_primary_reference=False,
                        notes=f"Auto-matched to {best['species_name']} (similarity={sim:.3f}) from recording #{recording_id}",
                        added_by=user_id,
                    )
                    self.session.add(ref)
                    await self.session.flush()
                    if seg.embedding:
                        self.recognition.add_reference_embedding(
                            seg.embedding,
                            {
                                "entity_type": "reference",
                                "entity_id": ref.id,
                                "species_id": species_id,
                                "species_name": best["species_name"],
                                "call_type_id": call_type_id,
                                "pattern_id": pattern.id,
                            },
                        )

            await self.species_service._update_species_counts(species_id)

        elif sim >= settings.AUTO_MATCH_UNCERTAIN_THRESHOLD:
            # Uncertain match: mark for human verification, do not auto-assign
            pattern.candidate_species_id = best["species_id"]
            pattern.candidate_call_type_id = best.get("call_type_id")
            pattern.status = PatternStatus.CANDIDATE_SPECIES
            meta["auto_matched"] = False
            meta["match_status"] = "needs_review"
            meta["suggested_species_name"] = best["species_name"]
            pattern.extra_metadata = meta
        else:
            meta["auto_matched"] = False
            meta["match_status"] = "unidentified"
            pattern.extra_metadata = meta

    async def analyze_audio_segment(self, segment_id: int) -> Dict[str, Any]:
        """Analyze a single audio segment."""
        result = await self.session.execute(
            select(AudioSegment).where(AudioSegment.id == segment_id)
        )
        segment = result.scalar_one_or_none()
        if not segment:
            return {"error": "Segment not found"}

        y, sr = await self.processor.load_audio(segment.file_path)
        return await self.recognition.analyze_audio_segment(y, sr, segment.extra_metadata or {})
