import logging
from typing import List, Tuple, Dict, Any, Optional
import numpy as np
import librosa
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter1d

logger = logging.getLogger(__name__)


class AudioSegmenter:
    """Segment audio into potential sound events."""

    def __init__(
        self,
        sample_rate: int = 22050,
        min_duration: float = 0.1,
        max_duration: float = 30.0,
        silence_threshold_db: float = -50.0,
        min_freq: float = 20.0,
        max_freq: float = 11000.0,
        chunk_duration: float = 5.0,
        overlap: float = 1.0,
    ):
        self.sr = sample_rate
        self.min_duration = min_duration
        self.max_duration = max_duration
        self.silence_threshold_db = silence_threshold_db
        self.min_freq = min_freq
        self.max_freq = max_freq
        self.chunk_duration = chunk_duration
        self.overlap = overlap
        self.hop_length = 512
        self.n_fft = 2048

    def detect_events(
        self, y: np.ndarray, sr: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Detect sound events in audio using energy-based segmentation."""
        sr = sr or self.sr
        events = []

        # Compute spectrogram
        stft = np.abs(librosa.stft(y, n_fft=self.n_fft, hop_length=self.hop_length))
        freqs = librosa.fft_frequencies(sr=sr, n_fft=self.n_fft)

        # Focus on frequency range of interest
        freq_mask = (freqs >= self.min_freq) & (freqs <= self.max_freq)
        stft_filtered = stft[freq_mask, :]

        # Compute energy per frame
        energy = np.sum(stft_filtered**2, axis=0)
        energy_db = 10 * np.log10(energy + 1e-10)

        # Smooth energy
        energy_smooth = gaussian_filter1d(energy_db, sigma=2)

        # Find regions above threshold
        above_threshold = energy_smooth > self.silence_threshold_db

        # Find contiguous regions
        events = self._find_contiguous_regions(
            above_threshold, energy_smooth, sr
        )

        # Filter by duration and add metadata
        filtered_events = []
        for event in events:
            duration = event["end_time"] - event["start_time"]
            if self.min_duration <= duration <= self.max_duration:
                event["duration"] = duration
                event["peak_energy_db"] = float(np.max(energy_smooth[
                    event["start_frame"]:event["end_frame"]
                ]))
                event["mean_energy_db"] = float(np.mean(energy_smooth[
                    event["start_frame"]:event["end_frame"]
                ]))
                filtered_events.append(event)

        return filtered_events

    def _find_contiguous_regions(
        self, mask: np.ndarray, energy: np.ndarray, sr: int
    ) -> List[Dict[str, Any]]:
        """Find contiguous regions above threshold."""
        events = []
        in_region = False
        start_frame = 0

        for i, is_above in enumerate(mask):
            if is_above and not in_region:
                in_region = True
                start_frame = i
            elif not is_above and in_region:
                in_region = False
                end_frame = i
                events.append({
                    "start_frame": start_frame,
                    "end_frame": end_frame,
                    "start_time": start_frame * self.hop_length / sr,
                    "end_time": end_frame * self.hop_length / sr,
                })

        # Handle region extending to end
        if in_region:
            events.append({
                "start_frame": start_frame,
                "end_frame": len(mask),
                "start_time": start_frame * self.hop_length / sr,
                "end_time": len(mask) * self.hop_length / sr,
            })

        return events

    def create_overlapping_chunks(
        self, y: np.ndarray, sr: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Create overlapping chunks for processing long recordings."""
        sr = sr or self.sr
        chunk_samples = int(self.chunk_duration * sr)
        overlap_samples = int(self.overlap * sr)
        step_samples = max(1, chunk_samples - overlap_samples)

        if len(y) <= chunk_samples:
            return [{
                "audio": y,
                "start_sample": 0,
                "end_sample": len(y),
                "start_time": 0.0,
                "end_time": len(y) / sr if sr else 0.0,
                "chunk_index": 0,
            }]

        chunks = []
        for i in range(0, len(y) - chunk_samples + 1, step_samples):
            chunk = y[i:i + chunk_samples]
            chunks.append({
                "audio": chunk,
                "start_sample": i,
                "end_sample": i + chunk_samples,
                "start_time": i / sr,
                "end_time": (i + chunk_samples) / sr,
                "chunk_index": len(chunks),
            })

        # Handle final partial chunk
        if chunks and len(y) % step_samples != 0:
            remaining = len(y) - chunks[-1]["end_sample"]
            if remaining > sr * 0.5:  # At least 0.5 seconds
                start = max(0, len(y) - chunk_samples)
                chunk = y[start:]
                chunks.append({
                    "audio": chunk,
                    "start_sample": start,
                    "end_sample": len(y),
                    "start_time": start / sr,
                    "end_time": len(y) / sr,
                    "chunk_index": len(chunks),
                })

        return chunks

    def refine_event_boundaries(
        self,
        y: np.ndarray,
        event: Dict[str, Any],
        sr: Optional[int] = None,
        context_seconds: float = 0.5,
    ) -> Dict[str, Any]:
        """Refine event boundaries using onset/offset detection."""
        sr = sr or self.sr
        start_sample = int(event["start_time"] * sr)
        end_sample = int(event["end_time"] * sr)

        # Add context
        context_samples = int(context_seconds * sr)
        start_context = max(0, start_sample - context_samples)
        end_context = min(len(y), end_sample + context_samples)

        context_audio = y[start_context:end_context]

        # Detect onset
        onset_frames = librosa.onset.onset_detect(
            y=context_audio, sr=sr, hop_length=self.hop_length,
            backtrack=True, pre_max=20, post_max=20, pre_avg=50, post_avg=50
        )
        onset_times = librosa.frames_to_time(onset_frames, sr=sr, hop_length=self.hop_length)

        # Detect offset (onset on reversed audio)
        offset_frames = librosa.onset.onset_detect(
            y=context_audio[::-1], sr=sr, hop_length=self.hop_length,
            backtrack=True, pre_max=20, post_max=20, pre_avg=50, post_avg=50
        )
        offset_times = librosa.frames_to_time(offset_frames, sr=sr, hop_length=self.hop_length)
        offset_times = (len(context_audio) / sr) - offset_times[::-1]

        # Find closest onset/offset to original boundaries
        original_start_rel = context_seconds
        original_end_rel = context_seconds + event["duration"]

        if len(onset_times) > 0:
            closest_onset_idx = np.argmin(np.abs(onset_times - original_start_rel))
            refined_start = start_context / sr + onset_times[closest_onset_idx]
        else:
            refined_start = event["start_time"]

        if len(offset_times) > 0:
            closest_offset_idx = np.argmin(np.abs(offset_times - original_end_rel))
            refined_end = start_context / sr + offset_times[closest_offset_idx]
        else:
            refined_end = event["end_time"]

        # Ensure minimum duration
        if refined_end - refined_start < self.min_duration:
            center = (refined_start + refined_end) / 2
            refined_start = center - self.min_duration / 2
            refined_end = center + self.min_duration / 2

        return {
            **event,
            "start_time": max(0, refined_start),
            "end_time": min(len(y) / sr, refined_end),
            "duration": refined_end - refined_start,
            "refined": True,
        }

    def segment_by_silence(
        self,
        y: np.ndarray,
        sr: Optional[int] = None,
        min_silence_duration: float = 0.3,
        silence_threshold_db: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Segment audio by detecting silence periods."""
        sr = sr or self.sr
        threshold = silence_threshold_db or self.silence_threshold_db

        # Compute RMS energy
        rms = librosa.feature.rms(
            y=y, frame_length=self.n_fft, hop_length=self.hop_length
        )[0]
        rms_db = 20 * np.log10(rms + 1e-10)

        # Find silence frames
        silence_frames = rms_db < threshold
        silence_samples = silence_frames * self.hop_length

        # Find silence regions
        silence_regions = []
        in_silence = False
        start = 0

        for i, is_silent in enumerate(silence_frames):
            if is_silent and not in_silence:
                in_silence = True
                start = i
            elif not is_silent and in_silence:
                in_silence = False
                duration = (i - start) * self.hop_length / sr
                if duration >= min_silence_duration:
                    silence_regions.append({
                        "start": start * self.hop_length / sr,
                        "end": i * self.hop_length / sr,
                        "duration": duration,
                    })

        if in_silence:
            duration = (len(silence_frames) - start) * self.hop_length / sr
            if duration >= min_silence_duration:
                silence_regions.append({
                    "start": start * self.hop_length / sr,
                    "end": len(silence_frames) * self.hop_length / sr,
                    "duration": duration,
                })

        # Create segments between silence regions
        segments = []
        prev_end = 0.0

        for silence in silence_regions:
            if silence["start"] - prev_end >= self.min_duration:
                segments.append({
                    "start_time": prev_end,
                    "end_time": silence["start"],
                    "duration": silence["start"] - prev_end,
                })
            prev_end = silence["end"]

        # Final segment
        total_duration = len(y) / sr
        if total_duration - prev_end >= self.min_duration:
            segments.append({
                "start_time": prev_end,
                "end_time": total_duration,
                "duration": total_duration - prev_end,
            })

        return segments