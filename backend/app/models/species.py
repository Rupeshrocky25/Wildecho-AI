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
    UniqueConstraint,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base


class SpeciesStatus(str, enum.Enum):
    CANDIDATE = "candidate"
    VERIFIED = "verified"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class VerificationStatus(str, enum.Enum):
    UNREVIEWED = "unreviewed"
    CANDIDATE_IDENTIFICATION = "candidate_identification"
    RESEARCHER_IDENTIFIED = "researcher_identified"
    EXPERT_VERIFIED = "expert_verified"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class Species(Base):
    __tablename__ = "species"

    id: Mapped[int] = mapped_column(primary_key=True)
    species_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    common_name: Mapped[str] = mapped_column(String(255), nullable=False)
    scientific_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    local_name: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    taxonomy_class: Mapped[str | None] = mapped_column(String(100))
    taxonomy_order: Mapped[str | None] = mapped_column(String(100))
    taxonomy_family: Mapped[str | None] = mapped_column(String(100))
    taxonomy_genus: Mapped[str | None] = mapped_column(String(100))
    conservation_status: Mapped[str | None] = mapped_column(String(50))
    geographic_range: Mapped[str | None] = mapped_column(Text)
    status: Mapped[SpeciesStatus] = mapped_column(
        Enum(SpeciesStatus), default=SpeciesStatus.CANDIDATE, nullable=False
    )
    verification_status: Mapped[VerificationStatus] = mapped_column(
        Enum(VerificationStatus), default=VerificationStatus.UNREVIEWED, nullable=False
    )
    reference_count: Mapped[int] = mapped_column(Integer, default=0)
    detection_count: Mapped[int] = mapped_column(Integer, default=0)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    creator: Mapped["User"] = relationship(foreign_keys=[created_by])
    verifier: Mapped["User"] = relationship(foreign_keys=[verified_by])
    aliases: Mapped[list["SpeciesAlias"]] = relationship(back_populates="species")
    call_types: Mapped[list["CallType"]] = relationship(back_populates="species")
    candidate_patterns: Mapped[list["AcousticPattern"]] = relationship(
        foreign_keys="AcousticPattern.candidate_species_id", back_populates="candidate_species"
    )
    verified_patterns: Mapped[list["AcousticPattern"]] = relationship(
        foreign_keys="AcousticPattern.verified_species_id", back_populates="verified_species"
    )
    detections: Mapped[list["DetectionSpecies"]] = relationship(back_populates="species")

    __table_args__ = (
        Index("ix_species_status_verification", "status", "verification_status"),
    )


class SpeciesAlias(Base):
    __tablename__ = "species_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False)
    alias: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    alias_type: Mapped[str] = mapped_column(String(50), default="common")
    language: Mapped[str] = mapped_column(String(10), default="en")
    is_primary: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    species: Mapped["Species"] = relationship(back_populates="aliases")

    __table_args__ = (
        UniqueConstraint("species_id", "alias", name="uq_species_alias"),
    )


class CallType(Base):
    __tablename__ = "call_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    call_type_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    typical_frequency_range_hz: Mapped[tuple[float, float] | None] = mapped_column(JSON, nullable=True)
    typical_duration_seconds: Mapped[tuple[float, float] | None] = mapped_column(JSON, nullable=True)
    is_primary: Mapped[bool] = mapped_column(default=False)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    species: Mapped["Species"] = relationship(back_populates="call_types")
    reference_recordings: Mapped[list["ReferenceRecording"]] = relationship(back_populates="call_type")
    candidate_patterns: Mapped[list["AcousticPattern"]] = relationship(
        foreign_keys="AcousticPattern.candidate_call_type_id", back_populates="candidate_call_type"
    )
    verified_patterns: Mapped[list["AcousticPattern"]] = relationship(
        foreign_keys="AcousticPattern.verified_call_type_id", back_populates="verified_call_type"
    )

    __table_args__ = (
        UniqueConstraint("species_id", "name", name="uq_species_call_type"),
    )


class ReferenceRecording(Base):
    __tablename__ = "reference_recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    species_id: Mapped[int] = mapped_column(ForeignKey("species.id"), nullable=False)
    call_type_id: Mapped[int] = mapped_column(ForeignKey("call_types.id"), nullable=False)
    audio_segment_id: Mapped[int] = mapped_column(ForeignKey("audio_segments.id"), nullable=False)
    source_recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"))
    quality_score: Mapped[float] = mapped_column(Float, default=1.0)
    snr_db: Mapped[float | None] = mapped_column(Float)
    is_primary_reference: Mapped[bool] = mapped_column(default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    added_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    species: Mapped["Species"] = relationship()
    call_type: Mapped["CallType"] = relationship(back_populates="reference_recordings")
    audio_segment: Mapped["AudioSegment"] = relationship()
    source_recording: Mapped["Recording"] = relationship()
    adder: Mapped["User"] = relationship(foreign_keys=[added_by])
    approver: Mapped["User"] = relationship(foreign_keys=[approved_by])

    __table_args__ = (
        Index("ix_reference_recording_species_calltype", "species_id", "call_type_id"),
    )


class EmbeddingMetadata(Base):
    __tablename__ = "embeddings_metadata"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)  # species, call_type, pattern, segment
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding_vector: Mapped[list[float]] = mapped_column(JSON)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)

    __table_args__ = (
        Index("ix_embedding_entity", "entity_type", "entity_id"),
        Index("ix_embedding_model", "model_name", "model_version"),
    )