# WildEcho AI - System Architecture

## Overview

WildEcho AI is a local-first wildlife acoustic monitoring platform designed for real-time species identification and sound library management. The system operates entirely on-premises with no external cloud dependencies.

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            WildEcho AI System                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────┐  │
│  │   Frontend   │◄──►│   Backend    │◄──►│  PostgreSQL  │    │  Redis   │  │
│  │  (React/TS)  │    │  (FastAPI)   │    │  (Primary DB)│    │ (Cache/   │  │
│  └──────────────┘    └──────────────┘    └──────────────┘    │  Queue)  │  │
│         │                   │                   │             └──────────┘  │
│         │                   │                   │                    │       │
│         ▼                   ▼                   ▼                    ▼       │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                        Local File Storage                            │   │
│  │  recordings/  segments/  reference_library/  unknown_events/  models/ │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                      Background Workers (Celery)                     │   │
│  │  Audio Processing  │  Model Training  │  Periodic Tasks              │   │
│  └──────────────────────────────────────────────────────────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
                              ▲
                              │ WebSocket
                              ▼
                    ┌─────────────────┐
                    │  Raspberry Pi   │
                    │  Devices (N)    │
                    └─────────────────┘
```

## Components

### Frontend (React + TypeScript + Vite)

- **Setup & Training Dashboard**: Upload recordings, review patterns, manage species library
- **Live Analysis Dashboard**: Real-time microphone monitoring, detections, unknown events
- **WebSocket Client**: Real-time updates for detections, microphone status, processing progress
- **Audio Visualization**: Spectrograms, waveforms, playback controls

### Backend (FastAPI + Python)

#### API Layer (`app/api/v1/`)
- RESTful endpoints for all entities
- WebSocket endpoint for real-time communication
- Request validation with Pydantic schemas
- Structured error responses

#### Core Services (`app/services/`)
- **RecordingService**: Upload, storage, processing job management
- **SpeciesService**: Species, call types, reference recordings CRUD
- **DetectionService**: Detection storage, querying, statistics
- **UnknownEventService**: Unknown event workflow, researcher identification
- **MicrophoneService**: Device/microphone/zone registry, status tracking
- **AnalysisService**: Audio processing pipeline orchestration
- **LibraryService**: Dynamic sound library management
- **ModelService**: Model versioning, training, evaluation

#### Audio Processing (`app/audio/`)
- **AudioProcessor**: FFmpeg-based decoding, normalization, channel splitting
- **FeatureExtractor**: MFCC, mel spectrograms, spectral features, tonal features
- **EmbeddingGenerator**: Local model embeddings (BirdNET, Perch, custom)
- **AudioSegmenter**: Event detection, chunking, boundary refinement
- **SpectrogramGenerator**: Visualization data and image generation

#### Recognition Engine (`app/recognition/`)
- **RecognitionEngine**: Orchestrates all recognition methods
- **SimilaritySearch**: FAISS-based vector similarity search
- **PatternClusterer**: HDBSCAN/DBSCAN clustering of acoustic patterns
- **SpeciesClassifier**: Local multi-label classifier integration

#### Ingestion (`app/ingestion/`)
- **StreamHandler**: WebSocket message processing for device streams
- **Protocol**: Message definitions, encoding/decoding, example client code

#### Workers (`app/workers/`)
- **Celery Tasks**: Async audio processing, model training, maintenance
- **Periodic Tasks**: Stale microphone detection, cleanup, reporting

### Database (PostgreSQL)

#### Core Entities
- **Users & Roles**: Authentication and authorization
- **Devices & Microphones**: Hardware registry with status tracking
- **Forest Zones**: Geographic deployment areas
- **Recordings & Channels**: Audio files with metadata
- **Processing Jobs**: Background task tracking with progress
- **Audio Segments**: Extracted events with features and embeddings
- **Acoustic Patterns**: Discovered/clustered sound patterns
- **Species & Call Types**: Taxonomic hierarchy with verification status
- **Reference Recordings**: Approved library entries
- **Detections**: Real-time and historical detection events
- **Unknown Events**: Unmatched sounds awaiting identification
- **Model Versions**: ML model registry with deployment status
- **Training Jobs**: Dataset preparation and model training tracking
- **Audit Logs**: Full change history for compliance

### Storage (Local Filesystem)

```
/storage/
├── recordings/           # Original uploads (preserved)
├── segments/             # Extracted event clips
├── reference_library/    # Approved references (symlinks to segments)
├── unknown_events/       # Unmatched event clips
├── models/               # Trained model files
└── indexes/              # FAISS similarity indexes
```

### Message Queue (Redis)

- Celery broker for task distribution
- Result backend for task results
- Pub/Sub for real-time notifications (optional)

## Data Flow

### Recording Upload & Analysis

```
1. User uploads audio file via frontend
2. Backend saves to storage/recordings/
3. Creates Recording record + ProcessingJob
4. Celery worker picks up job
5. AudioProcessor decodes to WAV/22050Hz/mono
6. AudioSegmenter creates overlapping chunks
7. Event detection on each chunk
8. FeatureExtractor computes features per event
9. EmbeddingGenerator creates vector embeddings
10. SimilaritySearch matches against reference library
11. PatternClusterer groups similar events
11. Results stored: AudioSegments, AcousticPatterns, Detections
12. Frontend notified via WebSocket
13. Researcher reviews in Setup dashboard
```

### Live Microphone Stream

```
1. Device connects via WebSocket, registers
2. Device sends stream_start for each microphone
3. Device streams audio_chunk messages (base64 PCM16)
4. StreamHandler buffers audio per microphone
5. When buffer reaches 2 seconds:
   - Convert to numpy array
   - Run recognition pipeline (features + embedding + similarity)
   - Create Detection records if matches found
   - Create UnknownEvent if no match above threshold
