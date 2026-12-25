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


class UnknownEventStatus(str, enum.Enum):
    NEW = "new"
    UNDER_REVIEW = "under_review"
    IDENTIFIED = "identified"
    LINKED_TO_SPECIES = "linked_to_species"
    NEW_CANDIDATE_SPECIES = "new_candidate_species"
    NEW_CALL_TYPE = "new_call_type"
    NON_TARGET_AUDIO = "non_target_audio"
    UNCERTAIN = "uncertain"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class UnknownEvent(Base):
    __tablename__ = "unknown_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    microphone_id: Mapped[int] = mapped_column(ForeignKey("microphones.id"), nullable=False)
    zone_id: Mapped[int] = mapped_column(ForeignKey("forest_zones.id"), nullable=False)
    audio_segment_id: Mapped[int] = mapped_column(ForeignKey("audio_segments.id"), nullable=False)
    detection_id: Mapped[int | None] = mapped_column(ForeignKey("detections.id"))
    detected_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    duration_seconds: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    top_matches: Mapped[list[dict]] = mapped_column(JSON, default=list)
    status: Mapped[UnknownEventStatus] = mapped_column(
        Enum(UnknownEventStatus), default=UnknownEventStatus.NEW, nullable=False
    )
    assigned_species_id: Mapped[int | None] = mapped_column(ForeignKey("species.id"))
    assigned_call_type_id: Mapped[int | None] = mapped_column(ForeignKey("call_types.id"))
    candidate_species_name: Mapped[str | None] = mapped_column(String(255))
    candidate_call_type_name: Mapped[str | None] = mapped_column(String(255))
    review_notes: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    microphone: Mapped["Microphone"] = relationship(back_populates="unknown_events")
    zone: Mapped["ForestZone"] = relationship()
    audio_segment: Mapped["AudioSegment"] = relationship()
    detection: Mapped["Detection"] = relationship()
    assigned_species: Mapped["Species"] = relationship(foreign_keys=[assigned_species_id])
    assigned_call_type: Mapped["CallType"] = relationship(foreign_keys=[assigned_call_type_id])
    reviewer: Mapped["User"] = relationship(foreign_keys=[reviewed_by])
    identifications: Mapped[list["ResearcherIdentification"]] = relationship(
        back_populates="unknown_event"
    )

    __table_args__ = (
        Index("ix_unknown_event_status", "status"),
        Index("ix_unknown_event_microphone_time", "microphone_id", "detected_at"),
        Index("ix_unknown_event_zone_time", "zone_id", "detected_at"),
    )


class ResearcherIdentification(Base):
    __tablename__ = "researcher_identifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    identification_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    unknown_event_id: Mapped[int] = mapped_column(ForeignKey("unknown_events.id"), nullable=False)
    researcher_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    identified_species_id: Mapped[int | None] = mapped_column(ForeignKey("species.id"))
    identified_call_type_id: Mapped[int | None] = mapped_column(ForeignKey("call_types.id"))
    new_species_proposed: Mapped[bool] = mapped_column(default=False)
    proposed_common_name: Mapped[str | None] = mapped_column(String(255))
    proposed_scientific_name: Mapped[str | None] = mapped_column(String(255))
    proposed_call_type_name: Mapped[str | None] = mapped_column(String(255))
    confidence_level: Mapped[str] = mapped_column(String(50))  # certain, probable, possible, uncertain
    notes: Mapped[str | None] = mapped_column(Text)
    supporting_evidence: Mapped[list[dict]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(50), default="submitted")  # submitted, reviewed, accepted, rejected
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    review_decision: Mapped[str | None] = mapped_column(String(50))
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    unknown_event: Mapped["UnknownEvent"] = relationship(back_populates="identifications")
    researcher: Mapped["User"] = relationship(back_populates="identifications", foreign_keys=[researcher_id])
    identified_species: Mapped["Species"] = relationship(foreign_keys=[identified_species_id])
    identified_call_type: Mapped["CallType"] = relationship(foreign_keys=[identified_call_type_id])
    reviewer: Mapped["User"] = relationship(foreign_keys=[reviewed_by])

    __table_args__ = (
        Index("ix_researcher_identification_event", "unknown_event_id"),
        Index("ix_researcher_identification_researcher", "researcher_id"),
    )