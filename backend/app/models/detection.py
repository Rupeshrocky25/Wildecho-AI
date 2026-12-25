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
    Index,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base


class DetectionStatus(str, enum.Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    UNCERTAIN = "uncertain"


class Detection(Base):
    __tablename__ = "detections"

    id: Mapped[int] = mapped_column(primary_key=True)
    detection_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    microphone_id: Mapped[int] = mapped_column(ForeignKey("microphones.id"), nullable=False)
    zone_id: Mapped[int] = mapped_column(ForeignKey("forest_zones.id"), nullable=False)
    audio_segment_id: Mapped[int | None] = mapped_column(ForeignKey("audio_segments.id"))
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    detection_method: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(50))
    overall_confidence: Mapped[float] = mapped_column(Float)
    status: Mapped[DetectionStatus] = mapped_column(
        Enum(DetectionStatus), default=DetectionStatus.PENDING, nullable=False
    )
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    review_notes: Mapped[str | None] = mapped_column(Text)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    microphone: Mapped["Microphone"] = relationship(back_populates="detections")
    zone: Mapped["ForestZone"] = relationship()
    audio_segment: Mapped["AudioSegment"] = relationship()
    species_detections: Mapped[list["DetectionSpecies"]] = relationship(back_populates="detection")
    reviewer: Mapped["User"] = relationship()

    __table_args__ = (
        Index("ix_detection_microphone_time", "microphone_id", "start_time"),
        Index("ix_detection_zone_time", "zone_id", "start_time"),
        Index("ix_detection_status", "status"),
    )


class DetectionSpecies(Base):
    __tablename__ = "detection_species"

    id: Mapped[int] = mapped_column(primary_key=True)
    detection_id: Mapped[int] = mapped_column(ForeignKey("detections.id"), nullable=False)
    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False)
    call_type_id: Mapped[int | None] = mapped_column(ForeignKey("call_types.id"))
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    similarity_score: Mapped[float | None] = mapped_column(Float)
    is_primary: Mapped[bool] = mapped_column(default=False)
    match_method: Mapped[str] = mapped_column(String(50))  # embedding, classifier, hybrid
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    detection: Mapped["Detection"] = relationship(back_populates="species_detections")
    species: Mapped["Species"] = relationship(back_populates="detections")
    call_type: Mapped["CallType"] = relationship()

    __table_args__ = (
        Index("ix_detection_species_detection", "detection_id"),
        Index("ix_detection_species_species", "species_id"),
    )