6. Broadcast detection/unknown events via WebSocket
7. Frontend updates Live Analysis dashboard in real-time
```

### Researcher Identification Workflow

```
1. UnknownEvent appears in review queue
2. Researcher listens to audio, views spectrogram
3. Researcher submits identification:
   - Links to existing species/call type
   - Proposes new candidate species
   - Proposes new call type for existing species
   - Marks as non-target/background
4. On approval:
   - Creates ReferenceRecording
   - Updates Species/CallType counts
   - Adds embedding to SimilaritySearch index
   - Increments LibraryVersion
   - Future audio can match this new reference
```

## Recognition Pipeline

```
Audio Segment (5s @ 22050Hz)
         │
         ▼
┌────────────────────────┐
│ Feature Extraction     │ ──► MFCC, Mel Spec, Spectral, Temporal
└────────────────────────┘
         │
         ▼
┌────────────────────────┐
│ Embedding Generation   │ ──► Local model (BirdNET/Perch/Custom)
│ (optional)             │     1024-dim vector
└────────────────────────┘
         │
         ▼
┌────────────────────────┐
│ Similarity Search      │ ──► FAISS index of reference embeddings
│ (cosine similarity)    │     Returns top-k matches with scores
└────────────────────────┘
         │
         ▼
┌────────────────────────┐
│ Species Classifier     │ ──► Local multi-label classifier
│ (optional)             │     Returns per-species probabilities
└────────────────────────┘
         │
         ▼
┌────────────────────────┐
│ Fusion & Decision      │ ──► Combine similarity + classifier
│                        │     Multi-label output with confidence
│                        │     Below threshold → UnknownEvent
└────────────────────────┘
```

## Security Model

- **Authentication**: JWT tokens with access/refresh rotation
- **Authorization**: Role-based (Administrator, Researcher, Viewer)
- **Device Auth**: Pre-shared tokens for hardware devices
- **Data Protection**: All data stored locally, no external transmission
- **Audit Trail**: All changes logged with user, timestamp, before/after values

## Scalability Considerations

| Component | Scaling Strategy |
|-----------|------------------|
| Backend API | Horizontal (stateless), load balancer |
| Audio Workers | Horizontal (Celery), queue partitioning |
| PostgreSQL | Vertical (primary), read replicas for queries |
| Redis | Cluster mode for high throughput |
| Storage | Network filesystem (NFS/S3-compatible) |
| FAISS Index | Sharded by species, periodic rebuild |

## Technology Stack

| Layer | Technology |
|-------|------------|
| Frontend | React 18, TypeScript, Vite, Lucide Icons |
| Backend | FastAPI, SQLAlchemy 2.0, Pydantic 2, Alembic |
| Database | PostgreSQL 16 (asyncpg) |
| Queue | Redis 7, Celery 5 |
| Audio | librosa, soundfile, FFmpeg, pydub |
| ML | scikit-learn, HDBSCAN, FAISS, ONNX/TFLite/PyTorch |
| Visualization | matplotlib, librosa.display |
| Deployment | Docker Compose, Nginx |

## Deployment Topology

### Development
- All services on single machine via Docker Compose
- Frontend dev server with hot reload
- Backend with auto-reload

### Production
- Separate hosts/containers for each service
- Nginx reverse proxy with SSL
- PostgreSQL with replication
- Redis cluster
- Shared storage (NFS/EFS)
- Monitoring: Prometheus + Grafana
- Logging: ELK/Loki stack

## Monitoring & Observability

- **Health Checks**: `/health` endpoint for all services
- **Metrics**: Prometheus `/metrics` on backend and workers
- **Structured Logging**: JSON logs with correlation IDs
- **Tracing**: OpenTelemetry integration (planned)
- **Alerts**: Stale microphones, failed jobs, disk space, queue depth