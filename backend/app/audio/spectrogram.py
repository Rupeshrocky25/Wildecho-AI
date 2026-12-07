import os
import logging
from pathlib import Path
from typing import Optional, Tuple, Dict, Any
import numpy as np
import librosa
import librosa.display
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from io import BytesIO
import base64

logger = logging.getLogger(__name__)


class SpectrogramGenerator:
    """Generate spectrogram visualizations for audio."""

    def __init__(
        self,
        sample_rate: int = 22050,
        n_fft: int = 2048,
        hop_length: int = 512,
        n_mels: int = 128,
        fmin: float = 20.0,
        fmax: float = 11000.0,
    ):
        self.sr = sample_rate
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.n_mels = n_mels
        self.fmin = fmin
        self.fmax = fmax

    def generate_mel_spectrogram(
        self, y: np.ndarray, sr: Optional[int] = None
    ) -> np.ndarray:
        """Generate mel spectrogram as dB-scaled array."""
        sr = sr or self.sr
        mel_spec = librosa.feature.melspectrogram(
            y=y,
            sr=sr,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            n_mels=self.n_mels,
            fmin=self.fmin,
            fmax=self.fmax,
        )
        mel_db = librosa.power_to_db(mel_spec, ref=np.max)
        return mel_db

    def generate_linear_spectrogram(
        self, y: np.ndarray, sr: Optional[int] = None
    ) -> np.ndarray:
        """Generate linear frequency spectrogram as dB-scaled array."""
        sr = sr or self.sr
        stft = np.abs(librosa.stft(y, n_fft=self.n_fft, hop_length=self.hop_length))
        stft_db = librosa.amplitude_to_db(stft, ref=np.max)
        return stft_db

    def save_spectrogram_image(
        self,
        y: np.ndarray,
        output_path: str,
        sr: Optional[int] = None,
        title: Optional[str] = None,
        figsize: Tuple[int, int] = (10, 4),
        cmap: str = "magma",
    ) -> bool:
        """Save spectrogram as image file."""
        sr = sr or self.sr
        try:
            mel_db = self.generate_mel_spectrogram(y, sr)

            fig, ax = plt.subplots(figsize=figsize)
            img = librosa.display.specshow(
                mel_db,
                sr=sr,
                hop_length=self.hop_length,
                x_axis="time",
                y_axis="mel",
                fmin=self.fmin,
                fmax=self.fmax,
                ax=ax,
                cmap=cmap,
            )

            if title:
                ax.set_title(title)

            fig.colorbar(img, ax=ax, format="%+2.0f dB")
            plt.tight_layout()

            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            plt.savefig(output_path, dpi=150, bbox_inches="tight")
            plt.close(fig)

            return True

        except Exception as e:
            logger.error(f"Error saving spectrogram: {e}")
            return False

    def generate_spectrogram_base64(
        self,
        y: np.ndarray,
        sr: Optional[int] = None,
        figsize: Tuple[int, int] = (8, 3),
        cmap: str = "magma",
    ) -> Optional[str]:
        """Generate spectrogram as base64 encoded PNG."""
        sr = sr or self.sr
        try:
            mel_db = self.generate_mel_spectrogram(y, sr)

            fig, ax = plt.subplots(figsize=figsize)
            img = librosa.display.specshow(
                mel_db,
                sr=sr,
                hop_length=self.hop_length,
                x_axis="time",
                y_axis="mel",
                fmin=self.fmin,
                fmax=self.fmax,
                ax=ax,
                cmap=cmap,
            )

            fig.colorbar(img, ax=ax, format="%+2.0f dB")
            plt.tight_layout()

            buf = BytesIO()
            plt.savefig(buf, format="png", dpi=100, bbox_inches="tight")
            plt.close(fig)

            buf.seek(0)
            img_base64 = base64.b64encode(buf.read()).decode("utf-8")
            return f"data:image/png;base64,{img_base64}"

        except Exception as e:
            logger.error(f"Error generating base64 spectrogram: {e}")
            return None

    def generate_spectrogram_data(
        self,
        y: np.ndarray,
        sr: Optional[int] = None,
        max_freq_bins: int = 256,
        max_time_bins: int = 512,
    ) -> Dict[str, Any]:
        """Generate spectrogram data for frontend visualization."""
        sr = sr or self.sr
        mel_db = self.generate_mel_spectrogram(y, sr)

        # Downsample if needed
        if mel_db.shape[0] > max_freq_bins:
            # Average pool frequency dimension
            factor = mel_db.shape[0] // max_freq_bins + 1
            new_shape = (max_freq_bins, mel_db.shape[1])
            mel_ds = np.zeros(new_shape)
            for i in range(max_freq_bins):
                start = i * factor
                end = min((i + 1) * factor, mel_db.shape[0])
                mel_ds[i] = np.mean(mel_db[start:end], axis=0)
            mel_db = mel_ds

        if mel_db.shape[1] > max_time_bins:
            factor = mel_db.shape[1] // max_time_bins + 1
            new_shape = (mel_db.shape[0], max_time_bins)
            mel_ds = np.zeros(new_shape)
            for i in range(max_time_bins):
                start = i * factor
                end = min((i + 1) * factor, mel_db.shape[1])
                mel_ds[:, i] = np.mean(mel_db[:, start:end], axis=1)
            mel_db = mel_ds

        # Normalize to 0-1 for visualization
        mel_min, mel_max = mel_db.min(), mel_db.max()
        if mel_max > mel_min:
            mel_normalized = (mel_db - mel_min) / (mel_max - mel_min)
        else:
            mel_normalized = np.zeros_like(mel_db)

        # Frequency axis
        freqs = librosa.mel_frequencies(n_mels=mel_db.shape[0], fmin=self.fmin, fmax=self.fmax)
        # Time axis
        times = librosa.frames_to_time(
            np.arange(mel_db.shape[1]), sr=sr, hop_length=self.hop_length
        )

        return {
            "data": mel_normalized.tolist(),
            "frequencies": freqs.tolist(),
            "times": times.tolist(),
            "sample_rate": sr,
            "hop_length": self.hop_length,
            "n_mels": mel_db.shape[0],
            "duration": times[-1] if len(times) > 0 else 0,
        }

    def generate_waveform_data(
        self, y: np.ndarray, sr: Optional[int] = None, max_points: int = 2000
    ) -> Dict[str, Any]:
        """Generate waveform data for frontend visualization."""
        sr = sr or self.sr

        # Downsample for visualization
        if len(y) > max_points:
            factor = len(y) // max_points + 1
            y_ds = y[::factor]
        else:
            y_ds = y

        times = np.arange(len(y_ds)) * (len(y) / sr) / len(y_ds)

        return {
            "amplitude": y_ds.tolist(),
            "times": times.tolist(),
            "sample_rate": sr,
            "duration": len(y) / sr,
        }