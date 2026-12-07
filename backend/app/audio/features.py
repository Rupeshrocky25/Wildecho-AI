import numpy as np
import librosa
import logging
from typing import List, Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)


class FeatureExtractor:
    """Extract acoustic features from audio signals."""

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
        self.fmax = fmax

    def extract_all_features(self, y: np.ndarray) -> Dict[str, Any]:
        """Extract comprehensive feature set from audio."""
        features = {}

        # Basic spectral features
        features.update(self._extract_spectral_features(y))

        # MFCCs
        features["mfcc"] = self._extract_mfcc(y).tolist()

        # Mel spectrogram
        features["mel_spectrogram"] = self._extract_mel_spectrogram(y).tolist()

        # Temporal features
        features.update(self._extract_temporal_features(y))

        # Tonality features
        features.update(self._extract_tonality_features(y))

        return features

    def _extract_spectral_features(self, y: np.ndarray) -> Dict[str, float]:
        """Extract spectral shape features."""
        stft = np.abs(librosa.stft(y, n_fft=self.n_fft, hop_length=self.hop_length))
        freqs = librosa.fft_frequencies(sr=self.sr, n_fft=self.n_fft)

        # Spectral centroid
        centroid = librosa.feature.spectral_centroid(
            S=stft, sr=self.sr, n_fft=self.n_fft, hop_length=self.hop_length
        )
        features = {
            "spectral_centroid_mean": float(np.mean(centroid)),
            "spectral_centroid_std": float(np.std(centroid)),
        }

        # Spectral bandwidth
        bandwidth = librosa.feature.spectral_bandwidth(
            S=stft, sr=self.sr, n_fft=self.n_fft, hop_length=self.hop_length
        )
        features.update({
            "spectral_bandwidth_mean": float(np.mean(bandwidth)),
            "spectral_bandwidth_std": float(np.std(bandwidth)),
        })

        # Spectral rolloff
        rolloff = librosa.feature.spectral_rolloff(
            S=stft, sr=self.sr, n_fft=self.n_fft, hop_length=self.hop_length
        )
        features.update({
            "spectral_rolloff_mean": float(np.mean(rolloff)),
            "spectral_rolloff_std": float(np.std(rolloff)),
        })

        # Spectral contrast
        contrast = librosa.feature.spectral_contrast(
            S=stft, sr=self.sr, n_fft=self.n_fft, hop_length=self.hop_length
        )
        features.update({
            f"spectral_contrast_{i}_mean": float(np.mean(contrast[i]))
            for i in range(contrast.shape[0])
        })

        # Spectral flatness
        flatness = librosa.feature.spectral_flatness(
            S=stft, n_fft=self.n_fft, hop_length=self.hop_length
        )
        features.update({
            "spectral_flatness_mean": float(np.mean(flatness)),
            "spectral_flatness_std": float(np.std(flatness)),
        })

        return features

    def _extract_mfcc(self, y: np.ndarray) -> np.ndarray:
        """Extract MFCC features."""
        mfcc = librosa.feature.mfcc(
            y=y,
            sr=self.sr,
            n_mfcc=self.n_mfcc,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            fmin=self.fmin,
            fmax=self.fmax,
        )
        # Return mean and std across time
        return np.vstack([np.mean(mfcc, axis=1), np.std(mfcc, axis=1)]).T

    def _extract_mel_spectrogram(self, y: np.ndarray) -> np.ndarray:
        """Extract mel spectrogram."""
        mel_spec = librosa.feature.melspectrogram(
            y=y,
            sr=self.sr,
            n_fft=self.n_fft,
            hop_length=self.hop_length,
            n_mels=self.n_mels,
            fmin=self.fmin,
            fmax=self.fmax,
        )
        # Convert to dB scale
        mel_db = librosa.power_to_db(mel_spec, ref=np.max)
        return mel_db

    def _extract_temporal_features(self, y: np.ndarray) -> Dict[str, float]:
        """Extract temporal features."""
        # Zero crossing rate
        zcr = librosa.feature.zero_crossing_rate(
            y, frame_length=self.n_fft, hop_length=self.hop_length
        )
        features = {
            "zero_crossing_rate_mean": float(np.mean(zcr)),
            "zero_crossing_rate_std": float(np.std(zcr)),
        }

        # RMS energy
        rms = librosa.feature.rms(
            y=y, frame_length=self.n_fft, hop_length=self.hop_length
        )
        features.update({
            "rms_mean": float(np.mean(rms)),
            "rms_std": float(np.std(rms)),
        })

        # Tempo estimation
        try:
            tempo, _ = librosa.beat.beat_track(y=y, sr=self.sr)
            features["tempo"] = float(tempo)
        except:
            features["tempo"] = 0.0

        return features

    def _extract_tonality_features(self, y: np.ndarray) -> Dict[str, float]:
        """Extract tonality/pitch features."""
        features = {}

        # Chroma features
        try:
            chroma = librosa.feature.chroma_stft(
                y=y, sr=self.sr, n_fft=self.n_fft, hop_length=self.hop_length
            )
            features.update({
                f"chroma_{i}_mean": float(np.mean(chroma[i]))
                for i in range(chroma.shape[0])
            })
        except:
            pass

        # Pitch estimation using piptrack
        try:
            pitches, magnitudes = librosa.piptrack(
                y=y, sr=self.sr, n_fft=self.n_fft, hop_length=self.hop_length
            )
            # Get dominant pitch per frame
            pitch_values = []
            for t in range(pitches.shape[1]):
                index = magnitudes[:, t].argmax()
                pitch = pitches[index, t]
                if pitch > 0:
                    pitch_values.append(pitch)
            if pitch_values:
                features["pitch_mean"] = float(np.mean(pitch_values))
                features["pitch_std"] = float(np.std(pitch_values))
                features["pitch_min"] = float(np.min(pitch_values))
                features["pitch_max"] = float(np.max(pitch_values))
        except:
            pass

        return features

    def extract_features_for_segment(
        self, y: np.ndarray, start_sample: int, end_sample: int
    ) -> Dict[str, Any]:
        """Extract features for a specific segment."""
        segment = y[start_sample:end_sample]
        if len(segment) < self.n_fft:
            # Pad if too short
            segment = np.pad(segment, (0, self.n_fft - len(segment)))
        return self.extract_all_features(segment)

    def compute_similarity(
        self, features1: Dict[str, Any], features2: Dict[str, Any]
    ) -> float:
        """Compute similarity between two feature sets."""
        # Use MFCC cosine similarity as primary metric
        mfcc1 = np.array(features1.get("mfcc", []))
        mfcc2 = np.array(features2.get("mfcc", []))

        if mfcc1.size == 0 or mfcc2.size == 0:
            return 0.0

        # Flatten and normalize
        v1 = mfcc1.flatten()
        v2 = mfcc2.flatten()

        # Make same length
        min_len = min(len(v1), len(v2))
        v1 = v1[:min_len]
        v2 = v2[:min_len]

        # Cosine similarity
        dot = np.dot(v1, v2)
        norm1 = np.linalg.norm(v1)
        norm2 = np.linalg.norm(v2)

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return float(dot / (norm1 * norm2))