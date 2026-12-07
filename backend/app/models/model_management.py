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
    JSON,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base


class ModelStatus(str, enum.Enum):
    TRAINING = "training"
    EVALUATING = "evaluating"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    FAILED = "failed"
    ARCHIVED = "archived"


class TrainingJobStatus(str, enum.Enum):
    PENDING = "pending"
    PREPARING_DATA = "preparing_data"
    TRAINING = "training"
    VALIDATING = "validating"
    EVALUATING = "evaluating"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_type: Mapped[str] = mapped_column(String(50), nullable=False)
    framework: Mapped[str] = mapped_column(String(50))
    architecture: Mapped[str] = mapped_column(String(100))
    model_path: Mapped[str] = mapped_column(String(500))
    config_path: Mapped[str | None] = mapped_column(String(500))
    labels_path: Mapped[str | None] = mapped_column(String(500))
    supported_species: Mapped[list[str]] = mapped_column(JSON, default=list)
    supported_call_types: Mapped[list[str]] = mapped_column(JSON, default=list)
    input_sample_rate: Mapped[int] = mapped_column(Integer)
    input_channels: Mapped[int] = mapped_column(Integer)
    input_duration_seconds: Mapped[float] = mapped_column(Float)
    status: Mapped[ModelStatus] = mapped_column(
        Enum(ModelStatus), default=ModelStatus.TRAINING, nullable=False
    )
    is_production: Mapped[bool] = mapped_column(default=False)
    training_job_id: Mapped[int | None] = mapped_column(ForeignKey("training_jobs.id"))
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    deployed_at: Mapped[datetime | None] = mapped_column(DateTime)
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    training_job: Mapped["TrainingJob"] = relationship(back_populates="produced_model_version", foreign_keys=[training_job_id])
    evaluations: Mapped[list["ModelEvaluation"]] = relationship(back_populates="model_version")

    __table_args__ = (
        Index("ix_model_version_status", "status"),
        Index("ix_model_version_production", "is_production"),
    )


class ModelEvaluation(Base):
    __tablename__ = "model_evaluations"

    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(255))
    dataset_version: Mapped[str] = mapped_column(String(50))
    num_samples: Mapped[int] = mapped_column(Integer)
    num_species: Mapped[int] = mapped_column(Integer)
    overall_accuracy: Mapped[float | None] = mapped_column(Float)
    macro_f1: Mapped[float | None] = mapped_column(Float)
    weighted_f1: Mapped[float | None] = mapped_column(Float)
    per_class_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    confusion_matrix: Mapped[list[list[int]] | None] = mapped_column(JSON)
    inference_time_ms: Mapped[float | None] = mapped_column(Float)
    evaluation_config: Mapped[dict] = mapped_column(JSON, default=dict)
    evaluated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    notes: Mapped[str | None] = mapped_column(Text)

    model_version: Mapped["ModelVersion"] = relationship(back_populates="evaluations")
    evaluator: Mapped["User"] = relationship()


class TrainingDataset(Base):
    __tablename__ = "training_datasets"

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    species_list: Mapped[list[str]] = mapped_column(JSON, default=list)
    call_types_list: Mapped[list[str]] = mapped_column(JSON, default=list)
    total_samples: Mapped[int] = mapped_column(Integer, default=0)
    total_duration_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    train_split: Mapped[float] = mapped_column(Float, default=0.7)
    val_split: Mapped[float] = mapped_column(Float, default=0.15)
    test_split: Mapped[float] = mapped_column(Float, default=0.15)
    split_strategy: Mapped[str] = mapped_column(String(50), default="recording_level")
    class_distribution: Mapped[dict] = mapped_column(JSON, default=dict)
    augmentation_config: Mapped[dict] = mapped_column(JSON, default=dict)
    source_recordings: Mapped[list[int]] = mapped_column(JSON, default=list)
    source_reference_recordings: Mapped[list[int]] = mapped_column(JSON, default=list)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    is_active: Mapped[bool] = mapped_column(default=False)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    creator: Mapped["User"] = relationship(foreign_keys=[created_by])
    approver: Mapped["User"] = relationship(foreign_keys=[approved_by])
    training_jobs: Mapped[list["TrainingJob"]] = relationship(back_populates="dataset")

    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_dataset_version"),
    )


class TrainingJob(Base):
    __tablename__ = "training_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("training_datasets.id"), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100))
    model_type: Mapped[str] = mapped_column(String(50))
    base_model_version_id: Mapped[int | None] = mapped_column(ForeignKey("model_versions.id"))
    status: Mapped[TrainingJobStatus] = mapped_column(
        Enum(TrainingJobStatus), default=TrainingJobStatus.PENDING, nullable=False
    )
    progress_percent: Mapped[float] = mapped_column(Float, default=0.0)
    current_epoch: Mapped[int] = mapped_column(Integer, default=0)
    total_epochs: Mapped[int] = mapped_column(Integer)
    learning_rate: Mapped[float] = mapped_column(Float)
    batch_size: Mapped[int] = mapped_column(Integer)
    optimizer: Mapped[str] = mapped_column(String(50))
    loss_function: Mapped[str] = mapped_column(String(50))
    training_config: Mapped[dict] = mapped_column(JSON, default=dict)
    train_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    val_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    test_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    dataset: Mapped["TrainingDataset"] = relationship(back_populates="training_jobs")
    base_model_version: Mapped["ModelVersion"] = relationship(foreign_keys=[base_model_version_id])
    creator: Mapped["User"] = relationship()
    produced_model_version: Mapped[list["ModelVersion"]] = relationship(back_populates="training_job", foreign_keys="[ModelVersion.training_job_id]")

    __table_args__ = (
        Index("ix_training_job_status", "status"),
    )


class LibraryVersion(Base):
    __tablename__ = "library_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    previous_version: Mapped[str | None] = mapped_column(String(50))
    species_count: Mapped[int] = mapped_column(Integer)
    call_types_count: Mapped[int] = mapped_column(Integer)
    reference_recordings_count: Mapped[int] = mapped_column(Integer)
    patterns_count: Mapped[int] = mapped_column(Integer)
    embeddings_count: Mapped[int] = mapped_column(Integer)
    index_size_bytes: Mapped[int] = mapped_column(Integer)
    changes_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    creator: Mapped["User"] = relationship()

    __table_args__ = (
        Index("ix_library_version_created", "created_at"),
    )