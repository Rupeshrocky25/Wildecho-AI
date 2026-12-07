# WildEcho AI - Recognition Engine

## Overview

The recognition engine is a modular, local-first system for wildlife sound identification. It combines multiple recognition approaches to provide robust species identification while maintaining transparency about confidence and uncertainty.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    RecognitionEngine                            │
├─────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │FeatureExtractor│ │EmbeddingGen. │ │SimilaritySearch│        │
│  │  (librosa)   │  │ (BirdNET/    │  │    (FAISS)   │        │
│  └──────┬───────┘  │   Perch/     │  └──────┬───────┘        │
│         │          │   Custom)    │         │                │
│         ▼          └──────┬───────┘         ▼                │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              SpeciesClassifier                       │   │
│  │  (Local multi-label: ONNX/TFLite/PyTorch)           │   │
│  └──────────────────────────────────────────────────────┘   │
│         │                                                    │
│         ▼                                                    │
│  ┌──────────────────────────────────────────────────────┐   │
│  │              Fusion & Decision Logic                 │   │
│  │  • Combine similarity + classifier scores            │   │
│  │  • Multi-label threshold handling                    │   │
│  │  • Unknown rejection                                 │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

## Recognition Methods

### 1. Acoustic Feature Analysis

Extracts traditional signal processing features:

```python
features = {
    # Spectral shape
    "spectral_centroid_mean": float,
    "spectral_centroid_std": float,
    "spectral_bandwidth_mean": float,
    "spectral_bandwidth_std": float,
    "spectral_rolloff_mean": float,
    "spectral_rolloff_std": float,
    "spectral_flatness_mean": float,
    "spectral_contrast_0_mean": float,
    # ... 7 contrast bands
    
    # MFCC (20 coefficients × 2 stats = 40 dims)
    "mfcc": [[mean, std], ...],
    
    # Mel spectrogram (128 bands × time frames)
    "mel_spectrogram": [[...], ...],
    
    # Temporal
    "zero_crossing_rate_mean": float,
    "zero_crossing_rate_std": float,
    "rms_mean": float,
    "rms_std": float,
    "tempo": float,
    
    # Tonality
    "chroma_0_mean": float,  # 12 chroma bands
    "pitch_mean": float,
    "pitch_std": float,
}
```

**Use cases**: Baseline comparison, fallback when embeddings unavailable, clustering features.

### 2. Local Embedding & Similarity Matching

Generates fixed-dimension vectors using pre-trained audio encoders:

| Model | Dimension | License | Species Coverage |
|-------|-----------|---------|------------------|
| BirdNET | 1024 | CC BY-NC 4.0 | 3000+ birds |
| Perch | 1280 | Apache 2.0 | 10000+ birds |
| Custom | Configurable | Varies | Domain-specific |

**Process**:
1. Load 5-second audio window (22050 Hz)
2. Compute mel spectrogram
3. Pass through encoder (CNN + pooling)
4. L2-normalize output vector
5. Search FAISS index (cosine similarity via inner product)
6. Return top-k matches with scores

**Threshold**: Default 0.75 cosine similarity (configurable)

### 3. Species Classification

Local multi-label classifier for direct species prediction:

- **Input**: Mel spectrogram (128×216) or raw waveform
- **Architecture**: CNN (EfficientNet/MobileNet variants) or Transformer
- **Output**: Per-class probabilities (sigmoid for multi-label)
- **Threshold**: 0.5 default per class (configurable)
- **Supported formats**: ONNX, TensorFlow Lite, PyTorch JIT

**Advantages**: Direct probability calibration, faster than similarity search
**Limitations**: Fixed vocabulary, requires retraining for new species

### 4. Multi-Label Detection

Handles overlapping vocalizations:

```python
# Example output
{
    "single_label_predictions": [
        {"label": "Indian Peafowl", "confidence": 0.87, "class_index": 42},
        {"label": "Asian Koel", "confidence": 0.72, "class_index": 15},
    ],
    "multi_label_predictions": [
        {"label": "Indian Peafowl", "confidence": 0.87},
        {"label": "Asian Koel", "confidence": 0.72},
        {"label": "Jungle Babbler", "confidence": 0.34},
    ]
}
```

**Strategy**: 
- Primary: Top single-label predictions
- Secondary: All multi-label above threshold (0.3)
- Overlap handling: Temporal clustering + confidence thresholding

### 5. Unknown Rejection

Critical for scientific integrity:

| Input | Output |
|-------|--------|
| Clear species match | `{"status": "known", "species": [...], "confidence": 0.87}` |
| Weak match | `{"status": "possible", "species": [...], "confidence": 0.45}` |
| Multiple candidates | `{"status": "ambiguous", "candidates": [...], "max_confidence": 0.52}` |
| No match above threshold | `{"status": "unknown", "top_matches": [...], "max_similarity": 0.38}` |
| Low quality audio | `{"status": "inconclusive", "reason": "low_snr"}` |
| Background noise | `{"status": "non_target", "reason": "wind_rain"}` |

**Never**: Force assignment to closest species
**Always**: Report confidence honestly, create UnknownEvent for review

## Clustering & Pattern Discovery

### HDBSCAN Clustering

Groups similar acoustic events without predefined categories:

```python
clusterer = PatternClusterer(
    min_cluster_size=5,      # Minimum events per pattern
    min_samples=3,           # Core point threshold
    metric="cosine",         # Embedding space metric
    cluster_selection_method="eom"  # Excess of Mass
)

result = clusterer.fit(embeddings, metadata)
# Returns:
# - labels: cluster assignment (-1 = noise)
# - probabilities: cluster membership confidence
# - centroids: mean embedding per cluster
# - silhouette_score: clustering quality
```

