import pytest
import numpy as np
import tempfile
import os

from app.recognition.similarity import SimilaritySearch
from app.recognition.clustering import PatternClusterer
from app.recognition.engine import RecognitionEngine


class TestSimilaritySearch:
    @pytest.fixture
    def search(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            index_path = os.path.join(tmpdir, "test.index")
            metadata_path = os.path.join(tmpdir, "test_metadata.json")
            search = SimilaritySearch(
                dimension=128,
                index_path=index_path,
                metadata_path=metadata_path,
            )
            yield search

    def test_add_and_search(self, search):
        # Add some embeddings
        embeddings = np.random.randn(10, 128).astype(np.float32)
        # Normalize
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        
        metadata = [
            {"entity_type": "reference", "entity_id": i, "species_id": i % 3, "name": f"Species {i % 3}"}
            for i in range(10)
        ]
        
        indices = search.add_embeddings(embeddings, metadata)
        assert len(indices) == 10
        
        # Search with a query similar to first embedding
        query = embeddings[0] + np.random.randn(128) * 0.01
        query = query / np.linalg.norm(query)
        
        results = search.search(query, k=5, threshold=0.5)
        assert len(results) > 0
        assert results[0]['similarity_score'] > 0.9
        assert results[0]['entity_id'] == 0

    def test_search_empty_index(self, search):
        results = search.search(np.random.randn(128).astype(np.float32), k=5)
        assert results == []

    def test_remove_by_entity(self, search):
        embeddings = np.random.randn(5, 128).astype(np.float32)
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        
        metadata = [
            {"entity_type": "reference", "entity_id": i, "species_id": i}
            for i in range(5)
        ]
        
        search.add_embeddings(embeddings, metadata)
        
        # Remove entity_id=2
        removed = search.remove_by_entity("reference", 2)
        assert removed == 1
        
        # Search should not return removed entity
        results = search.search(embeddings[0], k=10)
        entity_ids = [r['entity_id'] for r in results]
        assert 2 not in entity_ids


class TestPatternClusterer:
    @pytest.fixture
    def clusterer(self):
        return PatternClusterer(
            min_cluster_size=3,
            min_samples=2,
            metric="cosine",
        )

    def test_fit_sufficient_samples(self, clusterer):
        # Create 3 clear clusters
        np.random.seed(42)
        cluster1 = np.random.randn(10, 64) + np.array([5, 0] + [0]*62)
        cluster2 = np.random.randn(10, 64) + np.array([0, 5] + [0]*62)
        cluster3 = np.random.randn(10, 64) + np.array([0, 0, 5] + [0]*61)
        
        embeddings = np.vstack([cluster1, cluster2, cluster3]).astype(np.float32)
        # Normalize for cosine
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        
        metadata = [{"idx": i} for i in range(30)]
        
        result = clusterer.fit(embeddings, metadata)
        
        assert result['n_clusters'] == 3
        assert len(result['clustered_indices']) > 0
        assert len(result['centroids']) == 3
        assert result['silhouette_score'] is not None

    def test_fit_insufficient_samples(self, clusterer):
        embeddings = np.random.randn(5, 64).astype(np.float32)
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        metadata = [{"idx": i} for i in range(5)]
        
        result = clusterer.fit(embeddings, metadata)
        
        assert result['n_clusters'] == 0
        assert all(l == -1 for l in result['labels'])

    def test_get_cluster_representatives(self, clusterer):
        np.random.seed(42)
        embeddings = np.random.randn(20, 32).astype(np.float32)
        embeddings = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        metadata = [{"idx": i} for i in range(20)]
        
        result = clusterer.fit(embeddings, metadata)
        
        if result['n_clusters'] > 0:
            reps = clusterer.get_cluster_representatives(
                embeddings, result['labels'], result['probabilities'], n_per_cluster=2
            )
            assert len(reps) == result['n_clusters']
            for cluster_id, indices in reps.items():
                assert len(indices) <= 2
                # Check they belong to the cluster
                for idx in indices:
                    assert result['labels'][idx] == cluster_id


class TestRecognitionEngine:
    @pytest.fixture
    def engine(self):
        return RecognitionEngine()

    def test_engine_status(self, engine):
        status = engine.get_engine_status()
        
        assert 'embedding_model' in status
        assert 'classifier' in status
        assert 'similarity_index' in status
        assert 'clustering' in status
        
        # Embedding model should be available (or not, depending on setup)
        assert 'name' in status['embedding_model']
        assert 'available' in status['embedding_model']
        assert 'dimension' in status['embedding_model']

    def test_find_similar_patterns(self, engine):
        # Test with empty index
        embedding = np.random.randn(1024).astype(np.float32)
        embedding = embedding / np.linalg.norm(embedding)
        
        matches = engine.find_similar_patterns(embedding.tolist(), k=5)
        assert matches == []

    def test_cluster_patterns(self, engine):
        embeddings = [
            np.random.randn(1024).astype(np.float32).tolist()
            for _ in range(10)
        ]
        # Normalize
        for i, emb in enumerate(embeddings):
            arr = np.array(emb)
            arr = arr / np.linalg.norm(arr)
            embeddings[i] = arr.tolist()
        
        metadata = [{"segment_id": f"seg_{i}", "id": i} for i in range(10)]
        
        result = engine.cluster_patterns(embeddings, metadata)
        
        assert 'labels' in result
        assert 'n_clusters' in result
        assert 'probabilities' in result
        assert len(result['labels']) == 10

    def test_get_cluster_representatives(self, engine):
        embeddings = [
            np.random.randn(1024).astype(np.float32).tolist()
            for _ in range(10)
        ]
        for i, emb in enumerate(embeddings):
            arr = np.array(emb)
            arr = arr / np.linalg.norm(arr)
            embeddings[i] = arr.tolist()
        
        result = engine.cluster_patterns(embeddings, [{"id": i} for i in range(10)])
        
        reps = engine.get_cluster_representatives(
            embeddings, result['labels'], result['probabilities'], n_per_cluster=2
        )
        
        if result['n_clusters'] > 0:
            assert len(reps) == result['n_clusters']
            for cluster_id, indices in reps.items():
                assert len(indices) <= 2