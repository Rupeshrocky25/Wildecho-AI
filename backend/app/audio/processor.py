import os
import asyncio
import logging
from pathlib import Path
from typing import Optional, Tuple, List, Dict, Any
import numpy as np
import librosa
import soundfile as sf
import ffmpeg
from pydub import AudioSegment

from app.core.config import settings

logger = logging.getLogger(__name__)


class AudioProcessor:
    """Handles audio decoding, normalization, and preprocessing."""

    def __init__(self):
        self.target_sr = settings.TARGET_SAMPLE_RATE

    async def decode_audio(
        self, input_path: str, output_path: str, target_sr: Optional[int] = None
    ) -> Dict[str, Any]:
        """Decode audio file to WAV format with target sample rate."""
        target_sr = target_sr or self.target_sr
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            # First try librosa and soundfile (pure Python, bundled libsndfile)
            y, sr = librosa.load(input_path, sr=target_sr, mono=True)
            sf.write(str(output_path), y, target_sr, subtype="PCM_16")
            info = await self.get_audio_info(str(output_path))
            logger.info(f"Decoded {input_path} -> {output_path} at {target_sr}Hz via soundfile/librosa")
            return {
                "success": True,
                "output_path": str(output_path),
                **info,
            }
        except Exception as ls_err:
            logger.info(f"Soundfile/librosa decode note: {ls_err}, trying ffmpeg")

        try:
            # Use ffmpeg for robust decoding if available
            stream = ffmpeg.input(input_path)
            stream = ffmpeg.output(
                stream,
                str(output_path),
                acodec="pcm_s16le",
                ar=str(target_sr),
                ac=1,  # Convert to mono for analysis
                **{"map_metadata": "-1"},  # Strip metadata
            )
            ffmpeg.run(stream, overwrite_output=True, capture_stdout=True, capture_stderr=True)

            # Get audio info
            info = await self.get_audio_info(str(output_path))

            logger.info(f"Decoded {input_path} -> {output_path} at {target_sr}Hz")
            return {
                "success": True,
                "output_path": str(output_path),
                **info,
            }

        except Exception as e:
            logger.error(f"Error decoding {input_path}: {e}")
            return {"success": False, "error": str(e)}

    async def get_audio_info(self, file_path: str) -> Dict[str, Any]:
        """Get audio file information."""
        try:
            info = sf.info(file_path)
            duration = info.frames / info.samplerate if info.samplerate > 0 else 0
            return {
                "sample_rate": info.samplerate,
                "channels": info.channels,
                "duration_seconds": duration,
                "frames": info.frames,
                "format": info.format,
                "subtype": info.subtype,
            }
        except Exception as e:
            logger.error(f"Error getting audio info for {file_path}: {e}")
            return {}

    async def load_audio(
        self, file_path: str, sr: Optional[int] = None, mono: bool = True
    ) -> Tuple[np.ndarray, int]:
        """Load audio file using librosa."""
        sr = sr or self.target_sr
        try:
            y, loaded_sr = librosa.load(file_path, sr=sr, mono=mono)
            return y, loaded_sr
        except Exception as e:
            logger.error(f"Error loading audio {file_path}: {e}")
            raise

    async def normalize_audio(
        self, y: np.ndarray, target_db: float = -20.0
    ) -> np.ndarray:
        """Normalize audio to target dB level."""
        rms = np.sqrt(np.mean(y**2))
        if rms > 0:
            current_db = 20 * np.log10(rms)
            gain_db = target_db - current_db
            gain = 10 ** (gain_db / 20)
            y = y * gain
            # Prevent clipping
            y = np.clip(y, -1.0, 1.0)
        return y

    async def apply_highpass_filter(
        self, y: np.ndarray, sr: int, cutoff: float = 80.0
    ) -> np.ndarray:
        """Apply high-pass filter to remove low-frequency noise."""
        from scipy.signal import butter, filtfilt
        nyquist = sr / 2
        normal_cutoff = cutoff / nyquist
        b, a = butter(4, normal_cutoff, btype="high")
        return filtfilt(b, a, y)

    async def reduce_noise(
        self, y: np.ndarray, sr: int, stationary: bool = False
    ) -> np.ndarray:
        """Simple spectral gating noise reduction."""
        try:
            import noisereduce as nr
            return nr.reduce_noise(y=y, sr=sr, stationary=stationary)
        except ImportError:
            logger.warning("noisereduce not available, skipping noise reduction")
            return y

    async def split_channels(self, input_path: str, output_dir: str) -> List[str]:
        """Split multi-channel audio into separate channel files."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            audio = AudioSegment.from_file(input_path)
            channels = audio.split_to_mono()
            output_paths = []

            for i, channel in enumerate(channels):
                output_path = output_dir / f"{Path(input_path).stem}_ch{i}.wav"
                channel.export(str(output_path), format="wav")
                output_paths.append(str(output_path))

            return output_paths
        except Exception as e:
            logger.error(f"Error splitting channels for {input_path}: {e}")
            raise

    async def extract_segment(
        self,
        input_path: str,
        output_path: str,
        start_time: float,
        end_time: float,
    ) -> bool:
        """Extract a time segment from audio file."""
        try:
            stream = ffmpeg.input(input_path, ss=start_time, t=end_time - start_time)
            stream = ffmpeg.output(
                stream,
                output_path,
                acodec="pcm_s16le",
                **{"map_metadata": "-1"},
            )
            ffmpeg.run(stream, overwrite_output=True, capture_stdout=True, capture_stderr=True)
            return True
        except ffmpeg.Error as e:
            logger.error(f"Error extracting segment: {e}")
            return False

    async def get_rms_level(self, y: np.ndarray) -> float:
        """Calculate RMS level in dB."""
        rms = np.sqrt(np.mean(y**2))
        return 20 * np.log10(rms) if rms > 0 else -120.0

    async def get_peak_level(self, y: np.ndarray) -> float:
        """Calculate peak level in dB."""
        peak = np.max(np.abs(y))
        return 20 * np.log10(peak) if peak > 0 else -120.0