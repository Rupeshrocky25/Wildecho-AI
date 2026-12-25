import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from datetime import datetime

from app.recognition.similarity import SimilaritySearch
from app.recognition.clustering import PatternClusterer
from app.recognition.classifier import SpeciesClassifier
from app.audio.features import FeatureExtractor
from app.audio.embeddings import EmbeddingGenerator
from app.core.config import settings

logger = logging.getLogger(__name__)


class RecognitionEngine:
    """Main recognition engine coordinating all recognition methods."""

    def __init__(self):
        self.feature_extractor = FeatureExtractor(
            sample_rate=settings.TARGET_SAMPLE_RATE,
            fmin=settings.MIN_FREQUENCY,
            fmax=settings.MAX_FREQUENCY,
        )
        self.embedding_generator = EmbeddingGenerator(
            model_name=settings.EMBEDDING_MODEL_NAME,
        )
        index_dir = Path(settings.STORAGE_ROOT) / settings.INDEXES_PATH
        self.similarity_search = SimilaritySearch(
            dimension=self.embedding_generator.embedding_dim,
            index_path=str(index_dir / "sound_library.faiss"),
            metadata_path=str(index_dir / "sound_library_meta.json"),
        )
        self.clusterer = PatternClusterer(
            min_cluster_size=settings.CLUSTERING_MIN_CLUSTER_SIZE,
            min_samples=settings.CLUSTERING_MIN_SAMPLES,
        )
        self.classifier = SpeciesClassifier(
            confidence_threshold=0.5,
        )

        self.similarity_threshold = settings.SIMILARITY_THRESHOLD

    async def analyze_audio_segment(
        self,
        audio: np.ndarray,
        sr: int,
        segment_metadata: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Analyze an audio segment with all available methods."""
        results = {
            "features": {},
            "embedding": None,
            "similarity_matches": [],
            "classifier_predictions": [],
            "multilabel_predictions": [],
            "analysis_timestamp": datetime.utcnow().isoformat(),
        }

        # Extract features
        try:
            results["features"] = self.feature_extractor.extract_all_features(audio)
        except Exception as e:
            logger.error(f"Feature extraction failed: {e}")

        # Generate embedding
        try:
            embedding = await self.embedding_generator.generate_embedding_from_array(audio, sr)
            if embedding is not None:
                results["embedding"] = embedding.tolist()
        except Exception as e:
            logger.error(f"Embedding generation failed: {e}")

        # Similarity search
        if results["embedding"] is not None:
            try:
                matches = self.similarity_search.search(
                    np.array(results["embedding"]),
                    k=10,
                    threshold=self.similarity_threshold,
                )
                results["similarity_matches"] = matches
            except Exception as e:
                logger.error(f"Similarity search failed: {e}")

        # Classification
        if self.classifier.is_available():
            try:
                results["classifier_predictions"] = self.classifier.predict(audio, sr)
                results["multilabel_predictions"] = self.classifier.predict_multilabel(
                    audio, sr, threshold=0.3
                )
            except Exception as e:
                logger.error(f"Classification failed: {e}")

        return results

    def find_similar_patterns(
        self, embedding: List[float], k: int = 10
    ) -> List[Dict[str, Any]]:
        """Find similar patterns in the reference library."""
        return self.similarity_search.search(
            np.array(embedding), k=k, threshold=self.similarity_threshold
        )

    def cluster_patterns(
        self, embeddings: List[List[float]], metadata: List[Dict[str, Any]], method: str = "hdbscan"
    ) -> Dict[str, Any]:
        """Cluster a set of pattern embeddings."""
        if not embeddings:
            return {"labels": [], "n_clusters": 0, "clustered_indices": [], "noise_indices": []}

        embeddings_array = np.array(embeddings)
        return self.clusterer.fit(embeddings_array, metadata, method=method)

    def get_cluster_representatives(
        self,
        embeddings: List[List[float]],
        labels: np.ndarray,
        probabilities: np.ndarray,
        n_per_cluster: int = 3,
    ) -> Dict[int, List[int]]:
        """Get representative indices for each cluster."""
        return self.clusterer.get_cluster_representatives(
            np.array(embeddings), labels, probabilities, n_per_cluster
        )

    def add_reference_embedding(
        self, embedding: List[float], metadata: Dict[str, Any]
    ) -> int:
        """Add a reference embedding to the similarity index."""
        indices = self.similarity_search.add_embeddings(
            np.array([embedding]), [metadata]
        )
        self.similarity_search.save()
        return indices[0] if indices else -1

    def update_reference_embedding(
        self, entity_type: str, entity_id: int, embedding: List[float], metadata: Dict[str, Any]
    ) -> bool:
        """Update a reference embedding (remove old, add new)."""
        removed = self.similarity_search.remove_by_entity(entity_type, entity_id)
        if removed >= 0:
            self.add_reference_embedding(embedding, metadata)
            return True
        return False

    def remove_reference(self, entity_type: str, entity_id: int) -> int:
        """Remove a reference from the similarity index."""
        removed = self.similarity_search.remove_by_entity(entity_type, entity_id)
        if removed > 0:
            self.similarity_search.save()
        return removed

    def get_engine_status(self) -> Dict[str, Any]:
        """Get status of all recognition components."""
        return {
            "embedding_model": {
                "name": settings.EMBEDDING_MODEL_NAME,
                "available": self.embedding_generator.is_available(),
                "dimension": settings.EMBEDDING_DIMENSION,
            },
            "classifier": {
                "available": self.classifier.is_available(),
                "supported_classes": self.classifier.get_supported_classes()
                if self.classifier.is_available() else [],
            },
            "similarity_index": self.similarity_search.get_stats(),
            "similarity_threshold": self.similarity_threshold,
            "clustering": {
                "min_cluster_size": settings.CLUSTERING_MIN_CLUSTER_SIZE,
                "min_samples": settings.CLUSTERING_MIN_SAMPLES,
            },
        }