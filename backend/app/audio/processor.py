import logging
from pathlib import Path
from typing import Optional, Dict, Any, Tuple, List, Iterator
import numpy as np
import soundfile as sf
import librosa

try:
    import av
    PYAV_AVAILABLE = True
except ImportError:
    PYAV_AVAILABLE = False
    av = None

from app.core.config import settings

logger = logging.getLogger(__name__)


class AudioProcessor:
    """Universal offline audio decoding, streaming chunking, and adaptive standardization."""

    SUPPORTED_EXTENSIONS = {
        ".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aac", ".opus", ".wma", ".aiff", ".aif"
    }

    def __init__(self, target_sr: Optional[int] = None):
        self.target_sr = target_sr or settings.TARGET_SAMPLE_RATE

    async def get_audio_info(self, file_path: str) -> Dict[str, Any]:
        """Inspect audio file metadata without loading the full waveform into RAM."""
        path = Path(file_path)
        ext_fmt = path.suffix.lstrip(".").upper() or "AUDIO"

        # Try soundfile first for fast lossless header inspection
        try:
            info = sf.info(file_path)
            duration = info.frames / info.samplerate if info.samplerate > 0 else 0.0
            return {
                "sample_rate": int(info.samplerate),
                "channels": int(info.channels),
                "duration_seconds": float(duration),
                "frames": int(info.frames),
                "format": info.format or ext_fmt,
                "subtype": info.subtype,
            }
        except Exception:
            pass

        # Universal container inspection via PyAV (supports MP3, M4A, AAC, OGG, OPUS, FLAC, etc.)
        if PYAV_AVAILABLE:
            try:
                with av.open(file_path) as container:
                    audio_streams = [s for s in container.streams if s.type == "audio"]
                    if not audio_streams:
                        return {}
                    stream = audio_streams[0]
                    sr = int(stream.rate or self.target_sr)
                    channels = int(stream.channels or 1)
                    duration = 0.0
                    if container.duration is not None:
                        duration = float(container.duration / av.time_base)
                    elif stream.duration is not None and stream.time_base is not None:
                        duration = float(stream.duration * stream.time_base)
                    return {
                        "sample_rate": sr,
                        "channels": channels,
                        "duration_seconds": max(0.0, duration),
                        "frames": int(duration * sr),
                        "format": (container.format.name.split(",")[0].upper() if container.format else ext_fmt),
                        "codec": stream.codec_context.name if stream.codec_context else None,
                    }
            except Exception as e:
                logger.error(f"PyAV info error for {file_path}: {e}")

        return {}

    def stream_chunks(
        self,
        file_path: str,
        chunk_duration: float = 30.0,
        overlap: float = 2.0,
        target_sr: Optional[int] = None,
        mono: bool = True,
    ) -> Iterator[Dict[str, Any]]:
        """
        Stream overlapping audio chunks sequentially from disk in O(chunk_size) RAM.
        Covers the entire recording from first sample to last sample (suitable for 30+ hour files).
        Preserves original playback speed and pitch.
        """
        sr = target_sr or self.target_sr
        chunk_samples = max(1, int(round(chunk_duration * sr)))
        overlap_samples = max(0, min(chunk_samples - 1, int(round(overlap * sr))))
        step_samples = max(1, chunk_samples - overlap_samples)

        if PYAV_AVAILABLE:
            yield from self._stream_chunks_pyav(file_path, sr, chunk_samples, step_samples, mono)
            return

        # Fallback via soundfile block streaming (WAV/FLAC/OGG)
        yield from self._stream_chunks_soundfile(file_path, sr, chunk_samples, step_samples, mono)

    def _stream_chunks_pyav(
        self,
        file_path: str,
        sr: int,
        chunk_samples: int,
        step_samples: int,
        mono: bool,
    ) -> Iterator[Dict[str, Any]]:
        layout = "mono" if mono else "stereo"
        resampler = av.AudioResampler(format="flt", layout=layout, rate=sr)

        buffer = np.empty(0, dtype=np.float32)
        global_sample_offset = 0
        chunk_index = 0

        with av.open(file_path) as container:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                raise ValueError(f"No audio stream found in {file_path}")
            stream = audio_streams[0]

            for frame in container.decode(stream):
                resampled_frames = resampler.resample(frame)
                for rf in resampled_frames:
                    arr = rf.to_ndarray()
                    if arr.ndim > 1:
                        arr = np.mean(arr, axis=0) if mono else arr.reshape(-1)
                    arr = np.asarray(arr, dtype=np.float32).ravel()
                    if arr.size == 0:
                        continue
                    buffer = np.concatenate((buffer, arr))

                    while len(buffer) >= chunk_samples:
                        chunk_audio = buffer[:chunk_samples].copy()
                        start_sample = global_sample_offset
                        end_sample = start_sample + len(chunk_audio)
                        yield {
                            "audio": chunk_audio,
                            "sample_rate": sr,
                            "start_sample": start_sample,
                            "end_sample": end_sample,
                            "start_time": start_sample / sr,
                            "end_time": end_sample / sr,
                            "duration": len(chunk_audio) / sr,
                            "chunk_index": chunk_index,
                        }
                        chunk_index += 1
                        buffer = buffer[step_samples:]
                        global_sample_offset += step_samples

            # Flush resampler
            for rf in resampler.resample(None):
                arr = rf.to_ndarray()
                if arr.ndim > 1:
                    arr = np.mean(arr, axis=0) if mono else arr.reshape(-1)
                arr = np.asarray(arr, dtype=np.float32).ravel()
                if arr.size > 0:
                    buffer = np.concatenate((buffer, arr))

            while len(buffer) >= chunk_samples:
                chunk_audio = buffer[:chunk_samples].copy()
                start_sample = global_sample_offset
                end_sample = start_sample + len(chunk_audio)
                yield {
                    "audio": chunk_audio,
                    "sample_rate": sr,
                    "start_sample": start_sample,
                    "end_sample": end_sample,
                    "start_time": start_sample / sr,
                    "end_time": end_sample / sr,
                    "duration": len(chunk_audio) / sr,
                    "chunk_index": chunk_index,
                }
                chunk_index += 1
                buffer = buffer[step_samples:]
                global_sample_offset += step_samples

            # Emit remaining tail samples so every sample up to the end is covered
            if len(buffer) > 0:
                start_sample = global_sample_offset
                end_sample = start_sample + len(buffer)
                yield {
                    "audio": buffer.copy(),
                    "sample_rate": sr,
                    "start_sample": start_sample,
                    "end_sample": end_sample,
                    "start_time": start_sample / sr,
                    "end_time": end_sample / sr,
                    "duration": len(buffer) / sr,
                    "chunk_index": chunk_index,
                }

    def _stream_chunks_soundfile(
        self,
        file_path: str,
        sr: int,
        chunk_samples: int,
        step_samples: int,
        mono: bool,
    ) -> Iterator[Dict[str, Any]]:
        info = sf.info(file_path)
        orig_sr = info.samplerate
        block_size = max(1024, int(orig_sr * 10))
        buffer = np.empty(0, dtype=np.float32)
        global_sample_offset = 0
        chunk_index = 0

        with sf.SoundFile(file_path, mode="r") as f:
            while True:
                block = f.read(block_size, dtype="float32", always_2d=True)
                if len(block) == 0:
                    break
                if mono and block.shape[1] > 1:
                    block = np.mean(block, axis=1)
                else:
                    block = block[:, 0]
                if orig_sr != sr:
                    block = librosa.resample(block, orig_sr=orig_sr, target_sr=sr)
                buffer = np.concatenate((buffer, block.astype(np.float32)))

                while len(buffer) >= chunk_samples:
                    chunk_audio = buffer[:chunk_samples].copy()
                    start_sample = global_sample_offset
                    end_sample = start_sample + len(chunk_audio)
                    yield {
                        "audio": chunk_audio,
                        "sample_rate": sr,
                        "start_sample": start_sample,
                        "end_sample": end_sample,
                        "start_time": start_sample / sr,
                        "end_time": end_sample / sr,
                        "duration": len(chunk_audio) / sr,
                        "chunk_index": chunk_index,
                    }
                    chunk_index += 1
                    buffer = buffer[step_samples:]
                    global_sample_offset += step_samples

        if len(buffer) > 0:
            start_sample = global_sample_offset
            end_sample = start_sample + len(buffer)
            yield {
                "audio": buffer.copy(),
                "sample_rate": sr,
                "start_sample": start_sample,
                "end_sample": end_sample,
                "start_time": start_sample / sr,
                "end_time": end_sample / sr,
                "duration": len(buffer) / sr,
                "chunk_index": chunk_index,
            }

    def inspect_audio(self, y: np.ndarray, sr: int) -> Dict[str, Any]:
        """Inspect loudness, clipping, DC offset, and adaptive background noise floor."""
        if len(y) == 0:
            return {
                "rms_db": -120.0,
                "peak_db": -120.0,
                "crest_factor_db": 0.0,
                "noise_floor_db": -120.0,
                "snr_db": 0.0,
                "clipping_count": 0,
                "clipping_ratio": 0.0,
                "dc_offset": 0.0,
                "quality": "empty",
            }

        y_f = np.asarray(y, dtype=np.float32)
        dc_offset = float(np.mean(y_f))
        rms = float(np.sqrt(np.mean(y_f * y_f)))
        peak = float(np.max(np.abs(y_f)))
        rms_db = float(20.0 * np.log10(rms)) if rms > 1e-12 else -120.0
        peak_db = float(20.0 * np.log10(peak)) if peak > 1e-12 else -120.0
        crest_factor_db = max(0.0, peak_db - rms_db)

        clipping_count = int(np.sum(np.abs(y_f) >= 0.999))
        clipping_ratio = float(clipping_count / len(y_f))

        # Frame-level noise floor estimation (15th percentile of 50ms frames)
        frame_len = max(1, int(0.05 * sr))
        n_frames = len(y_f) // frame_len
        if n_frames >= 2:
            frames = y_f[:n_frames * frame_len].reshape(n_frames, frame_len)
            frame_rms = np.sqrt(np.mean(frames * frames, axis=1))
            frame_db = np.where(frame_rms > 1e-12, 20.0 * np.log10(np.maximum(frame_rms, 1e-12)), -120.0)
            noise_floor_db = float(np.percentile(frame_db, 15))
            active_peak_db = float(np.percentile(frame_db, 95))
            snr_db = max(0.0, active_peak_db - noise_floor_db)
        else:
            noise_floor_db = rms_db
            snr_db = 0.0

        quality = "good"
        if peak_db <= -75.0:
            quality = "silent_or_empty"
        elif clipping_ratio > 0.001:
            quality = "clipped"
        elif rms_db < -45.0:
            quality = "quiet"

        return {
            "rms_db": round(rms_db, 2),
            "peak_db": round(peak_db, 2),
            "crest_factor_db": round(crest_factor_db, 2),
            "noise_floor_db": round(noise_floor_db, 2),
            "snr_db": round(snr_db, 2),
            "clipping_count": clipping_count,
            "clipping_ratio": round(clipping_ratio, 6),
            "dc_offset": round(dc_offset, 6),
            "quality": quality,
        }

    def standardize_analysis_copy(
        self, y: np.ndarray, sr: int, target_rms_db: float = -20.0, max_gain_db: float = 18.0
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        """
        Prepare a standardized analysis copy WITHOUT modifying the original recording.
        - Removes DC offset if needed.
        - Conservative loudness normalization (never clips, never boosts pure silence, capped gain).
        - Preserves original pitch, playback speed, and full frequency spectrum.
        """
        stats = self.inspect_audio(y, sr)
        if len(y) == 0:
            return y, stats

        y_out = np.asarray(y, dtype=np.float32).copy()

        # Remove DC offset if present
        if abs(stats["dc_offset"]) > 1e-3:
            y_out = y_out - stats["dc_offset"]

        # Conservative loudness normalization only for audible non-silent signals
        rms_db = stats["rms_db"]
        peak = float(np.max(np.abs(y_out)))
        if -65.0 < rms_db < -22.0 and peak > 1e-6:
            desired_gain_db = min(max_gain_db, target_rms_db - rms_db)
            # Ensure peak never exceeds -1.0 dBFS (0.89125) to avoid introducing clipping
            max_safe_gain_db = 20.0 * np.log10(0.89125 / peak)
            applied_gain_db = min(desired_gain_db, max_safe_gain_db)
            if applied_gain_db > 0.5:
                gain = 10.0 ** (applied_gain_db / 20.0)
                y_out = np.clip(y_out * gain, -0.99, 0.99)
                stats["applied_gain_db"] = round(float(applied_gain_db), 2)
            else:
                stats["applied_gain_db"] = 0.0
        else:
            stats["applied_gain_db"] = 0.0

        return y_out, stats

    async def decode_audio(
        self, input_path: str, output_path: str, target_sr: Optional[int] = None
    ) -> Dict[str, Any]:
        """Decode audio file to normalized WAV analysis copy using PyAV or librosa/soundfile."""
        target_sr = target_sr or self.target_sr
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Prefer PyAV streaming decode (handles WAV, MP3, FLAC, M4A, AAC, OGG, OPUS, etc.)
        if PYAV_AVAILABLE:
            try:
                layout = "mono"
                resampler = av.AudioResampler(format="flt", layout=layout, rate=target_sr)
                with av.open(input_path) as container, sf.SoundFile(
                    str(output_path), mode="w", samplerate=target_sr, channels=1, subtype="PCM_16"
                ) as out_sf:
                    audio_streams = [s for s in container.streams if s.type == "audio"]
                    if not audio_streams:
                        raise ValueError("No audio streams found")
                    stream = audio_streams[0]
                    for frame in container.decode(stream):
                        for rf in resampler.resample(frame):
                            arr = rf.to_ndarray()
                            if arr.ndim > 1:
                                arr = np.mean(arr, axis=0)
                            out_sf.write(np.asarray(arr, dtype=np.float32).ravel())
                    for rf in resampler.resample(None):
                        arr = rf.to_ndarray()
                        if arr.ndim > 1:
                            arr = np.mean(arr, axis=0)
                        out_sf.write(np.asarray(arr, dtype=np.float32).ravel())

                info = await self.get_audio_info(str(output_path))
                logger.info(f"Decoded {input_path} -> {output_path} at {target_sr}Hz via PyAV")
                return {"success": True, "output_path": str(output_path), **info}
            except Exception as av_err:
                logger.warning(f"PyAV decode fallback for {input_path}: {av_err}")

        # Fallback: soundfile/librosa
        try:
            y, _ = librosa.load(input_path, sr=target_sr, mono=True)
            sf.write(str(output_path), y, target_sr, subtype="PCM_16")
            info = await self.get_audio_info(str(output_path))
            return {"success": True, "output_path": str(output_path), **info}
        except Exception as e:
            logger.error(f"Error decoding {input_path}: {e}")
            return {"success": False, "error": str(e)}

    async def load_audio(
        self, file_path: str, sr: Optional[int] = None, mono: bool = True
    ) -> Tuple[np.ndarray, int]:
        """Load audio file cleanly (prefers soundfile, falls back to PyAV/librosa)."""
        sr = sr or self.target_sr
        try:
            y, loaded_sr = sf.read(file_path, dtype="float32")
            if mono and y.ndim > 1:
                y = np.mean(y, axis=1)
            if loaded_sr != sr:
                y = librosa.resample(y, orig_sr=loaded_sr, target_sr=sr)
            return y.astype(np.float32), sr
        except Exception:
            y, loaded_sr = librosa.load(file_path, sr=sr, mono=mono)
            return y.astype(np.float32), loaded_sr

    async def normalize_audio(
        self, y: np.ndarray, target_db: float = -20.0
    ) -> np.ndarray:
        """Normalize audio conservatively to target dB level without clipping."""
        y_std, _ = self.standardize_analysis_copy(y, self.target_sr, target_rms_db=target_db)
        return y_std

    async def split_channels(self, input_path: str, output_dir: str) -> List[str]:
        """Split multi-channel audio into separate WAV channel files."""
        output_dir_path = Path(output_dir)
        output_dir_path.mkdir(parents=True, exist_ok=True)
        y, file_sr = sf.read(input_path, dtype="float32", always_2d=True)
        output_paths = []
        for i in range(y.shape[1]):
            out_path = output_dir_path / f"{Path(input_path).stem}_ch{i}.wav"
            sf.write(str(out_path), y[:, i], file_sr, subtype="PCM_16")
            output_paths.append(str(out_path))
        return output_paths

    async def get_rms_level(self, y: np.ndarray) -> float:
        rms = float(np.sqrt(np.mean(np.asarray(y, dtype=np.float32) ** 2))) if len(y) > 0 else 0.0
        return float(20 * np.log10(rms)) if rms > 1e-12 else -120.0

    def extract_span(
        self, file_path: str, start_time: float, end_time: float, target_sr: int = 22050
    ) -> Optional[np.ndarray]:
        """Extract an exact [start_time, end_time] mono float32 audio span using PyAV or soundfile."""
        if end_time <= start_time:
            return None
        try:
            import av
            container = av.open(file_path)
            stream = container.streams.audio[0]
            resampler = av.AudioResampler(format="flt", layout="mono", rate=target_sr)
            seek_ts = max(0, int(max(0.0, start_time - 0.5) / float(stream.time_base)))
            container.seek(seek_ts, stream=stream)
            collected = []
            first_ts = None
            for packet in container.demux(stream):
                for frame in packet.decode():
                    if frame.pts is None:
                        continue
                    f_start = float(frame.pts * stream.time_base)
                    if f_start > end_time + 0.1:
                        break
                    for rf in resampler.resample(frame):
                        arr = rf.to_ndarray().flatten().astype(np.float32)
                        if first_ts is None:
                            first_ts = f_start
                        collected.append((f_start, arr))
                else:
                    continue
                break
            container.close()
            if not collected:
                return None
            audio = np.concatenate([a for _, a in collected])
            base_t = collected[0][0]
            rel_s = max(0, int(round((start_time - base_t) * target_sr)))
            rel_e = min(len(audio), int(round((end_time - base_t) * target_sr)))
            if rel_e - rel_s > 64:
                return audio[rel_s:rel_e].astype(np.float32)
            return None
        except Exception as e:
            logger.debug(f"PyAV extract_span fallback for {file_path}: {e}")
            try:
                with sf.SoundFile(file_path) as f:
                    sr_orig = f.samplerate
                    s_idx = max(0, int(round(start_time * sr_orig)))
                    n_frames = max(1, int(round((end_time - start_time) * sr_orig)))
                    f.seek(s_idx)
                    data = f.read(n_frames, dtype="float32", always_2d=True)
                    mono = np.mean(data, axis=1)
                    if sr_orig != target_sr and len(mono) > 0:
                        from scipy.signal import resample_poly
                        from math import gcd
                        g = gcd(int(sr_orig), int(target_sr))
                        mono = resample_poly(mono, int(target_sr) // g, int(sr_orig) // g).astype(np.float32)
                    return mono
            except Exception as e2:
                logger.warning(f"Failed to extract span [{start_time:.2f}, {end_time:.2f}]: {e2}")
                return None

    async def get_peak_level(self, y: np.ndarray) -> float:
        peak = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
        return float(20 * np.log10(peak)) if peak > 1e-12 else -120.0
