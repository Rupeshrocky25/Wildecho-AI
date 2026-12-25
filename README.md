# WildEcho AI

## Label reviewer controls and saved record

Open a labeled pattern in Pattern Inspector and select a permitted clip.
The [LabelReviewPanel](frontend/src/components/LabelReviewPanel.tsx) shows
**Confirm label** and **Correct label**. Enter the reviewer ID, optionally
choose a reason, then save. Corrections require a different label and are
recorded as provisional.

The panel displays the complete record returned after saving and reloading.
The [library service](backend/app/services/library_service.py) persists the
record in `label_review_records`. The example below uses synthetic IDs from
a mocked session and represents a correction.
~~~json
{
  "review_id": "119000c7-6f52-401b-971a-ef5dee17d538",
  "pattern_id": 3,
  "clip_id": 26,
  "action": "correct",
  "reference_label": "Indian Flying Fox",
  "previous_label": "Unknown call",
  "label": "Indian Flying Fox",
  "decision": "provisional",
  "reviewer_id": 7,
  "recorded_at": "2026-12-25T03:10:00Z",
  "reason": "incorrect_label",
  "provenance": {
    "sample_clip_id": "WSA-AUD-0003",
    "source": "xeno-canto XC825550 (location redacted)",
    "credit": "Recordist as listed on xeno-canto XC825550",
    "permission_basis": "Creative Commons BY-NC-ND 4.0, checked on the source page 24 Dec 2026",
    "reference_label_source": "xeno-canto species label; call type uncertain",
    "handling_restrictions": "Non-commercial use with credit; do not share edited or trimmed copies",
    "sample_type": "real",
    "scope_confirmation": "Team reports CWS online call, 18 Dec 2026: species in scope, internet datasets may be used",
    "workspace_approval": "Team reports approval on 18 Dec 2026 by CWS Senior Program Manager, Fundraising and Partnership"
  }
}
~~~

Recording filenames and locations are excluded. Reviewer IDs are entered by the reviewer and checked for existence. See the [review workflow and test notes](docs/label-review-actions.md) for details.


**Complete Local Wildlife Acoustic Monitoring, Species Recognition & Dynamic Sound Library Platform**

WildEcho AI is a production-ready, locally-deployed wildlife acoustic monitoring system. It receives audio from multiple Raspberry Pi-based recording devices, processes recordings in real-time, identifies wildlife sounds using local ML models, maintains a continuously growing sound library, and provides researchers with a comprehensive dashboard for monitoring and analysis.

## Key Features

### 🎵 Audio Processing
- **Multi-format support**: WAV, FLAC, MP3, OGG (via FFmpeg)
- **Long recording handling**: Chunked processing with overlap for hours-long files
- **Event detection**: Energy-based segmentation with onset/offset refinement
- **Feature extraction**: MFCC, mel spectrograms, spectral/temporal/tonal features
- **Local embeddings**: BirdNET, Perch, or custom model integration

### 🔬 Species Recognition
- **Multi-method recognition**: Feature analysis + embedding similarity + classification
- **Multi-label detection**: Handles overlapping species vocalizations
- **Honest uncertainty**: Unknown rejection instead of forced classification
- **Local inference**: No external APIs, all processing on-premises
- **Configurable thresholds**: Per-method confidence tuning

### 📚 Dynamic Sound Library
- **Researcher-driven**: Human-in-the-loop verification workflow
- **Hierarchical taxonomy**: Species → Call Types → Reference Recordings
- **Multiple call types**: Contact, alarm, territorial, feeding, flight calls
- **Incremental updates**: New references searchable immediately
- **Full provenance**: Source recordings, researcher decisions, timestamps

### 🎙️ Live Microphone Monitoring
- **Independent streams**: Each microphone tracked separately with zone mapping
- **Real-time processing**: Continuous inference with WebSocket dashboard updates
- **Device management**: Registration, authentication, heartbeat monitoring
- **Scalable ingestion**: WebSocket protocol with base64 PCM16 audio chunks

### 🔍 Unknown Sound Management
- **Review queue**: Unmatched events with spectrograms and metadata
- **Researcher workflow**: Identify, create species, create call types, mark non-target
- **Audit trail**: Complete decision history with researcher attribution
- **Library integration**: Approved unknowns become new references

### 💾 Data Persistence & Reliability
- **PostgreSQL**: Full relational schema with constraints and indexes
- **Local storage**: Structured filesystem for audio files
- **Background jobs**: Celery workers for async processing
- **Survives restarts**: All data persists across reboots
- **Audit logging**: Complete change history for compliance

## Quick Start

### Docker Compose (Recommended)

```bash
# 1. Clone and configure
git clone <repo> Wildecho-AI
cd Wildecho-AI
cp .env.example .env
# Edit .env with secure SECRET_KEY

# 2. Start all services
docker-compose up -d

# 3. Access
# Frontend: http://localhost:5173
# Backend API: http://localhost:8000
# API Docs: http://localhost:8000/api/docs
```

### Manual Development Setup

