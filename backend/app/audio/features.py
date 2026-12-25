import logging
from typing import List, Dict, Any
import numpy as np
from scipy.signal import stft as scipy_stft
from scipy.fft import dct

logger = logging.getLogger(__name__)


def _hz_to_mel(hz: np.ndarray) -> np.ndarray:
    return 2595.0 * np.log10(1.0 + hz / 700.0)


def _mel_to_hz(mel: np.ndarray) -> np.ndarray:
    return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)


def _mel_filterbank(sr: int, n_fft: int, n_mels: int, fmin: float, fmax: float) -> np.ndarray:
    fmax = min(fmax, sr / 2.0)
    mel_points = np.linspace(_hz_to_mel(np.array([fmin]))[0], _hz_to_mel(np.array([fmax]))[0], n_mels + 2)
    hz_points = _mel_to_hz(mel_points)
    bins = np.floor((n_fft + 1) * hz_points / sr).astype(int)
    bins = np.clip(bins, 0, n_fft // 2)

    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(1, n_mels + 1):
        f_left, f_center, f_right = bins[m - 1], bins[m], bins[m + 1]
        if f_center > f_left:
            fb[m - 1, f_left:f_center] = (np.arange(f_left, f_center) - f_left) / (f_center - f_left)
        if f_right > f_center:
            fb[m - 1, f_center:f_right] = (f_right - np.arange(f_center, f_right)) / (f_right - f_center)
    return fb


class FeatureExtractor:
    """Extract universal acoustic features using pure NumPy/SciPy (numba-free)."""

    def __init__(
        self,
        sample_rate: int = 22050,
        n_fft: int = 2048,
        hop_length: int = 512,
        n_mels: int = 128,
        n_mfcc: int = 20,
        fmin: float = 20.0,
        fmax: float = 11000.0,
    ):
        self.sr = sample_rate
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.n_mels = n_mels
        self.n_mfcc = n_mfcc
        self.fmin = fmin
        self.fmax = min(fmax, sample_rate / 2.0)
        self._mel_fb = _mel_filterbank(self.sr, self.n_fft, self.n_mels, self.fmin, self.fmax)

    def _stft_mag(self, y: np.ndarray):
        y_f = np.asarray(y, dtype=np.float32)
        if len(y_f) < self.n_fft:
            y_f = np.pad(y_f, (0, self.n_fft - len(y_f)))
        noverlap = max(0, self.n_fft - self.hop_length)
        freqs, _, Zxx = scipy_stft(
            y_f, fs=self.sr, window="hann", nperseg=self.n_fft, noverlap=noverlap, boundary="zeros", padded=True
        )
        return np.abs(Zxx), freqs

    def extract_all_features(self, y: np.ndarray) -> Dict[str, Any]:
        """Extract comprehensive feature set from audio."""
        features: Dict[str, Any] = {}
        mag, freqs = self._stft_mag(y)

        features.update(self._extract_spectral_features(mag, freqs))
        mel_db = self._extract_mel_spectrogram_from_mag(mag)
        features["mfcc"] = self._extract_mfcc_from_mel(mel_db).tolist()
        features["mel_spectrogram"] = mel_db.tolist()
        features.update(self._extract_temporal_features(y))
        features.update(self._extract_tonality_features(mag, freqs))
        return features

    def _extract_spectral_features(self, mag: np.ndarray, freqs: np.ndarray) -> Dict[str, float]:
        mag_sum = np.sum(mag, axis=0) + 1e-10
        freqs_col = freqs[:, None]

        centroid = np.sum(freqs_col * mag, axis=0) / mag_sum
        bandwidth = np.sqrt(np.sum(((freqs_col - centroid[None, :]) ** 2) * mag, axis=0) / mag_sum)

        # Spectral rolloff (85% energy)
        cum_energy = np.cumsum(mag, axis=0)
        threshold = 0.85 * cum_energy[-1:, :]
        rolloff_idx = np.argmax(cum_energy >= threshold, axis=0)
        rolloff = freqs[rolloff_idx]

        # Spectral flatness (geometric mean / arithmetic mean)
        mag_safe = np.maximum(mag, 1e-10)
        gmean = np.exp(np.mean(np.log(mag_safe), axis=0))
        amean = np.mean(mag_safe, axis=0)
        flatness = gmean / (amean + 1e-10)

        return {
            "spectral_centroid_mean": float(np.mean(centroid)),
            "spectral_centroid_std": float(np.std(centroid)),
            "spectral_bandwidth_mean": float(np.mean(bandwidth)),
            "spectral_bandwidth_std": float(np.std(bandwidth)),
            "spectral_rolloff_mean": float(np.mean(rolloff)),
            "spectral_rolloff_std": float(np.std(rolloff)),
            "spectral_flatness_mean": float(np.mean(flatness)),
            "spectral_flatness_std": float(np.std(flatness)),
        }

    def _extract_mel_spectrogram_from_mag(self, mag: np.ndarray) -> np.ndarray:
        power = mag ** 2
        mel_spec = np.dot(self._mel_fb, power)
        ref = float(np.max(mel_spec)) if np.max(mel_spec) > 0 else 1.0
        mel_db = 10.0 * np.log10(np.maximum(mel_spec, 1e-10) / ref)
        return np.maximum(mel_db, -80.0)

    def _extract_mfcc_from_mel(self, mel_db: np.ndarray) -> np.ndarray:
        mfcc = dct(mel_db, type=2, axis=0, norm="ortho")[:self.n_mfcc, :]
        return np.vstack([np.mean(mfcc, axis=1), np.std(mfcc, axis=1)]).T

    def _extract_temporal_features(self, y: np.ndarray) -> Dict[str, float]:
        y_f = np.asarray(y, dtype=np.float32)
        if len(y_f) < self.n_fft:
            y_f = np.pad(y_f, (0, self.n_fft - len(y_f)))
        n_frames = max(1, 1 + (len(y_f) - self.n_fft) // self.hop_length)
        shape = (n_frames, self.n_fft)
        strides = (y_f.strides[0] * self.hop_length, y_f.strides[0])
        frames = np.lib.stride_tricks.as_strided(y_f, shape=shape, strides=strides)

        rms = np.sqrt(np.mean(frames * frames, axis=1))
        signs = np.signbit(frames)
        zcr = np.mean(signs[:, 1:] != signs[:, :-1], axis=1)

        return {
            "zero_crossing_rate_mean": float(np.mean(zcr)),
            "zero_crossing_rate_std": float(np.std(zcr)),
            "rms_mean": float(np.mean(rms)),
            "rms_std": float(np.std(rms)),
            "tempo": 0.0,
        }

    def _extract_tonality_features(self, mag: np.ndarray, freqs: np.ndarray) -> Dict[str, float]:
        features: Dict[str, float] = {}
        valid = freqs > 20.0
        if np.any(valid):
            mag_v = mag[valid, :]
            freqs_v = freqs[valid]
            peak_idx = np.argmax(mag_v, axis=0)
            pitches = freqs_v[peak_idx]
            if len(pitches) > 0:
                features["pitch_mean"] = float(np.mean(pitches))
                features["pitch_std"] = float(np.std(pitches))
                features["pitch_min"] = float(np.min(pitches))
                features["pitch_max"] = float(np.max(pitches))
        return features

    def extract_features_for_segment(
        self, y: np.ndarray, start_sample: int, end_sample: int
    ) -> Dict[str, Any]:
        segment = y[start_sample:end_sample]
        if len(segment) < self.n_fft:
            segment = np.pad(segment, (0, self.n_fft - len(segment)))
        return self.extract_all_features(segment)

    def compute_similarity(
        self, features1: Dict[str, Any], features2: Dict[str, Any]
    ) -> float:
        mfcc1 = np.array(features1.get("mfcc", []))
        mfcc2 = np.array(features2.get("mfcc", []))
        if mfcc1.size == 0 or mfcc2.size == 0:
            return 0.0
        v1 = mfcc1.flatten()
        v2 = mfcc2.flatten()
        min_len = min(len(v1), len(v2))
        v1 = v1[:min_len]
        v2 = v2[:min_len]
        dot = np.dot(v1, v2)
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return float(dot / (norm1 * norm2))
