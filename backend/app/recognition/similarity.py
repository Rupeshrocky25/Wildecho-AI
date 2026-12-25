import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import numpy as np

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    faiss = None

from app.core.config import settings

logger = logging.getLogger(__name__)


class SimilaritySearch:
    """Local similarity search using FAISS for acoustic embeddings."""

    def __init__(
        self,
        dimension: int = 1024,
        index_path: Optional[str] = None,
        metadata_path: Optional[str] = None,
    ):
        self.dimension = dimension
        self.index_path = Path(index_path) if index_path else None
        self.metadata_path = Path(metadata_path) if metadata_path else None
        self.index = None
        self.metadata = []  # List of dicts with entity info
        self._initialize_index()

    def _initialize_index(self):
        """Initialize or load FAISS index and metadata."""
        # Always load persisted metadata first (works with or without FAISS)
        if self.metadata_path and self.metadata_path.exists():
            try:
                import json
                with open(self.metadata_path, "r") as f:
                    self.metadata = json.load(f)
                logger.info(f"Loaded {len(self.metadata)} metadata entries")
            except Exception as e:
                logger.error(f"Failed to load metadata: {e}")
                self.metadata = []

        if not FAISS_AVAILABLE:
            logger.warning("FAISS not available, using numpy cosine similarity search")
            self.index = None
            return

        if self.index_path and self.index_path.exists():
            try:
                loaded = faiss.read_index(str(self.index_path))
                if loaded.d == self.dimension:
                    self.index = loaded
                    logger.info(f"Loaded FAISS index from {self.index_path} (dim={self.dimension})")
                else:
                    logger.warning(f"FAISS index dim mismatch ({loaded.d} != {self.dimension}), reinitializing")
                    self.index = faiss.IndexFlatIP(self.dimension)
            except Exception as e:
                logger.error(f"Failed to load FAISS index: {e}")
                self.index = faiss.IndexFlatIP(self.dimension)
        else:
            self.index = faiss.IndexFlatIP(self.dimension)

    def save(self):
        """Save index and metadata to disk."""
        if self.metadata_path:
            self.metadata_path.parent.mkdir(parents=True, exist_ok=True)
            import json
            with open(self.metadata_path, "w") as f:
                json.dump(self.metadata, f)

        if not FAISS_AVAILABLE or self.index is None:
            return

        if self.index_path:
            self.index_path.parent.mkdir(parents=True, exist_ok=True)
            faiss.write_index(self.index, str(self.index_path))

    def add_embeddings(
        self,
        embeddings: np.ndarray,
        metadata: List[Dict[str, Any]],
    ) -> List[int]:
        """Add embeddings to the index."""
        if not FAISS_AVAILABLE or self.index is None:
            # Fallback: store metadata with embedding for cosine search
            start_idx = len(self.metadata)
            for i, meta in enumerate(metadata):
                m = meta.copy()
                if "embedding" not in m and i < len(embeddings):
                    m["embedding"] = embeddings[i].tolist() if hasattr(embeddings[i], "tolist") else list(embeddings[i])
                self.metadata.append(m)
            return list(range(start_idx, start_idx + len(embeddings)))

        # Normalize embeddings for cosine similarity
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms[norms == 0] = 1
        normalized = embeddings / norms

        start_idx = self.index.ntotal
        self.index.add(normalized.astype(np.float32))
        self.metadata.extend(metadata)

        return list(range(start_idx, start_idx + len(embeddings)))

    def search(
        self,
        query_embedding: np.ndarray,
        k: int = 10,
        threshold: float = 0.0,
    ) -> List[Dict[str, Any]]:
        """Search for similar embeddings."""
        if not FAISS_AVAILABLE or self.index is None or self.index.ntotal == 0:
            return self._fallback_search(query_embedding, k, threshold)

        # Normalize query
        norm = np.linalg.norm(query_embedding)
        if norm == 0:
            return []
        query_normalized = (query_embedding / norm).astype(np.float32).reshape(1, -1)

        # Search
        k = min(k, self.index.ntotal)
        scores, indices = self.index.search(query_normalized, k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx >= 0 and idx < len(self.metadata) and score >= threshold:
                result = self.metadata[idx].copy()
                result["similarity_score"] = float(score)
                results.append(result)

        return results

    def _fallback_search(
        self,
        query_embedding: np.ndarray,
        k: int,
        threshold: float,
    ) -> List[Dict[str, Any]]:
        """Fallback similarity search without FAISS."""
        if len(self.metadata) == 0:
            return []

        # Compute cosine similarity with all stored embeddings
        results = []
        for i, meta in enumerate(self.metadata):
            stored_embedding = meta.get("embedding")
            if stored_embedding is None:
                continue

            stored = np.array(stored_embedding)
            query_norm = np.linalg.norm(query_embedding)
            stored_norm = np.linalg.norm(stored)

            if query_norm == 0 or stored_norm == 0:
                continue

            similarity = float(
                np.dot(query_embedding, stored) / (query_norm * stored_norm)
            )

            if similarity >= threshold:
                result = meta.copy()
                result["similarity_score"] = similarity
                # Remove embedding from result to save space
                result.pop("embedding", None)
                results.append(result)

        # Sort by similarity and return top k
        results.sort(key=lambda x: x["similarity_score"], reverse=True)
        return results[:k]

    def remove_by_entity(self, entity_type: str, entity_id: int) -> int:
        """Remove embeddings for a specific entity (requires rebuild)."""
        # FAISS doesn't support efficient removal, so we mark for rebuild
        # For now, filter metadata
        original_len = len(self.metadata)
        self.metadata = [
            m for m in self.metadata
            if not (m.get("entity_type") == entity_type and m.get("entity_id") == entity_id)
        ]
        removed = original_len - len(self.metadata)

        if removed > 0 and FAISS_AVAILABLE and self.index is not None:
            # Rebuild index
            self._rebuild_index()

        return removed

    def _rebuild_index(self):
        """Rebuild FAISS index from metadata embeddings."""
        if not FAISS_AVAILABLE:
            return

        embeddings = []
        new_metadata = []

        for meta in self.metadata:
            emb = meta.get("embedding")
            if emb is not None:
                embeddings.append(emb)
                # Store metadata without embedding to save memory
                new_meta = meta.copy()
                new_meta.pop("embedding", None)
                new_metadata.append(new_meta)

        if embeddings:
            embeddings = np.array(embeddings).astype(np.float32)
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            norms[norms == 0] = 1
            embeddings = embeddings / norms

            self.index = faiss.IndexFlatIP(self.dimension)
            self.index.add(embeddings)
            self.metadata = new_metadata
        else:
            self.index = faiss.IndexFlatIP(self.dimension)
            self.metadata = []

    def get_stats(self) -> Dict[str, Any]:
        """Get index statistics."""
        return {
            "total_vectors": self.index.ntotal if FAISS_AVAILABLE and self.index else len(self.metadata),
            "dimension": self.dimension,
            "faiss_available": FAISS_AVAILABLE,
            "index_type": type(self.index).__name__ if self.index else "none",
        }