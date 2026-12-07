# WildEcho AI - Setup Guide

## Prerequisites

- Docker and Docker Compose (recommended)
- OR: Python 3.11+, PostgreSQL 16+, Redis 7+, FFmpeg
- Node.js 20+ for frontend development

## Quick Start with Docker Compose

```bash
# 1. Clone the repository
cd Wildecho-AI

# 2. Copy environment configuration
cp .env.example .env
# Edit .env with your settings (especially SECRET_KEY)

# 3. Start all services
docker-compose up -d

# 4. Access the application
# Frontend: http://localhost:5173
# Backend API: http://localhost:8000
# API Docs: http://localhost:8000/api/docs
```

## Manual Setup (Development)

### Backend

```bash
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows

# Install dependencies
pip install -r requirements.txt

# Set up environment
cp ../.env.example .env
# Edit .env

# Start PostgreSQL and Redis (or use Docker for just these)
docker-compose up -d postgres redis

# Run database migrations
alembic upgrade head

# Start backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# In another terminal, start Celery worker
celery -A app.workers.celery_app worker -Q audio_processing -c 2 --loglevel=info

# In another terminal, start Celery beat
celery -A app.workers.celery_app beat --loglevel=info
```

### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

## Database Migrations

```bash
cd backend

# Create new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

## Configuration

Key environment variables:

| Variable | Description | Default |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql+asyncpg://wildecho:wildecho@localhost:5432/wildecho` |
| `REDIS_URL` | Redis connection string | `redis://localhost:6379/0` |
| `SECRET_KEY` | JWT secret key (change in production!) | Required |
| `STORAGE_ROOT` | Local storage path | `/app/storage` |
| `TARGET_SAMPLE_RATE` | Audio processing sample rate | `22050` |
| `MAX_UPLOAD_SIZE_MB` | Maximum upload size | `2048` |
| `SIMILARITY_THRESHOLD` | Embedding similarity threshold | `0.75` |

## Storage Structure

```
/app/storage/
├── recordings/          # Original uploaded recordings
├── segments/            # Extracted audio segments
├── reference_library/   # Approved reference recordings
├── unknown_events/      # Unknown acoustic events
├── models/              # Trained model files
└── indexes/             # FAISS similarity indexes
```

## Hardware Integration

See [Hardware Integration Guide](hardware-integration.md) for Raspberry Pi device setup.

## Testing

```bash
# Backend tests
cd backend
pytest

# Frontend tests
cd frontend
npm test
```

## Production Deployment

1. Use `docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d`
2. Set `DEBUG=false` and strong `SECRET_KEY`
3. Configure SSL certificates in `deployment/nginx/ssl/`
4. Set up reverse proxy with Nginx
5. Configure backup for PostgreSQL and storage volumes

## Troubleshooting

### Backend won't start
- Check PostgreSQL and Redis are running
- Verify `DATABASE_URL` and `REDIS_URL` in `.env`
- Check logs: `docker-compose logs backend`

### Audio processing fails
- Ensure FFmpeg is installed
- Check storage permissions
- Verify `STORAGE_ROOT` is writable

### Frontend can't connect to backend
- Check CORS settings in `ALLOWED_ORIGINS`
- Verify backend is running on port 8000
- Check browser console for errors

### Microphone not showing online
- Verify device registration with correct auth token
- Check WebSocket connection in browser dev tools
- Ensure `WS_HEARTBEAT_INTERVAL` matches device config

## Support

For issues, check logs in:
- Backend: `docker-compose logs -f backend`
- Workers: `docker-compose logs -f worker-audio`
- Database: `docker-compose logs -f postgres`