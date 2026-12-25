import os
import csv
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmbeddingGenerator:
    """Generate universal acoustic embeddings using locally stored pretrained models."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        model_path: Optional[str] = None,
        device: Optional[str] = None,
    ):
        self.model_name = (model_name or settings.EMBEDDING_MODEL_NAME).lower()
        self.model_path = model_path
        self.device = device or self._detect_device()
        self.model = None
        self.labels: List[str] = []
        self.model_version = "uninitialized"
        self.embedding_dim = 2048 if self.model_name == "panns" else settings.EMBEDDING_DIMENSION
        self._load_model()

    @staticmethod
    def _detect_device() -> str:
        try:
            import torch
            if torch.cuda.is_available():
                return "cuda"
        except Exception:
            pass
        return "cpu"

    def _load_model(self):
        """Load the embedding model strictly from local disk (no internet)."""
        try:
            if self.model_name == "panns":
                self._load_panns()
            elif self.model_name == "birdnet":
                self._load_birdnet()
            elif self.model_name == "perch":
                self._load_perch()
            elif self.model_name == "custom":
                self._load_custom()
            else:
                logger.warning(f"Unknown embedding model '{self.model_name}', using spectral fallback")
                self.model = None
                self.model_version = "spectral_fallback_v1"
        except Exception as e:
            logger.error(f"Failed to load embedding model {self.model_name}: {e}")
            self.model = None
            self.model_version = "spectral_fallback_v1"

    def _load_panns(self):
        """Load local PANNs Cnn14 pretrained model (2048-dim universal audio representation)."""
        import torch
        from panns_inference.models import Cnn14

        from app.core.config import DEFAULT_STORAGE_ROOT
        default_ckpt = Path(settings.STORAGE_ROOT) / settings.MODELS_PATH / "panns" / "Cnn14_mAP=0.431.pth"
        fallback_ckpt = DEFAULT_STORAGE_ROOT / settings.MODELS_PATH / "panns" / "Cnn14_mAP=0.431.pth"
        ckpt_path = Path(self.model_path) if self.model_path else (default_ckpt if default_ckpt.exists() else fallback_ckpt)

        if not ckpt_path.exists() or ckpt_path.stat().st_size < 100_000_000:
            logger.warning(f"Local PANNs checkpoint not found at {ckpt_path}; using spectral fallback")
            self.model = None
            self.embedding_dim = 2048
            self.model_version = "spectral_fallback_v1"
            return

        labels_path = ckpt_path.parent / "class_labels_indices.csv"
        if labels_path.exists():
            with open(labels_path, "r", encoding="utf-8") as f:
                rows = list(csv.reader(f))
                self.labels = [r[2] for r in rows[1:] if len(r) >= 3]

        classes_num = len(self.labels) if self.labels else 527
        model = Cnn14(
            sample_rate=32000,
            window_size=1024,
            hop_size=320,
            mel_bins=64,
            fmin=50,
            fmax=14000,
            classes_num=classes_num,
        )
        checkpoint = torch.load(str(ckpt_path), map_location=self.device, weights_only=False)
        model.load_state_dict(checkpoint["model"])
        model.to(self.device)
        model.eval()

        self.model = model
        self.embedding_dim = 2048
        self.model_version = "panns_cnn14_audioset_v1"
        logger.info(f"Loaded local PANNs Cnn14 model on device={self.device} from {ckpt_path}")

    def _load_birdnet(self):
        """Load BirdNET model for embeddings (optional wildlife-specific path)."""
        try:
            import tensorflow as tf
            from tensorflow.keras.models import load_model

            if self.model_path and Path(self.model_path).exists():
                loaded = load_model(self.model_path)
                self.model = tf.keras.Model(
                    inputs=loaded.input,
                    outputs=loaded.get_layer("global_average_pooling2d").output,
                )
                self.model_version = "birdnet_local_v1"
            else:
                logger.warning("BirdNET model path not provided, using spectral fallback")
                self.model = None
                self.model_version = "spectral_fallback_v1"
            self.embedding_dim = 1024
        except ImportError:
            logger.warning("TensorFlow not available for BirdNET embeddings")
            self.model = None
            self.embedding_dim = 1024
            self.model_version = "spectral_fallback_v1"
        except Exception as e:
            logger.error(f"Error loading BirdNET: {e}")
            self.model = None
            self.model_version = "spectral_fallback_v1"

    def _load_perch(self):
        """Load Perch model for embeddings."""
        try:
            import torch

            if self.model_path and Path(self.model_path).exists():
                self.model = torch.jit.load(self.model_path, map_location=self.device)
                self.model_version = "perch_local_v1"
            else:
                logger.warning("Perch model path not provided")
                self.model = None
                self.model_version = "spectral_fallback_v1"
            self.embedding_dim = 1280
        except ImportError:
            logger.warning("PyTorch not available for Perch embeddings")
            self.model = None
            self.model_version = "spectral_fallback_v1"
        except Exception as e:
            logger.error(f"Error loading Perch: {e}")
            self.model = None
            self.model_version = "spectral_fallback_v1"

    def _load_custom(self):
        """Load custom embedding model."""
        try:
            import torch

            if self.model_path and Path(self.model_path).exists():
                self.model = torch.jit.load(self.model_path, map_location=self.device)
                with torch.no_grad():
                    dummy = torch.randn(1, 1, 22050 * 5).to(self.device)
                    out = self.model(dummy)
                    self.embedding_dim = out.shape[-1]
                self.model_version = "custom_local_v1"
            else:
                logger.warning("Custom model path not provided")
                self.model = None
                self.model_version = "spectral_fallback_v1"
        except ImportError:
            logger.warning("PyTorch not available for custom embeddings")
            self.model = None
            self.model_version = "spectral_fallback_v1"
        except Exception as e:
            logger.error(f"Error loading custom model: {e}")
            self.model = None
            self.model_version = "spectral_fallback_v1"

    @staticmethod
    def _prepare_waveform(y: np.ndarray, orig_sr: int, target_sr: int, target_seconds: float = 5.0) -> np.ndarray:
        """
        Resample preserving speed/pitch and adapt length without drowning short sounds in silence.
        - Clips shorter than 1.5s are tiled with gentle fade edges so PANNs sees acoustic texture.
        - Clips between 1.5s and target_seconds are symmetrically padded with minimal zero edges.
        - Longer clips use the highest-energy target_seconds window.
        """
        from scipy.signal import resample_poly
        from math import gcd
        if y.ndim > 1:
            y = np.mean(y, axis=0)
        y = np.asarray(y, dtype=np.float32)
        if orig_sr != target_sr and len(y) > 0:
            g = gcd(int(orig_sr), int(target_sr))
            y = resample_poly(y, int(target_sr) // g, int(orig_sr) // g).astype(np.float32)

        min_texture_length = int(target_sr * 1.5)
        expected_length = int(target_sr * target_seconds)
        if len(y) == 0:
            return np.zeros(expected_length, dtype=np.float32)

        # Avoid zero-padding dominance for brief calls: tile short clip with soft fades up to ~1.5s
        if len(y) < min_texture_length:
            fade_len = min(len(y) // 4, int(target_sr * 0.02))
            piece = y.copy()
            if fade_len > 1:
                ramp = np.linspace(0.0, 1.0, fade_len, dtype=np.float32)
                piece[:fade_len] *= ramp
                piece[-fade_len:] *= ramp[::-1]
            repeats = int(np.ceil(min_texture_length / len(piece)))
            y = np.tile(piece, repeats)[:expected_length]

        if len(y) < expected_length:
            pad_total = expected_length - len(y)
            pad_left = pad_total // 2
            pad_right = pad_total - pad_left
            y = np.pad(y, (pad_left, pad_right), mode="constant")
        elif len(y) > expected_length:
            hop = max(1, (len(y) - expected_length) // 4)
            best_start = 0
            best_energy = -1.0
            for start in range(0, len(y) - expected_length + 1, hop):
                seg = y[start:start + expected_length]
                e = float(np.mean(seg * seg))
                if e > best_energy:
                    best_energy = e
                    best_start = start
            y = y[best_start:best_start + expected_length]
        return y.astype(np.float32)

    @staticmethod
    def _l2_normalize(vec: np.ndarray) -> np.ndarray:
        norm = float(np.linalg.norm(vec))
        if norm > 1e-12:
            return (vec / norm).astype(np.float32)
        return np.zeros_like(vec, dtype=np.float32)

    def _generate_panns_batch(self, arrays: List[np.ndarray], sr: int) -> List[np.ndarray]:
        """Run batched local PANNs Cnn14 inference on CPU or CUDA GPU."""
        import torch

        target_sr = 32000
        prepared = [self._prepare_waveform(a, sr, target_sr, target_seconds=5.0) for a in arrays]
        batch_np = np.stack(prepared, axis=0)
        tensor = torch.from_numpy(batch_np).to(self.device)

        with torch.no_grad():
            output_dict = self.model(tensor, None)
            embeddings = output_dict["embedding"].detach().cpu().numpy()

        return [self._l2_normalize(emb) for emb in embeddings]

    def _generate_feature_embedding(self, y: np.ndarray, sr: int = 22050) -> np.ndarray:
        """Deterministic spectral/MFCC fallback embedding (numba-free) when DL weights are unavailable."""
        try:
            from app.audio.features import FeatureExtractor
            y_arr = np.asarray(y, dtype=np.float32)
            if len(y_arr) < 2048:
                y_arr = np.pad(y_arr, (0, 2048 - len(y_arr)))
            fe = FeatureExtractor(sample_rate=sr, n_mels=64, n_mfcc=20)
            mag, _ = fe._stft_mag(y_arr)
            mel = fe._extract_mel_spectrogram_from_mag(mag)
            mfcc = fe._extract_mfcc_from_mel(mel)
            stats = np.concatenate([
                np.mean(mel, axis=1), np.std(mel, axis=1), np.max(mel, axis=1), np.min(mel, axis=1),
                mfcc.flatten(),
            ])
            embedding = np.pad(stats, (0, self.embedding_dim - len(stats)), mode="wrap").astype(np.float32)
            return self._l2_normalize(embedding)
        except Exception as e:
            logger.error(f"Error generating feature embedding: {e}")
            return np.zeros(self.embedding_dim, dtype=np.float32)

    async def generate_embedding(self, audio_path: str, sr: int = 22050) -> Optional[np.ndarray]:
        """Generate embedding for an audio file."""
        try:
            import soundfile as sf
            import librosa
            try:
                y, file_sr = sf.read(audio_path, dtype="float32")
                if y.ndim > 1:
                    y = np.mean(y, axis=1)
            except Exception:
                y, file_sr = librosa.load(audio_path, sr=sr, mono=True)
            return await self.generate_embedding_from_array(y, file_sr)
        except Exception as e:
            logger.error(f"Error generating embedding for {audio_path}: {e}")
            return None

    async def generate_embedding_from_array(
        self, y: np.ndarray, sr: int = 22050
    ) -> Optional[np.ndarray]:
        """Generate embedding from a numpy array."""
        results = await self.generate_embeddings_batch([y], sr=sr, batch_size=1)
        return results[0] if results else None

    async def generate_embeddings_batch(
        self,
        arrays: List[np.ndarray],
        sr: int = 22050,
        batch_size: int = 16,
    ) -> List[np.ndarray]:
        """Generate embeddings in batches for high throughput on CPU/GPU."""
        if not arrays:
            return []

        if self.model is None:
            return [self._generate_feature_embedding(a, sr) for a in arrays]

        if self.model_name == "panns":
            all_embs: List[np.ndarray] = []
            for i in range(0, len(arrays), batch_size):
                batch = arrays[i:i + batch_size]
                try:
                    all_embs.extend(self._generate_panns_batch(batch, sr))
                except Exception as e:
                    logger.error(f"PANNs batch inference error: {e}")
                    all_embs.extend([self._generate_feature_embedding(a, sr) for a in batch])
            return all_embs

        if self.model_name == "birdnet":
            out = []
            for a in arrays:
                prep = self._prepare_waveform(a, sr, 48000, target_seconds=3.0)
                emb = await self._generate_birdnet_embedding(prep)
                out.append(emb if emb is not None else self._generate_feature_embedding(a, sr))
            return out

        if self.model_name in ("perch", "custom"):
            out = []
            for a in arrays:
                prep = self._prepare_waveform(a, sr, 22050, target_seconds=5.0)
                emb = await (self._generate_perch_embedding(prep) if self.model_name == "perch" else self._generate_custom_embedding(prep))
                out.append(emb if emb is not None else self._generate_feature_embedding(a, sr))
            return out

        return [self._generate_feature_embedding(a, sr) for a in arrays]

    async def _generate_birdnet_embedding(self, y: np.ndarray) -> Optional[np.ndarray]:
        try:
            import tensorflow as tf
            mel_spec = tf.signal.stft(y, frame_length=1024, frame_step=320, fft_length=1024)
            mel_spec = tf.abs(mel_spec)[..., tf.newaxis]
            mel_spec = tf.expand_dims(mel_spec, 0)
            embedding = self.model.predict(mel_spec, verbose=0)
            return self._l2_normalize(embedding.flatten())
        except Exception as e:
            logger.error(f"BirdNET embedding error: {e}")
            return None

    async def _generate_perch_embedding(self, y: np.ndarray) -> Optional[np.ndarray]:
        try:
            import torch
            tensor = torch.from_numpy(y).float().unsqueeze(0).unsqueeze(0).to(self.device)
            with torch.no_grad():
                embedding = self.model(tensor)
            return self._l2_normalize(embedding.cpu().numpy().flatten())
        except Exception as e:
            logger.error(f"Perch embedding error: {e}")
            return None

    async def _generate_custom_embedding(self, y: np.ndarray) -> Optional[np.ndarray]:
        try:
            import torch
            tensor = torch.from_numpy(y).float().unsqueeze(0).unsqueeze(0).to(self.device)
            with torch.no_grad():
                embedding = self.model(tensor)
            return self._l2_normalize(embedding.cpu().numpy().flatten())
        except Exception as e:
            logger.error(f"Custom embedding error: {e}")
            return None

    def is_available(self) -> bool:
        """Check if neural embedding model weights are loaded locally."""
        return self.model is not None

    def get_info(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "model_version": self.model_version,
            "available": self.is_available(),
            "device": self.device,
            "embedding_dimension": self.embedding_dim,
            "offline_ready": True,
        }
