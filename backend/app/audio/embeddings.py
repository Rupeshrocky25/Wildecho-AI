import os
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
import numpy as np

logger = logging.getLogger(__name__)


class EmbeddingGenerator:
    """Generate audio embeddings using local models."""

    def __init__(
        self,
        model_name: str = "birdnet",
        model_path: Optional[str] = None,
        device: str = "cpu",
    ):
        self.model_name = model_name
        self.model_path = model_path
        self.device = device
        self.model = None
        self.embedding_dim = 1024
        self._load_model()

    def _load_model(self):
        """Load the embedding model."""
        try:
            if self.model_name == "birdnet":
                self._load_birdnet()
            elif self.model_name == "perch":
                self._load_perch()
            elif self.model_name == "custom":
                self._load_custom()
            else:
                logger.warning(f"Unknown embedding model: {self.model_name}")
        except Exception as e:
            logger.error(f"Failed to load embedding model {self.model_name}: {e}")
            self.model = None

    def _load_birdnet(self):
        """Load BirdNET model for embeddings."""
        try:
            import tensorflow as tf
            from tensorflow.keras.models import load_model

            if self.model_path and Path(self.model_path).exists():
                self.model = load_model(self.model_path)
                # Extract embedding layer (typically before classification)
                self.model = tf.keras.Model(
                    inputs=self.model.input,
                    outputs=self.model.get_layer("global_average_pooling2d").output
                )
            else:
                # Try to load from TF Hub or default location
                logger.warning("BirdNET model path not provided, using placeholder")
                self.model = None
            self.embedding_dim = 1024
        except ImportError:
            logger.warning("TensorFlow not available for BirdNET embeddings")
            self.model = None
        except Exception as e:
            logger.error(f"Error loading BirdNET: {e}")
            self.model = None

    def _load_perch(self):
        """Load Perch model for embeddings."""
        try:
            import torch

            if self.model_path and Path(self.model_path).exists():
                self.model = torch.jit.load(self.model_path, map_location=self.device)
            else:
                logger.warning("Perch model path not provided")
                self.model = None
            self.embedding_dim = 1280
        except ImportError:
            logger.warning("PyTorch not available for Perch embeddings")
            self.model = None
        except Exception as e:
            logger.error(f"Error loading Perch: {e}")
            self.model = None

    def _load_custom(self):
        """Load custom embedding model."""
        try:
            import torch

            if self.model_path and Path(self.model_path).exists():
                self.model = torch.jit.load(self.model_path, map_location=self.device)
                # Determine embedding dim from model
                with torch.no_grad():
                    dummy = torch.randn(1, 1, 22050 * 5)  # 5 seconds
                    out = self.model(dummy)
                    self.embedding_dim = out.shape[-1]
            else:
                logger.warning("Custom model path not provided")
                self.model = None
        except ImportError:
            logger.warning("PyTorch not available for custom embeddings")
            self.model = None
        except Exception as e:
            logger.error(f"Error loading custom model: {e}")
            self.model = None

    async def generate_embedding(
        self, audio_path: str, sr: int = 22050
    ) -> Optional[np.ndarray]:
        """Generate embedding for audio file."""
        if self.model is None:
            return None

        try:
            import librosa
            y, _ = librosa.load(audio_path, sr=sr, mono=True)

            # Pad or truncate to expected length (5 seconds for BirdNET)
            expected_length = sr * 5
            if len(y) < expected_length:
                y = np.pad(y, (0, expected_length - len(y)))
            else:
                y = y[:expected_length]

            if self.model_name == "birdnet":
                return await self._generate_birdnet_embedding(y)
            elif self.model_name == "perch":
                return await self._generate_perch_embedding(y)
            elif self.model_name == "custom":
                return await self._generate_custom_embedding(y)

        except Exception as e:
            logger.error(f"Error generating embedding: {e}")

        return None

    async def _generate_birdnet_embedding(self, y: np.ndarray) -> Optional[np.ndarray]:
        """Generate BirdNET embedding."""
        try:
            import tensorflow as tf

            # Convert to mel spectrogram as BirdNET expects
            mel_spec = tf.signal.stft(
                y, frame_length=1024, frame_step=320, fft_length=1024
            )
            mel_spec = tf.abs(mel_spec)
            mel_spec = mel_spec[..., tf.newaxis]
            mel_spec = tf.expand_dims(mel_spec, 0)

            embedding = self.model.predict(mel_spec, verbose=0)
            return embedding.flatten()
        except Exception as e:
            logger.error(f"BirdNET embedding error: {e}")
            return None

    async def _generate_perch_embedding(self, y: np.ndarray) -> Optional[np.ndarray]:
        """Generate Perch embedding."""
        try:
            import torch

            tensor = torch.from_numpy(y).float().unsqueeze(0).unsqueeze(0).to(self.device)
            with torch.no_grad():
                embedding = self.model(tensor)
            return embedding.cpu().numpy().flatten()
        except Exception as e:
            logger.error(f"Perch embedding error: {e}")
            return None

    async def _generate_custom_embedding(self, y: np.ndarray) -> Optional[np.ndarray]:
        """Generate custom model embedding."""
        try:
            import torch

            tensor = torch.from_numpy(y).float().unsqueeze(0).unsqueeze(0).to(self.device)
            with torch.no_grad():
                embedding = self.model(tensor)
            return embedding.cpu().numpy().flatten()
        except Exception as e:
            logger.error(f"Custom embedding error: {e}")
            return None

    def _generate_feature_embedding(self, y: np.ndarray, sr: int = 22050) -> np.ndarray:
        """Fallback feature-based acoustic embedding (1024-dim) when DL weights are not loaded."""
        try:
            import librosa
            mel = librosa.feature.melspectrogram(y=y, sr=sr, n_mels=64, fmax=sr // 2)
            mfcc = librosa.feature.mfcc(S=librosa.power_to_db(mel), n_mfcc=20)
            stats = np.concatenate([
                np.mean(mel, axis=1), np.std(mel, axis=1), np.max(mel, axis=1), np.min(mel, axis=1),
                np.mean(mfcc, axis=1), np.std(mfcc, axis=1), np.max(mfcc, axis=1), np.min(mfcc, axis=1)
            ])
            embedding = np.pad(stats, (0, 1024 - len(stats)), mode="wrap").astype(np.float32)
            norm = np.linalg.norm(embedding)
            if norm > 0:
                embedding = embedding / norm
            return embedding
        except Exception as e:
            logger.error(f"Error generating feature embedding: {e}")
            return np.zeros(1024, dtype=np.float32)

    async def generate_embedding_from_array(
        self, y: np.ndarray, sr: int = 22050
    ) -> Optional[np.ndarray]:
        """Generate embedding from numpy array."""
        try:
            expected_length = sr * 5
            if len(y) < expected_length:
                y = np.pad(y, (0, expected_length - len(y)))
            else:
                y = y[:expected_length]

            if self.model is None:
                return self._generate_feature_embedding(y, sr)

            if self.model_name == "birdnet":
                return await self._generate_birdnet_embedding(y)
            elif self.model_name == "perch":
                return await self._generate_perch_embedding(y)
            elif self.model_name == "custom":
                return await self._generate_custom_embedding(y)
            else:
                return self._generate_feature_embedding(y, sr)

        except Exception as e:
            logger.error(f"Error generating embedding from array: {e}")
            return self._generate_feature_embedding(y, sr)

    def is_available(self) -> bool:
        """Check if embedding model is loaded and available."""
        return self.model is not None