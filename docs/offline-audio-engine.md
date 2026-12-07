# Universal Offline Audio Analysis & Sound Discovery Engine

## Overview

WildEcho AI includes a **100% offline, universal acoustic analysis and sound discovery engine** built into the FastAPI backend. It accepts **any audio recording** (human speech, music, machinery, vehicles, weather, wildlife, unknown acoustic phenomena, silence) in **WAV, MP3, FLAC, M4A, AAC, OGG, OPUS, WMA, AIFF** without requiring species labels, internet access, or external APIs.

---

## Architecture

1. **Universal Streaming Decoder (`backend/app/audio/processor.py`)**
   - Uses **PyAV (`av`)** with bundled FFmpeg codecs (`libavformat`, `libavcodec`, `libswresample`) + `soundfile`.
   - Streams overlapping chunks sequentially in constant `O(chunk_size)` RAM — capable of processing **30+ hour recordings** without loading the full file into memory.
   - **Never modifies the original recording**; creates standardized in-memory analysis copies with DC-offset removal, conservative loudness normalization (no clipping, no silent amplification), and pitch/speed-preserving resampling.

2. **Adaptive Silence & Timeline Tracking (`backend/app/audio/segmentation.py`)**
   - Estimates per-chunk noise floor using 15th-percentile frame RMS and dynamic range.
   - Distinguishes true digital/near-empty silence (`empty_audio`) from quiet background ambience.
   - Records `SilenceInterval` entries (`leading_silence`, `internal_silence`, `trailing_silence`, `empty_audio`) and preserves the complete timeline (`recording_start`, `first_sound_time`, `last_sound_time`, `recording_end`).

3. **Universal Sound Event Detection (`backend/app/audio/segmentation.py`)**
   - Combines **adaptive energy envelope**, **spectral-flux onset detection** (for transients and overlapping sounds), and **overlapping sliding-window fallback** (for continuous steady sounds like machinery, rain, or sustained tones).
   - Deduplicates overlapping events across chunk boundaries (`_deduplicate_events`) while preserving exact global timestamps.

4. **Local Pretrained Acoustic Embeddings (`backend/app/audio/embeddings.py`)**
   - **Primary Model**: **PANNs `Cnn14`** (`Cnn14_mAP=0.431.pth`, 2048-dimensional general-purpose acoustic embeddings pretrained on AudioSet 527 universal sound classes).
   - Stored locally under `storage/models/panns/` (`Cnn14_mAP=0.431.pth` + `class_labels_indices.csv`).
   - Runs locally in batches on **NVIDIA CUDA GPU** (when available) or **CPU**, with **zero internet calls** during inference.

5. **Similarity Search, Clustering & Unique Sound Preservation (`backend/app/recognition/`)**
   - **FAISS (`IndexFlatIP`)** cosine similarity index persisted locally in `storage/indexes/`.
   - **HDBSCAN / DBSCAN / Hierarchical clustering** groups repeated acoustic patterns automatically without forcing unrelated sounds together.
   - **Single-occurrence / unique sounds** (`is_unique=True`) are preserved as standalone `AcousticPattern` entries and never discarded.

6. **Human Identification & Species Library Integration (`backend/app/services/library_service.py`)**
   - `POST /api/v1/library/patterns/{id}/identify` supports both:
     - **Biological species** (`is_biological=true`): Links/creates entry in the existing `Species` Library, creates a `ReferenceRecording` for the representative clip, indexes the embedding in FAISS, and preserves the original `AcousticPattern` group & history.
     - **Non-biological sounds** (`is_biological=false`): Saves `human_label` and `sound_category` (e.g., `machinery`, `voice`, `vehicle`) and indexes the embedding for future similarity matching without forcing it into a biological species.
   - `POST /api/v1/library/patterns/{id}/split` and `POST /api/v1/library/patterns/merge` allow researchers to refine discovered groups while preserving identification history.

---

## Local Setup & Offline Execution

### 1. Install Dependencies
```powershell
& "C:\Wildecho AI\.venv\Scripts\python.exe" -m pip install av faiss-cpu torchlibrosa torch panns-inference
```

### 2. Download Local Model Weights (One-Time Setup)
Ensure `storage/models/panns/Cnn14_mAP=0.431.pth` and `storage/models/panns/class_labels_indices.csv` exist locally. Once downloaded, the engine runs **100% offline** with the internet disconnected.

### 3. Run the Application
```powershell
# Backend
& "C:\Wildecho AI\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Frontend
cd frontend; npm run dev -- --host 127.0.0.1 --port 5173
```

### 4. Run Offline Engine & Full Audit Tests
```powershell
$env:PYTHONPATH='backend'
& "C:\Wildecho AI\.venv\Scripts\python.exe" backend/tests/test_universal_engine.py
& "C:\Wildecho AI\.venv\Scripts\python.exe" backend/tests/run_full_audit.py
```
