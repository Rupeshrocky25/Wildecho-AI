import enum
from datetime import datetime
from sqlalchemy import (
    String,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Float,
    Boolean,
    Text,
    BigInteger,
    Index,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base


class RecordingStatus(str, enum.Enum):
    UPLOADING = "uploading"
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    ARCHIVED = "archived"
    DELETED = "deleted"


class ProcessingJobStatus(str, enum.Enum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ProcessingStage(str, enum.Enum):
    UPLOAD = "upload"
    DECODING = "decoding"
    NORMALIZATION = "normalization"
    CHUNKING = "chunking"
    EVENT_DETECTION = "event_detection"
    FEATURE_EXTRACTION = "feature_extraction"
    EMBEDDING_GENERATION = "embedding_generation"
    SIMILARITY_SEARCH = "similarity_search"
    CLUSTERING = "clustering"
    PATTERN_MATCHING = "pattern_matching"
    FINALIZING = "finalizing"


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    microphone_id: Mapped[int] = mapped_column(ForeignKey("microphones.id"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    sample_rate: Mapped[int | None] = mapped_column(Integer)
    channel_count: Mapped[int | None] = mapped_column(Integer)
    bit_depth: Mapped[int | None] = mapped_column(Integer)
    audio_format: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[RecordingStatus] = mapped_column(
        Enum(RecordingStatus), default=RecordingStatus.UPLOADING, nullable=False
    )
    upload_started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    upload_completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime)
    processing_completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    error_message: Mapped[str | None] = mapped_column(Text)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    microphone: Mapped["Microphone"] = relationship(back_populates="recordings", lazy="selectin")
    channels: Mapped[list["RecordingChannel"]] = relationship(back_populates="recording", lazy="selectin")
    processing_jobs: Mapped[list["ProcessingJob"]] = relationship(back_populates="recording", lazy="selectin")
    audio_segments: Mapped[list["AudioSegment"]] = relationship(back_populates="recording", lazy="selectin")
    chunks: Mapped[list["RecordingChunk"]] = relationship(back_populates="recording", cascade="all, delete-orphan")
    silence_intervals: Mapped[list["SilenceInterval"]] = relationship(back_populates="recording", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_recording_microphone_status", "microphone_id", "status"),
        Index("ix_recording_created", "created_at"),
    )


class RecordingChannel(Base):
    __tablename__ = "recording_channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), nullable=False)
    channel_index: Mapped[int] = mapped_column(Integer, default=0)
    file_path: Mapped[str] = mapped_column(String(500))
    sample_rate: Mapped[int] = mapped_column(Integer)
    duration_seconds: Mapped[float] = mapped_column(Float)
    rms_level_db: Mapped[float | None] = mapped_column(Float)
    peak_level_db: Mapped[float | None] = mapped_column(Float)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    recording: Mapped["Recording"] = relationship(back_populates="channels")

    __table_args__ = (
        UniqueConstraint("recording_id", "channel_index", name="uq_recording_channel"),
    )


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), nullable=False)
    job_type: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[ProcessingJobStatus] = mapped_column(
        Enum(ProcessingJobStatus), default=ProcessingJobStatus.PENDING, nullable=False
    )
    current_stage: Mapped[ProcessingStage | None] = mapped_column(Enum(ProcessingStage))
    progress_percent: Mapped[float] = mapped_column(Float, default=0.0)
    stage_progress_percent: Mapped[float] = mapped_column(Float, default=0.0)
    total_stages: Mapped[int] = mapped_column(Integer, default=0)
    completed_stages: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    error_details: Mapped[dict] = mapped_column(JSON, default=dict)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    celery_task_id: Mapped[str | None] = mapped_column(String(100))
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    recording: Mapped["Recording"] = relationship(back_populates="processing_jobs")

    __table_args__ = (
        Index("ix_processing_job_status", "status"),
        Index("ix_processing_job_recording", "recording_id"),
    )


class RecordingChunk(Base):
    """Tracks streaming chunk coverage and resumable analysis state for a recording."""
    __tablename__ = "recording_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    chunk_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_time_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    rms_db: Mapped[float | None] = mapped_column(Float)
    peak_db: Mapped[float | None] = mapped_column(Float)
    noise_floor_db: Mapped[float | None] = mapped_column(Float)
    clipping_count: Mapped[int] = mapped_column(Integer, default=0)
    events_detected: Mapped[int] = mapped_column(Integer, default=0)
    analysis_result: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    recording: Mapped["Recording"] = relationship(back_populates="chunks")

    __table_args__ = (
        UniqueConstraint("recording_id", "chunk_index", name="uq_recording_chunk_index"),
        Index("ix_recording_chunk_status", "recording_id", "status"),
    )


class SilenceInterval(Base):
    """Preserves silence and empty-audio intervals across the recording timeline."""
    __tablename__ = "silence_intervals"

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), nullable=False)
    interval_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_time_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    mean_db: Mapped[float] = mapped_column(Float, default=-120.0)
    peak_db: Mapped[float] = mapped_column(Float, default=-120.0)
    interval_type: Mapped[str] = mapped_column(String(40), default="internal_silence")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    recording: Mapped["Recording"] = relationship(back_populates="silence_intervals")

    __table_args__ = (
        Index("ix_silence_interval_recording", "recording_id", "start_time_seconds"),
    )