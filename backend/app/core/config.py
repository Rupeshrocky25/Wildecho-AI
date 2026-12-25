import os
from pathlib import Path
from pydantic_settings import BaseSettings
from typing import Optional


BASE_DIR = Path(__file__).resolve().parents[3]
DEFAULT_STORAGE_ROOT = BASE_DIR / "storage"
DEFAULT_DB_PATH = (DEFAULT_STORAGE_ROOT / "wildecho.db").as_posix()

class Settings(BaseSettings):
    # Application
    APP_NAME: str = "WildEcho AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    # Database
    DATABASE_URL: str = f"sqlite+aiosqlite:///{DEFAULT_DB_PATH}"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Celery
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Storage
    STORAGE_ROOT: str = str(DEFAULT_STORAGE_ROOT)
    RECORDINGS_PATH: str = "recordings"
    SEGMENTS_PATH: str = "segments"
    REFERENCE_LIBRARY_PATH: str = "reference_library"
    UNKNOWN_EVENTS_PATH: str = "unknown_events"
    MODELS_PATH: str = "models"
    INDEXES_PATH: str = "indexes"

    # Audio Processing
    TARGET_SAMPLE_RATE: int = 22050
    MAX_UPLOAD_SIZE_MB: int = 10240
    CHUNK_DURATION_SECONDS: float = 30.0
    OVERLAP_SECONDS: float = 2.0
    MIN_EVENT_DURATION: float = 0.1
    MAX_EVENT_DURATION: float = 30.0
    SILENCE_THRESHOLD_DB: float = -50.0
    MIN_FREQUENCY: float = 20.0
    MAX_FREQUENCY: float = 11000.0

    # Recognition
    OFFLINE_MODE: bool = True
    EMBEDDING_MODEL_NAME: str = "panns"  # "panns" (universal Cnn14 2048-d), "birdnet", "perch", "custom"
    EMBEDDING_DIMENSION: int = 2048
    EMBEDDING_BATCH_SIZE: int = 16
    SIMILARITY_THRESHOLD: float = 0.72
    AUTO_MATCH_HIGH_CONFIDENCE_THRESHOLD: float = 0.88
    AUTO_MATCH_UNCERTAIN_THRESHOLD: float = 0.72
    CLUSTERING_MIN_SAMPLES: int = 2
    CLUSTERING_MIN_CLUSTER_SIZE: int = 2

    # Microphone Ingestion
    WS_HEARTBEAT_INTERVAL: int = 30
    WS_MAX_MESSAGE_SIZE: int = 10 * 1024 * 1024  # 10MB
    AUDIO_BUFFER_SECONDS: float = 2.0
    MAX_CONCURRENT_STREAMS: int = 16

    # Security
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS
    ALLOWED_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "allow"

    @property
    def storage_paths(self) -> dict[str, Path]:
        root = Path(self.STORAGE_ROOT)
        return {
            "recordings": root / self.RECORDINGS_PATH,
            "segments": root / self.SEGMENTS_PATH,
            "reference_library": root / self.REFERENCE_LIBRARY_PATH,
            "unknown_events": root / self.UNKNOWN_EVENTS_PATH,
            "models": root / self.MODELS_PATH,
            "indexes": root / self.INDEXES_PATH,
        }

    def ensure_storage_dirs(self) -> None:
        for path in self.storage_paths.values():
            path.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_storage_dirs()