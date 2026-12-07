import logging
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score

try:
    import hdbscan
    HDBSCAN_AVAILABLE = True
except ImportError:
    HDBSCAN_AVAILABLE = False
    hdbscan = None

logger = logging.getLogger(__name__)


class PatternClusterer:
    """Cluster acoustic patterns using HDBSCAN or DBSCAN."""

    def __init__(
        self,
        min_cluster_size: int = 5,
        min_samples: int = 3,
        metric: str = "cosine",
        cluster_selection_method: str = "eom",
    ):
        self.min_cluster_size = min_cluster_size
        self.min_samples = min_samples
        self.metric = metric
        self.cluster_selection_method = cluster_selection_method
        self.clusterer = None

    def fit(
        self, embeddings: np.ndarray, metadata: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Cluster embeddings and return cluster assignments."""
        if len(embeddings) < self.min_cluster_size:
            logger.warning(f"Not enough samples for clustering: {len(embeddings)}")
            return {
                "labels": np.full(len(embeddings), -1),
                "probabilities": np.zeros(len(embeddings)),
                "n_clusters": 0,
                "clustered_indices": [],
                "noise_indices": list(range(len(embeddings))),
            }

        # Normalize embeddings for cosine metric
        if self.metric == "cosine":
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            norms[norms == 0] = 1
            embeddings = embeddings / norms

        try:
            if HDBSCAN_AVAILABLE:
                self.clusterer = hdbscan.HDBSCAN(
                    min_cluster_size=self.min_cluster_size,
                    min_samples=self.min_samples,
                    metric=self.metric,
                    cluster_selection_method=self.cluster_selection_method,
                    prediction_data=True,
                )
                labels = self.clusterer.fit_predict(embeddings)
                probabilities = self.clusterer.probabilities_
            else:
                # Fallback to DBSCAN
                self.clusterer = DBSCAN(
                    eps=0.3,
                    min_samples=self.min_samples,
                    metric=self.metric,
                )
                labels = self.clusterer.fit_predict(embeddings)
                probabilities = np.ones(len(embeddings))
                probabilities[labels == -1] = 0.0

        except Exception as e:
            logger.error(f"Clustering failed: {e}")
            return {
                "labels": np.full(len(embeddings), -1),
                "probabilities": np.zeros(len(embeddings)),
                "n_clusters": 0,
                "clustered_indices": [],
                "noise_indices": list(range(len(embeddings))),
            }

        # Compute cluster statistics
        unique_labels = set(labels)
        n_clusters = len([l for l in unique_labels if l != -1])

        clustered_indices = np.where(labels != -1)[0].tolist()
        noise_indices = np.where(labels == -1)[0].tolist()

        # Compute cluster centroids
        centroids = {}
        for label in unique_labels:
            if label == -1:
                continue
            cluster_embeddings = embeddings[labels == label]
            centroid = np.mean(cluster_embeddings, axis=0)
            # Renormalize for cosine
            norm = np.linalg.norm(centroid)
            if norm > 0:
                centroid = centroid / norm
            centroids[int(label)] = centroid.tolist()

        # Compute silhouette score if possible
        silhouette = None
        if n_clusters > 1 and len(clustered_indices) > 1:
            try:
                silhouette = silhouette_score(embeddings, labels, metric=self.metric)
            except:
                pass

        return {
            "labels": labels,
            "probabilities": probabilities,
            "n_clusters": n_clusters,
            "clustered_indices": clustered_indices,
            "noise_indices": noise_indices,
            "centroids": centroids,
            "silhouette_score": silhouette,
            "cluster_sizes": {
                int(label): int(np.sum(labels == label))
                for label in unique_labels if label != -1
            },
        }

    def predict(self, embeddings: np.ndarray) -> np.ndarray:
        """Predict cluster for new embeddings (HDBSCAN only)."""
        if self.clusterer is None:
            return np.full(len(embeddings), -1)

        if HDBSCAN_AVAILABLE and hasattr(self.clusterer, "approximate_predict"):
            labels, _ = hdbscan.approximate_predict(self.clusterer, embeddings)
            return labels
        else:
            # For DBSCAN, assign to nearest cluster
            return self._assign_to_nearest(embeddings)

    def _assign_to_nearest(self, embeddings: np.ndarray) -> np.ndarray:
        """Assign embeddings to nearest cluster centroid (fallback)."""
        if not hasattr(self, "centroids") or not self.centroids:
            return np.full(len(embeddings), -1)

        labels = []
        for emb in embeddings:
            best_label = -1
            best_dist = float("inf")
            for label, centroid in self.centroids.items():
                centroid = np.array(centroid)
                dist = 1 - np.dot(emb, centroid) / (np.linalg.norm(emb) * np.linalg.norm(centroid) + 1e-10)
                if dist < best_dist:
                    best_dist = dist
                    best_label = label
            labels.append(best_label if best_dist < 0.5 else -1)

        return np.array(labels)

    def get_cluster_representatives(
        self,
        embeddings: np.ndarray,
        labels: np.ndarray,
        probabilities: np.ndarray,
        n_per_cluster: int = 3,
    ) -> Dict[int, List[int]]:
        """Get representative indices for each cluster."""
        representatives = {}
        unique_labels = set(labels)

        for label in unique_labels:
            if label == -1:
                continue

            cluster_indices = np.where(labels == label)[0]
            cluster_probs = probabilities[cluster_indices]

            # Sort by probability (highest first)
            sorted_idx = np.argsort(cluster_probs)[::-1]
            top_indices = cluster_indices[sorted_idx[:n_per_cluster]]
            representatives[int(label)] = top_indices.tolist()

        return representatives

    def merge_similar_clusters(
        self,
        centroids: Dict[int, np.ndarray],
        similarity_threshold: float = 0.9,
    ) -> Dict[int, int]:
        """Merge clusters with very similar centroids."""
        if len(centroids) <= 1:
            return {k: k for k in centroids.keys()}

        labels = list(centroids.keys())
        vectors = np.array([centroids[l] for l in labels])

        # Compute pairwise similarities
        from sklearn.metrics.pairwise import cosine_similarity
        sim_matrix = cosine_similarity(vectors)

        # Find clusters to merge
        merge_map = {l: l for l in labels}
        for i in range(len(labels)):
            for j in range(i + 1, len(labels)):
                if sim_matrix[i, j] >= similarity_threshold:
                    # Merge j into i (keep smaller label)
                    merge_map[labels[j]] = labels[i]

        # Resolve transitive merges
        for label in labels:
            while merge_map[label] != merge_map[merge_map[label]]:
                merge_map[label] = merge_map[merge_map[label]]

        return merge_map