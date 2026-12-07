import logging
from typing import List, Dict, Any, Optional
import numpy as np
from scipy.signal import stft as scipy_stft
from scipy.ndimage import gaussian_filter1d

logger = logging.getLogger(__name__)


def _frame_rms(y: np.ndarray, frame_length: int, hop_length: int) -> np.ndarray:
    """Pure NumPy frame RMS (avoids numba dependency)."""
    if len(y) < frame_length:
        y = np.pad(y, (0, frame_length - len(y)))
    n_frames = 1 + (len(y) - frame_length) // hop_length
    shape = (n_frames, frame_length)
    strides = (y.strides[0] * hop_length, y.strides[0])
    frames = np.lib.stride_tricks.as_strided(y, shape=shape, strides=strides)
    return np.sqrt(np.mean(frames * frames, axis=1))


def _compute_stft(y: np.ndarray, sr: int, n_fft: int, hop_length: int):
    """Pure SciPy STFT magnitude + frequency bins."""
    noverlap = max(0, n_fft - hop_length)
    freqs, _, Zxx = scipy_stft(
        y, fs=sr, window="hann", nperseg=n_fft, noverlap=noverlap, boundary="zeros", padded=True
    )
    return np.abs(Zxx), freqs


class AudioSegmenter:
    """Universal sound event and adaptive silence segmenter."""

    def __init__(
        self,
        sample_rate: int = 22050,
        min_duration: float = 0.35,
        max_duration: float = 30.0,
        silence_threshold_db: float = -50.0,
        min_freq: float = 20.0,
        max_freq: float = 11000.0,
        chunk_duration: float = 30.0,
        overlap: float = 2.0,
        merge_gap_seconds: float = 0.45,
        context_pad_seconds: float = 0.15,
    ):
        self.sr = sample_rate
        self.min_duration = min_duration
        self.max_duration = max_duration
        self.silence_threshold_db = silence_threshold_db
        self.min_freq = min_freq
        self.max_freq = max_freq
        self.chunk_duration = chunk_duration
        self.overlap = overlap
        self.merge_gap_seconds = merge_gap_seconds
        self.context_pad_seconds = context_pad_seconds
        self.hop_length = 512
        self.n_fft = 2048

    def detect_silence_intervals(
        self,
        y: np.ndarray,
        sr: Optional[int] = None,
        min_silence_duration: float = 0.35,
        chunk_start_time: float = 0.0,
    ) -> List[Dict[str, Any]]:
        """
        Adaptive silence and empty-audio detection based on frame RMS and signal noise floor.
        Distinguishes true digital/near-empty silence from quiet background noise.
        """
        sr = sr or self.sr
        if len(y) == 0:
            return []

        y_f = np.asarray(y, dtype=np.float32)
        rms = _frame_rms(y_f, frame_length=self.n_fft, hop_length=self.hop_length)
        rms_db = 20.0 * np.log10(rms + 1e-10)
        rms_smooth = gaussian_filter1d(rms_db, sigma=1.5)

        # Estimate adaptive silence threshold from signal characteristics
        p10 = float(np.percentile(rms_smooth, 10))
        p90 = float(np.percentile(rms_smooth, 90))
        dynamic_range = p90 - p10

        # True silence / empty audio is <= -65 dB; if dynamic range is high, adaptive floor is p10 + 3 dB (capped at -48 dB)
        if p90 <= -62.0:
            # Whole chunk is silent or near-empty
            adaptive_thresh = -58.0
        elif dynamic_range >= 12.0:
            adaptive_thresh = max(-68.0, min(-48.0, p10 + 3.0))
        else:
            adaptive_thresh = -62.0

        silence_mask = rms_smooth < adaptive_thresh
        intervals: List[Dict[str, Any]] = []
        in_region = False
        start_frame = 0
        total_dur = len(y_f) / sr

        def _append_interval(sf_idx: int, ef_idx: int):
            st = chunk_start_time + sf_idx * self.hop_length / sr
            et = chunk_start_time + min(total_dur, ef_idx * self.hop_length / sr)
            dur = et - st
            if dur >= min_silence_duration:
                seg_db = rms_db[sf_idx:ef_idx]
                mean_db = float(np.mean(seg_db)) if len(seg_db) > 0 else -120.0
                peak_db = float(np.max(seg_db)) if len(seg_db) > 0 else -120.0
                intervals.append({
                    "start_time": round(st, 4),
                    "end_time": round(et, 4),
                    "duration": round(dur, 4),
                    "mean_db": round(mean_db, 2),
                    "peak_db": round(peak_db, 2),
                    "interval_type": "empty_audio" if peak_db <= -75.0 else "internal_silence",
                })

        for i, is_sil in enumerate(silence_mask):
            if is_sil and not in_region:
                in_region = True
                start_frame = i
            elif not is_sil and in_region:
                in_region = False
                _append_interval(start_frame, i)

        if in_region:
            _append_interval(start_frame, len(silence_mask))

        return intervals

    @staticmethod
    def merge_silence_intervals(
        intervals: List[Dict[str, Any]], total_duration: float, merge_gap: float = 0.25
    ) -> List[Dict[str, Any]]:
        """Merge overlapping/adjacent silence intervals across chunk boundaries and label leading/trailing."""
        if not intervals:
            return []

        sorted_iv = sorted(intervals, key=lambda x: x["start_time"])
        merged = [dict(sorted_iv[0])]
        for iv in sorted_iv[1:]:
            last = merged[-1]
            if iv["start_time"] - last["end_time"] <= merge_gap:
                last["end_time"] = max(last["end_time"], iv["end_time"])
                last["duration"] = round(last["end_time"] - last["start_time"], 4)
                last["mean_db"] = round((last["mean_db"] + iv["mean_db"]) / 2.0, 2)
                last["peak_db"] = round(max(last["peak_db"], iv["peak_db"]), 2)
                if last["peak_db"] > -75.0 and last["interval_type"] == "empty_audio":
                    last["interval_type"] = "internal_silence"
            else:
                merged.append(dict(iv))

        for iv in merged:
            if iv["peak_db"] <= -75.0:
                iv["interval_type"] = "empty_audio"
            elif iv["start_time"] <= 0.15:
                iv["interval_type"] = "leading_silence"
            elif total_duration > 0 and (total_duration - iv["end_time"]) <= 0.25:
                iv["interval_type"] = "trailing_silence"
            else:
                iv["interval_type"] = "internal_silence"

        return merged

    def detect_events(
        self,
        y: np.ndarray,
        sr: Optional[int] = None,
        silence_intervals: Optional[List[Dict[str, Any]]] = None,
        chunk_start_time: float = 0.0,
        enable_sliding_fallback: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Universal sound event detection combining:
        1. Adaptive energy envelope above noise floor
        2. Spectral-flux onset detection (catches transients & overlapping sounds in steady noise)
        3. Overlapping sliding-window fallback for continuous/steady non-silent sounds
        """
        sr = sr or self.sr
        if len(y) < max(64, int(sr * 0.05)):
            return []

        y_f = np.asarray(y, dtype=np.float32)
        total_dur = len(y_f) / sr

        # Quick check: if entire chunk is silent/empty, return no events
        rms_frames = _frame_rms(y_f, frame_length=self.n_fft, hop_length=self.hop_length)
        rms_db_frames = 20.0 * np.log10(rms_frames + 1e-10)
        if float(np.max(rms_db_frames)) <= -62.0:
            return []

        # 1. Full-spectrum STFT energy (preserve low & high frequencies up to Nyquist)
        stft, freqs = _compute_stft(y_f, sr, self.n_fft, self.hop_length)
        eff_max_freq = min(self.max_freq, sr / 2.0)
        freq_mask = (freqs >= self.min_freq) & (freqs <= eff_max_freq)
        stft_filtered = stft[freq_mask, :] if np.any(freq_mask) else stft

        energy = np.sum(stft_filtered ** 2, axis=0)
        energy_db = 10.0 * np.log10(energy + 1e-10)
        energy_smooth = gaussian_filter1d(energy_db, sigma=2.0)

        # Adaptive threshold based on noise floor (15th percentile) and signal peak
        noise_floor_stft = float(np.percentile(energy_smooth, 15))
        peak_stft = float(np.percentile(energy_smooth, 98))
        dynamic_range = peak_stft - noise_floor_stft

        if dynamic_range >= 8.0:
            onset_thresh_db = noise_floor_stft + max(5.5, dynamic_range * 0.28)
            offset_thresh_db = noise_floor_stft + max(2.5, dynamic_range * 0.14)
        else:
            # Steady / continuous signal or uniform noise
            onset_thresh_db = max(self.silence_threshold_db, noise_floor_stft - 3.0)
            offset_thresh_db = onset_thresh_db - 2.0

        # Hysteresis-based onset/offset detection keeps full calls intact across brief internal dips
        raw_events = self._find_hysteresis_regions(
            energy_smooth, onset_thresh_db, offset_thresh_db, sr
        )

        # 2. Spectral-flux onset detection for brief transients/overlapping sounds inside steady noise
        try:
            log_stft = np.log1p(stft_filtered)
            flux = np.maximum(0.0, np.diff(log_stft, axis=1, prepend=log_stft[:, :1]))
            onset_env = np.sum(flux, axis=0)
            if len(onset_env) > 4 and float(np.std(onset_env)) > 1e-6:
                onset_thresh = float(np.mean(onset_env) + 2.2 * np.std(onset_env))
                onset_mask = onset_env > onset_thresh
                onset_events = self._find_contiguous_regions(onset_mask, energy_smooth, sr)
                for oe in onset_events:
                    oe_start = max(0.0, oe["start_time"] - 0.12)
                    oe_end = min(total_dur, oe["end_time"] + 0.30)
                    # Skip spikes already covered by a detected energy event (avoids nested fragments)
                    if self._is_covered_by_existing(oe_start, oe_end, raw_events, ratio=0.5):
                        continue
                    oe["start_time"] = oe_start
                    oe["end_time"] = oe_end
                    oe["detection_method"] = "spectral_flux_onset"
                    raw_events.append(oe)
        except Exception as e:
            logger.debug(f"Onset detection skipped: {e}")

        # Merge brief intra-call gaps (respecting genuine silence intervals)
        raw_events = self._merge_nearby_events(
            raw_events,
            max_gap=self.merge_gap_seconds,
            silence_intervals=silence_intervals,
            chunk_start_time=chunk_start_time,
        )

        # Apply small context margin so attacks & decays aren't clipped, preserving core timestamps
        pad = self.context_pad_seconds
        padded_events: List[Dict[str, Any]] = []
        for ev in raw_events:
            core_s = ev["start_time"]
            core_e = ev["end_time"]
            core_dur = core_e - core_s
            if core_dur < self.min_duration:
                # Keep genuine brief impulses if their peak is well above the noise floor
                sf_chk = max(0, min(len(energy_smooth) - 1, int(core_s * sr / self.hop_length)))
                ef_chk = min(len(energy_smooth), max(sf_chk + 1, int(core_e * sr / self.hop_length)))
                local_peak = float(np.max(energy_smooth[sf_chk:ef_chk]))
                if core_dur < 0.08 or local_peak < noise_floor_stft + max(8.0, dynamic_range * 0.45):
                    continue
            padded_events.append({
                **ev,
                "core_start_time": core_s,
                "core_end_time": core_e,
                "start_time": max(0.0, core_s - pad),
                "end_time": min(total_dur, core_e + pad),
            })
        raw_events = self._merge_nearby_events(padded_events, max_gap=0.10)

        # Filter & split events exceeding max_duration
        filtered_events: List[Dict[str, Any]] = []
        for ev in raw_events:
            dur = ev["end_time"] - ev["start_time"]
            if dur < self.min_duration:
                continue
            if dur > self.max_duration:
                # Subdivide long continuous sound into overlapping windows so nothing is dropped
                win = min(10.0, self.max_duration)
                hop = max(2.0, win * 0.5)
                t = ev["start_time"]
                while t < ev["end_time"] - self.min_duration:
                    sub_end = min(ev["end_time"], t + win)
                    sf_idx = max(0, int(t * sr / self.hop_length))
                    ef_idx = min(len(rms_db_frames), max(sf_idx + 1, int(sub_end * sr / self.hop_length)))
                    filtered_events.append({
                        "start_time": t,
                        "end_time": sub_end,
                        "duration": sub_end - t,
                        "peak_energy_db": float(np.max(rms_db_frames[sf_idx:ef_idx])),
                        "mean_energy_db": float(np.mean(rms_db_frames[sf_idx:ef_idx])),
                        "detection_method": "continuous_window",
                    })
                    if sub_end >= ev["end_time"]:
                        break
                    t += hop
            else:
                sf_idx = max(0, min(len(rms_db_frames) - 1, int(ev["start_time"] * sr / self.hop_length)))
                ef_idx = min(len(rms_db_frames), max(sf_idx + 1, int(ev["end_time"] * sr / self.hop_length)))
                filtered_events.append({
                    "start_time": ev["start_time"],
                    "end_time": ev["end_time"],
                    "duration": dur,
                    "peak_energy_db": float(np.max(rms_db_frames[sf_idx:ef_idx])),
                    "mean_energy_db": float(np.mean(rms_db_frames[sf_idx:ef_idx])),
                    "detection_method": ev.get("detection_method", "adaptive_energy"),
                })

        # 3. Overlapping sliding-window fallback for any non-silent audio missed by event detectors
        if enable_sliding_fallback and not filtered_events:
            if silence_intervals is None:
                silence_intervals = self.detect_silence_intervals(y_f, sr, chunk_start_time=0.0)
            # Find active (non-silent) spans
            active_spans = self._invert_silence_intervals(silence_intervals, total_dur)
            win = min(4.0, total_dur)
            hop = max(1.0, win * 0.5)
            for span_start, span_end in active_spans:
                if span_end - span_start < self.min_duration:
                    continue
                t = span_start
                while t < span_end - self.min_duration:
                    sub_end = min(span_end, t + win)
                    sf_idx = max(0, int(t * sr / self.hop_length))
                    ef_idx = min(len(rms_db_frames), max(sf_idx + 1, int(sub_end * sr / self.hop_length)))
                    if float(np.max(rms_db_frames[sf_idx:ef_idx])) > -62.0:
                        filtered_events.append({
                            "start_time": t,
                            "end_time": sub_end,
                            "duration": sub_end - t,
                            "peak_energy_db": float(np.max(rms_db_frames[sf_idx:ef_idx])),
                            "mean_energy_db": float(np.mean(rms_db_frames[sf_idx:ef_idx])),
                            "detection_method": "sliding_window_fallback",
                        })
                    if sub_end >= span_end:
                        break
                    t += hop

        # Offset by chunk_start_time if provided
        if chunk_start_time > 0.0:
            for ev in filtered_events:
                ev["start_time"] += chunk_start_time
                ev["end_time"] += chunk_start_time

        return filtered_events

    @staticmethod
    def _invert_silence_intervals(
        silence_intervals: List[Dict[str, Any]], total_duration: float
    ) -> List[tuple]:
        if not silence_intervals:
            return [(0.0, total_duration)] if total_duration > 0 else []
        spans = []
        cursor = 0.0
        for sil in sorted(silence_intervals, key=lambda x: x["start_time"]):
            if sil["start_time"] > cursor:
                spans.append((cursor, sil["start_time"]))
            cursor = max(cursor, sil["end_time"])
        if cursor < total_duration:
            spans.append((cursor, total_duration))
        return spans

    def _find_hysteresis_regions(
        self,
        energy: np.ndarray,
        onset_thresh: float,
        offset_thresh: float,
        sr: int,
    ) -> List[Dict[str, Any]]:
        """Dual-threshold hysteresis event detector (starts on onset_thresh, ends only below offset_thresh)."""
        events: List[Dict[str, Any]] = []
        in_region = False
        start_frame = 0
        for i, val in enumerate(energy):
            if not in_region and val >= onset_thresh:
                in_region = True
                start_frame = i
            elif in_region and val < offset_thresh:
                in_region = False
                events.append({
                    "start_frame": start_frame,
                    "end_frame": i,
                    "start_time": start_frame * self.hop_length / sr,
                    "end_time": i * self.hop_length / sr,
                    "detection_method": "hysteresis_energy",
                })
        if in_region:
            events.append({
                "start_frame": start_frame,
                "end_frame": len(energy),
                "start_time": start_frame * self.hop_length / sr,
                "end_time": len(energy) * self.hop_length / sr,
                "detection_method": "hysteresis_energy",
            })
        return events

    @staticmethod
    def _is_covered_by_existing(
        start_t: float, end_t: float, events: List[Dict[str, Any]], ratio: float = 0.5
    ) -> bool:
        dur = max(1e-6, end_t - start_t)
        for ev in events:
            inter = max(0.0, min(end_t, ev["end_time"]) - max(start_t, ev["start_time"]))
            if inter / dur >= ratio:
                return True
        return False

    @staticmethod
    def _merge_nearby_events(
        events: List[Dict[str, Any]],
        max_gap: float = 0.45,
        silence_intervals: Optional[List[Dict[str, Any]]] = None,
        chunk_start_time: float = 0.0,
    ) -> List[Dict[str, Any]]:
        """Merge overlapping or closely spaced fragments unless separated by a genuine silence interval."""
        if not events:
            return []
        ordered = sorted(events, key=lambda e: (e["start_time"], -(e["end_time"] - e["start_time"])))
        merged: List[Dict[str, Any]] = [dict(ordered[0])]

        def _has_silence_between(gap_s: float, gap_e: float) -> bool:
            if not silence_intervals or gap_e <= gap_s:
                return False
            abs_s = gap_s + chunk_start_time
            abs_e = gap_e + chunk_start_time
            for siv in silence_intervals:
                overlap = min(abs_e, siv["end_time"]) - max(abs_s, siv["start_time"])
                if overlap >= 0.25:
                    return True
            return False

        for ev in ordered[1:]:
            last = merged[-1]
            gap = ev["start_time"] - last["end_time"]
            if gap <= max_gap and not _has_silence_between(last["end_time"], ev["start_time"]):
                last["end_time"] = max(last["end_time"], ev["end_time"])
                last["duration"] = last["end_time"] - last["start_time"]
                if "core_end_time" in ev or "core_end_time" in last:
                    last["core_start_time"] = min(
                        last.get("core_start_time", last["start_time"]),
                        ev.get("core_start_time", ev["start_time"]),
                    )
                    last["core_end_time"] = max(
                        last.get("core_end_time", last["end_time"]),
                        ev.get("core_end_time", ev["end_time"]),
                    )
            else:
                merged.append(dict(ev))
        return merged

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
                events.append({
                    "start_frame": start_frame,
                    "end_frame": i,
                    "start_time": start_frame * self.hop_length / sr,
                    "end_time": i * self.hop_length / sr,
                })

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
        """Create overlapping chunks in memory (used by unit tests and short clips)."""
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

        if chunks and chunks[-1]["end_sample"] < len(y):
            start = chunks[-1]["end_sample"] - overlap_samples
            start = max(0, start)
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
        context_samples = int(context_seconds * sr)
        start_context = max(0, start_sample - context_samples)
        end_context = min(len(y), end_sample + context_samples)
        context_audio = y[start_context:end_context]

        onset_frames = librosa.onset.onset_detect(
            y=context_audio, sr=sr, hop_length=self.hop_length,
            backtrack=True, pre_max=20, post_max=20, pre_avg=50, post_avg=50
        )
        onset_times = librosa.frames_to_time(onset_frames, sr=sr, hop_length=self.hop_length)

        offset_frames = librosa.onset.onset_detect(
            y=context_audio[::-1], sr=sr, hop_length=self.hop_length,
            backtrack=True, pre_max=20, post_max=20, pre_avg=50, post_avg=50
        )
        offset_times = librosa.frames_to_time(offset_frames, sr=sr, hop_length=self.hop_length)
        offset_times = (len(context_audio) / sr) - offset_times[::-1]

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

        if refined_end - refined_start < self.min_duration:
            center = (refined_start + refined_end) / 2
            refined_start = center - self.min_duration / 2
            refined_end = center + self.min_duration / 2

        return {
            **event,
            "start_time": max(0.0, refined_start),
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
        rms = _frame_rms(np.asarray(y, dtype=np.float32), frame_length=self.n_fft, hop_length=self.hop_length)
        rms_db = 20 * np.log10(rms + 1e-10)
        silence_frames = rms_db < threshold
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

        total_duration = len(y) / sr
        if total_duration - prev_end >= self.min_duration:
            segments.append({
                "start_time": prev_end,
                "end_time": total_duration,
                "duration": total_duration - prev_end,
            })

        return segments
