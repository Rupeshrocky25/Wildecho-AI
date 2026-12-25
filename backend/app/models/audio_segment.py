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


class SegmentStatus(str, enum.Enum):
    EXTRACTED = "extracted"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    CLUSTERED = "clustered"
    MATCHED = "matched"
    UNKNOWN = "unknown"
    ARCHIVED = "archived"


class PatternStatus(str, enum.Enum):
    DISCOVERED = "discovered"
    CLUSTERED = "clustered"
    MATCHED_TO_SPECIES = "matched_to_species"
    CANDIDATE_SPECIES = "candidate_species"
    VERIFIED = "verified"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class AudioSegment(Base):
    __tablename__ = "audio_segments"

    id: Mapped[int] = mapped_column(primary_key=True)
    segment_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), nullable=False)
    channel_index: Mapped[int] = mapped_column(Integer, default=0)
    start_time_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_time_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer)
    sample_rate: Mapped[int] = mapped_column(Integer)
    rms_level_db: Mapped[float] = mapped_column(Float)
    peak_level_db: Mapped[float] = mapped_column(Float)
    spectral_centroid: Mapped[float | None] = mapped_column(Float)
    spectral_bandwidth: Mapped[float | None] = mapped_column(Float)
    spectral_rolloff: Mapped[float | None] = mapped_column(Float)
    zero_crossing_rate: Mapped[float | None] = mapped_column(Float)
    mfcc_features: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    mel_spectrogram_path: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[SegmentStatus] = mapped_column(
        Enum(SegmentStatus), default=SegmentStatus.EXTRACTED, nullable=False
    )
    embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    embedding_version: Mapped[str | None] = mapped_column(String(50))
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    recording: Mapped["Recording"] = relationship(back_populates="audio_segments")
    pattern_occurrences: Mapped[list["PatternOccurrence"]] = relationship(
        back_populates="audio_segment"
    )

    __table_args__ = (
        Index("ix_audio_segment_recording_time", "recording_id", "start_time_seconds"),
        Index("ix_audio_segment_status", "status"),
    )


class AcousticPattern(Base):
    __tablename__ = "acoustic_patterns"

    id: Mapped[int] = mapped_column(primary_key=True)
    pattern_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    cluster_id: Mapped[int | None] = mapped_column(Integer)
    representative_segment_id: Mapped[int | None] = mapped_column(
        ForeignKey("audio_segments.id")
    )
    occurrence_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_duration_seconds: Mapped[float] = mapped_column(Float)
    avg_spectral_centroid: Mapped[float | None] = mapped_column(Float)
    avg_spectral_bandwidth: Mapped[float | None] = mapped_column(Float)
    centroid_embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[PatternStatus] = mapped_column(
        Enum(PatternStatus), default=PatternStatus.DISCOVERED, nullable=False
    )
    candidate_species_id: Mapped[int | None] = mapped_column(
        ForeignKey("species.id"), nullable=True
    )
    candidate_call_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("call_types.id"), nullable=True
    )
    verified_species_id: Mapped[int | None] = mapped_column(
        ForeignKey("species.id"), nullable=True
    )
    verified_call_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("call_types.id"), nullable=True
    )
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime)
    verification_notes: Mapped[str | None] = mapped_column(Text)
    human_label: Mapped[str | None] = mapped_column(String(255))
    sound_category: Mapped[str | None] = mapped_column(String(100))
    is_biological: Mapped[bool] = mapped_column(Boolean, default=True)
    is_unique: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_pattern_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    merged_into_pattern_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    representative_segment: Mapped["AudioSegment"] = relationship()
    occurrences: Mapped[list["PatternOccurrence"]] = relationship(back_populates="pattern")
    candidate_species: Mapped["Species"] = relationship(
        foreign_keys=[candidate_species_id], back_populates="candidate_patterns"
    )
    candidate_call_type: Mapped["CallType"] = relationship(
        foreign_keys=[candidate_call_type_id], back_populates="candidate_patterns"
    )
    verified_species: Mapped["Species"] = relationship(
        foreign_keys=[verified_species_id], back_populates="verified_patterns"
    )
    verified_call_type: Mapped["CallType"] = relationship(
        foreign_keys=[verified_call_type_id], back_populates="verified_patterns"
    )
    verifier: Mapped["User"] = relationship()

    __table_args__ = (
        Index("ix_acoustic_pattern_status", "status"),
        Index("ix_acoustic_pattern_cluster", "cluster_id"),
        Index("ix_acoustic_pattern_candidate_species", "candidate_species_id"),
    )


class PatternOccurrence(Base):
    __tablename__ = "pattern_occurrences"

    id: Mapped[int] = mapped_column(primary_key=True)
    pattern_id: Mapped[int] = mapped_column(ForeignKey("acoustic_patterns.id"), nullable=False)
    audio_segment_id: Mapped[int] = mapped_column(ForeignKey("audio_segments.id"), nullable=False)
    similarity_score: Mapped[float] = mapped_column(Float)
    is_representative: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    pattern: Mapped["AcousticPattern"] = relationship(back_populates="occurrences")
    audio_segment: Mapped["AudioSegment"] = relationship(back_populates="pattern_occurrences")

    __table_args__ = (
        UniqueConstraint("pattern_id", "audio_segment_id", name="uq_pattern_occurrence"),
        Index("ix_pattern_occurrence_segment", "audio_segment_id"),
    )