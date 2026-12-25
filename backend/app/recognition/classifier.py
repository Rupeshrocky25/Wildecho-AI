import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)


class SpeciesClassifier:
    """Local species classifier with multi-label support."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        labels_path: Optional[str] = None,
        device: str = "cpu",
        confidence_threshold: float = 0.5,
    ):
        self.model_path = Path(model_path) if model_path else None
        self.labels_path = Path(labels_path) if labels_path else None
        self.device = device
        self.confidence_threshold = confidence_threshold
        self.model = None
        self.labels = []
        self.label_to_idx = {}
        self.idx_to_label = {}
        self.input_sample_rate = 22050
        self.input_duration = 5.0
        self._load_model()

    def _load_model(self):
        """Load classification model."""
        try:
            if self.model_path and self.model_path.exists():
                self._load_torch_model()
            elif self.model_path and self.model_path.suffix == ".tflite":
                self._load_tflite_model()
            else:
                logger.warning("No classification model loaded")
        except Exception as e:
            logger.error(f"Failed to load classifier: {e}")
            self.model = None

    def _load_torch_model(self):
        """Load PyTorch model."""
        try:
            import torch
            self.model = torch.jit.load(self.model_path, map_location=self.device)
            self.model.eval()
            logger.info(f"Loaded PyTorch classifier from {self.model_path}")
        except Exception as e:
            logger.error(f"Failed to load PyTorch model: {e}")
            self.model = None

    def _load_tflite_model(self):
        """Load TensorFlow Lite model."""
        try:
            import tflite_runtime.interpreter as tflite
            self.model = tflite.Interpreter(model_path=str(self.model_path))
            self.model.allocate_tensors()
            self.input_details = self.model.get_input_details()
            self.output_details = self.model.get_output_details()
            logger.info(f"Loaded TFLite classifier from {self.model_path}")
        except ImportError:
            try:
                import tensorflow as tf
                self.model = tf.lite.Interpreter(model_path=str(self.model_path))
                self.model.allocate_tensors()
                self.input_details = self.model.get_input_details()
                self.output_details = self.model.get_output_details()
                logger.info(f"Loaded TFLite classifier from {self.model_path}")
            except Exception as e:
                logger.error(f"Failed to load TFLite model: {e}")
                self.model = None
        except Exception as e:
            logger.error(f"Failed to load TFLite model: {e}")
            self.model = None

    def load_labels(self, labels_path: Optional[str] = None) -> bool:
        """Load class labels."""
        path = Path(labels_path) if labels_path else self.labels_path
        if path and path.exists():
            try:
                with open(path, "r") as f:
                    self.labels = [line.strip() for line in f if line.strip()]
                self.label_to_idx = {label: i for i, label in enumerate(self.labels)}
                self.idx_to_label = {i: label for i, label in enumerate(self.labels)}
                logger.info(f"Loaded {len(self.labels)} labels")
                return True
            except Exception as e:
                logger.error(f"Failed to load labels: {e}")
        return False

    def predict(
        self, audio: np.ndarray, sr: int = 22050, top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """Predict species for audio segment."""
        if self.model is None or len(self.labels) == 0:
            return []

        # Preprocess audio
        processed = self._preprocess_audio(audio, sr)
        if processed is None:
            return []

        try:
            if hasattr(self.model, "predict"):  # Keras/TF model
                probs = self.model.predict(processed[np.newaxis, ...], verbose=0)[0]
            elif hasattr(self.model, "forward"):  # PyTorch model
                import torch
                with torch.no_grad():
                    tensor = torch.from_numpy(processed).float().unsqueeze(0).to(self.device)
                    output = self.model(tensor)
                    probs = torch.softmax(output, dim=1).cpu().numpy()[0]
            elif hasattr(self.model, "get_input_details"):  # TFLite
                self.model.set_tensor(self.input_details[0]["index"], processed.astype(np.float32))
                self.model.invoke()
                probs = self.model.get_tensor(self.output_details[0]["index"])[0]
            else:
                return []

            # Get top-k predictions
            top_indices = np.argsort(probs)[::-1][:top_k]
            results = []
            for idx in top_indices:
                if probs[idx] >= self.confidence_threshold:
                    results.append({
                        "label": self.idx_to_label.get(idx, f"class_{idx}"),
                        "confidence": float(probs[idx]),
                        "class_index": int(idx),
                    })

            return results

        except Exception as e:
            logger.error(f"Classification error: {e}")
            return []

    def predict_multilabel(
        self, audio: np.ndarray, sr: int = 22050, threshold: float = 0.3
    ) -> List[Dict[str, Any]]:
        """Multi-label prediction (sigmoid output)."""
        if self.model is None or len(self.labels) == 0:
            return []

        processed = self._preprocess_audio(audio, sr)
        if processed is None:
            return []

        try:
            if hasattr(self.model, "predict"):  # Keras/TF model
                probs = self.model.predict(processed[np.newaxis, ...], verbose=0)[0]
            elif hasattr(self.model, "forward"):  # PyTorch model
                import torch
                with torch.no_grad():
                    tensor = torch.from_numpy(processed).float().unsqueeze(0).to(self.device)
                    output = self.model(tensor)
                    probs = torch.sigmoid(output).cpu().numpy()[0]
            elif hasattr(self.model, "get_input_details"):  # TFLite
                self.model.set_tensor(self.input_details[0]["index"], processed.astype(np.float32))
                self.model.invoke()
                probs = self.model.get_tensor(self.output_details[0]["index"])[0]
            else:
                return []

            # Get all predictions above threshold
            results = []
            for idx, prob in enumerate(probs):
                if prob >= threshold:
                    results.append({
                        "label": self.idx_to_label.get(idx, f"class_{idx}"),
                        "confidence": float(prob),
                        "class_index": int(idx),
                    })

            # Sort by confidence
            results.sort(key=lambda x: x["confidence"], reverse=True)
            return results

        except Exception as e:
            logger.error(f"Multi-label classification error: {e}")
            return []

    def _preprocess_audio(
        self, audio: np.ndarray, sr: int
    ) -> Optional[np.ndarray]:
        """Preprocess audio for model input."""
        try:
            import librosa

            # Resample if needed
            if sr != self.input_sample_rate:
                audio = librosa.resample(audio, orig_sr=sr, target_sr=self.input_sample_rate)

            # Fix length
            target_length = int(self.input_sample_rate * self.input_duration)
            if len(audio) < target_length:
                audio = np.pad(audio, (0, target_length - len(audio)))
            else:
                audio = audio[:target_length]

            # Convert to mel spectrogram (common input format)
            mel_spec = librosa.feature.melspectrogram(
                y=audio,
                sr=self.input_sample_rate,
                n_fft=1024,
                hop_length=320,
                n_mels=128,
                fmin=20,
                fmax=self.input_sample_rate // 2,
            )
            mel_db = librosa.power_to_db(mel_spec, ref=np.max)

            # Normalize
            mel_db = (mel_db - mel_db.mean()) / (mel_db.std() + 1e-8)

            # Add channel dimension: (1, n_mels, time)
            return mel_db[np.newaxis, ...]

        except Exception as e:
            logger.error(f"Audio preprocessing error: {e}")
            return None

    def is_available(self) -> bool:
        """Check if classifier is loaded and ready."""
        return self.model is not None and len(self.labels) > 0

    def get_supported_classes(self) -> List[str]:
        """Get list of supported species classes."""
        return self.labels.copy()