```bash
# Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
# Start PostgreSQL & Redis (or docker-compose up -d postgres redis)
alembic upgrade head
uvicorn app.main:app --reload

# Celery workers (separate terminals)
celery -A app.workers.celery_app worker -Q audio_processing -c 2 --loglevel=info
celery -A app.workers.celery_app beat --loglevel=info

# Frontend
cd frontend
npm install
npm run dev
```

## Hardware Integration

Raspberry Pi devices connect via WebSocket using the documented protocol:

```
ws://server:8000/api/v1/ws/connect?token=<auth_token>&client_type=device
```

See [Hardware Integration Guide](docs/hardware-integration.md) for:
- Device registration and authentication
- Audio streaming protocol (base64 PCM16 chunks)
- Python client example code
- Network and format requirements

## Documentation

| Document | Description |
|----------|-------------|
| [Setup Guide](docs/setup.md) | Installation, configuration, troubleshooting |
| [Architecture](docs/architecture.md) | System design, data flows, components |
| [API Reference](docs/api.md) | Complete REST & WebSocket API |
| [Database Schema](docs/database.md) | Tables, relationships, indexes |
| [Recognition Engine](docs/recognition-engine.md) | ML pipeline, models, extension |
| [Hardware Integration](docs/hardware-integration.md) | Device protocol, client examples |

## Project Structure

```
Wildecho-AI/
├── backend/                    # FastAPI backend
│   ├── app/
│   │   ├── api/v1/            # REST endpoints
│   │   ├── audio/             # Audio processing pipeline
│   │   ├── core/              # Config, security
│   │   ├── database/          # SQLAlchemy models, session
│   │   ├── ingestion/         # Device stream handling
│   │   ├── models/            # ORM models
│   │   ├── recognition/       # ML recognition engine
│   │   ├── schemas/           # Pydantic request/response
│   │   ├── services/          # Business logic
│   │   ├── websocket/         # Real-time communication
│   │   └── workers/           # Celery background tasks
│   ├── migrations/            # Alembic DB migrations
│   ├── tests/                 # Unit & integration tests
│   ├── Dockerfile
│   ├── Dockerfile.worker
│   └── requirements.txt
├── frontend/                   # React + TypeScript dashboard
│   ├── src/
│   │   ├── components/        # Reusable UI components
│   │   ├── hooks/             # React hooks (useApi, useWebSocket)
│   │   ├── pages/             # Page components
│   │   ├── services/          # API client
│   │   └── types/             # TypeScript types
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── deployment/                 # Docker Compose, configs
├── docs/                       # Documentation
├── storage/                    # Local file storage (runtime)
│   ├── recordings/
│   ├── segments/
│   ├── reference_library/
│   ├── unknown_events/
│   ├── models/
│   └── indexes/
├── .env.example
├── docker-compose.yml
└── README.md
```

## Technology Stack

| Layer | Technologies |
|-------|--------------|
| **Frontend** | React 18, TypeScript, Vite, Lucide Icons |
| **Backend** | FastAPI, SQLAlchemy 2.0, Pydantic 2, Alembic |
| **Database** | PostgreSQL 16 (asyncpg) |
| **Queue/Cache** | Redis 7, Celery 5 |
| **Audio** | librosa, soundfile, FFmpeg, pydub, noisereduce |
| **ML** | scikit-learn, HDBSCAN, FAISS, ONNX/TFLite/PyTorch |
| **Visualization** | matplotlib, librosa.display |
| **Deployment** | Docker Compose, Nginx |

## Operational Commands

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f backend
docker-compose logs -f worker-audio

# Restart specific service
docker-compose restart backend

# Run database migrations
docker-compose exec backend alembic upgrade head

# Create new migration
docker-compose exec backend alembic revision --autogenerate -m "description"

# Backup database
docker-compose exec postgres pg_dump -U wildecho wildecho > backup.sql

# Restore database
docker-compose exec -T postgres psql -U wildecho wildecho < backup.sql

# Stop all
docker-compose down

# Stop with volume removal (DATA LOSS)
docker-compose down -v
```

## Configuration

Key environment variables (see `.env.example`):

```bash
# Required
SECRET_KEY=your-32-char-secret-key
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
REDIS_URL=redis://host:6379/0

# Audio
TARGET_SAMPLE_RATE=22050
MAX_UPLOAD_SIZE_MB=2048
SIMILARITY_THRESHOLD=0.75

# Recognition
EMBEDDING_MODEL_NAME=birdnet  # or perch, custom
```

## Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open Pull Request

## License

This project is licensed under the MIT License - see [LICENSE](LICENSE) for details.

## Acknowledgments

- [BirdNET](https://github.com/kahst/BirdNET) for bird audio embeddings
- [Perch](https://github.com/google-research/perch) for audio representation learning
- [librosa](https://librosa.org/) for audio analysis
- [FAISS](https://github.com/facebookresearch/faiss) for similarity search
- [HDBSCAN](https://hdbscan.readthedocs.io/) for clustering

## Support

For issues and questions:
- Check [troubleshooting](docs/setup.md#troubleshooting) in setup guide
- Review [API documentation](docs/api.md) for integration
- Open GitHub issue with logs and reproduction steps#   W i l d e c h o - A I  
 #   W i l d e c h o - A I  
 