### Pattern Representation

Each discovered pattern stores:
- Centroid embedding (for similarity search)
- Representative audio segment
- Occurrence count across recordings
- Average acoustic features
- Candidate species (if matched)
- Verification status

## Dynamic Library Integration

### Adding New References

```python
# After researcher approval
recognition.add_reference_embedding(
    embedding=new_reference.embedding,
    metadata={
        "entity_type": "reference",
        "entity_id": reference.id,
        "species_id": species_id,
        "call_type_id": call_type_id,
        "pattern_id": pattern.id,
    }
)
```

### Incremental Updates

- New embeddings added to FAISS index immediately
- No full retraining required
- Index persisted to disk (`/storage/indexes/faiss.index`)
- Metadata stored alongside (`/storage/indexes/faiss_metadata.json`)

### Library Versioning

Each approval increments library version:
```python
LibraryVersion(
    version="v202401151030",
    previous_version="v202401150900",
    species_count=42,
    reference_recordings_count=156,
    patterns_count=234,
    embeddings_count=1200,
    changes_summary={"added_references": 3, "new_species": 1}
)
```

## Configuration

### Environment Variables

```bash
# Recognition
EMBEDDING_MODEL_NAME=birdnet          # birdnet, perch, custom
EMBEDDING_DIMENSION=1024
SIMILARITY_THRESHOLD=0.75
CLUSTERING_MIN_SAMPLES=3
CLUSTERING_MIN_CLUSTER_SIZE=5

# Audio Processing
TARGET_SAMPLE_RATE=22050
MIN_FREQUENCY=20.0
MAX_FREQUENCY=11000.0
MIN_EVENT_DURATION=0.1
MAX_EVENT_DURATION=30.0
SILENCE_THRESHOLD_DB=-50.0
CHUNK_DURATION_SECONDS=5.0
OVERLAP_SECONDS=1.0
```

### Model Files

Place model files in `/storage/models/`:
```
/storage/models/
├── birdnet/
│   ├── model.h5          # Keras model
│   └── labels.txt        # Class labels
├── perch/
│   ├── model.pt          # TorchScript model
│   └── labels.txt
└── custom/
    ├── model.onnx        # ONNX model
    └── labels.txt
```

## Performance

### Benchmarks (CPU, 22050 Hz, 5s window)

| Operation | Time | Memory |
|-----------|------|--------|
| Feature extraction | ~50ms | ~50MB |
| BirdNET embedding | ~200ms | ~200MB |
| FAISS search (10k refs) | ~5ms | ~100MB |
| Classifier inference | ~100ms | ~300MB |
| **Full pipeline** | **~350ms** | **~500MB** |

### Optimization Tips

1. **Batch processing**: Process multiple chunks together
2. **Model quantization**: Use INT8 TFLite for faster inference
3. **GPU acceleration**: Enable CUDA for PyTorch/TensorFlow models
4. **Index sharding**: Split FAISS index by species groups
5. **Caching**: Cache frequent embeddings in Redis

## Extending the Engine

### Adding a New Embedding Model

```python
class CustomEmbeddingGenerator(EmbeddingGenerator):
    def _load_custom(self):
        import torch
        self.model = torch.jit.load(self.model_path)
        self.embedding_dim = 512  # Set correct dimension
    
    async def _generate_custom_embedding(self, y):
        tensor = torch.from_numpy(y).float().unsqueeze(0)
        with torch.no_grad():
            emb = self.model(tensor)
        return emb.cpu().numpy().flatten()

# Register in RecognitionEngine
engine.embedding_generator = CustomEmbeddingGenerator("custom", "/path/to/model.pt")
```

### Adding a New Classifier

```python
class CustomClassifier(SpeciesClassifier):
    def _load_torch_model(self):
        import torch
        self.model = torch.jit.load(self.model_path)
        # ... load labels ...
    
    def predict_multilabel(self, audio, sr, threshold=0.3):
        # Custom preprocessing
        # Custom inference
        return results
```

## Testing

### Unit Tests

```bash
cd backend
pytest tests/recognition/ -v
```

Test coverage:
- Feature extraction correctness
- Embedding generation (with mock models)
- Similarity search accuracy
- Clustering behavior
- Classification thresholds
- Unknown rejection logic

### Integration Tests

```bash
pytest tests/integration/test_recognition_pipeline.py -v
```

Full pipeline test with real audio fixtures.

## Troubleshooting

### No Embeddings Generated
- Check model file exists at `model_path`
- Verify TensorFlow/PyTorch installed
- Check model input shape matches audio preprocessing

### Poor Similarity Matches
- Verify reference embeddings added to index
- Check `SIMILARITY_THRESHOLD` not too high
- Ensure embedding model matches reference model

### Classifier Not Available
- Verify model file and labels exist
- Check input sample rate matches model expectation
- Ensure ONNX/TFLite runtime installed

### Clustering Produces No Clusters
- Increase `min_cluster_size` or `min_samples`
- Check embedding quality (dimensionality, normalization)
- Verify sufficient samples (> min_cluster_size)

## Future Enhancements

- [ ] Source separation for overlapping calls
- [ ] Temporal context modeling (HMM/CRF)
- [ ] Active learning for researcher feedback
- [ ] Cross-microphone coincidence detection
- [ ] Acoustic localization (TDOA)
- [ ] Real-time streaming inference optimization