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


class ConnectionStatus(str, enum.Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    CONNECTING = "connecting"
    RECONNECTING = "reconnecting"
    STREAM_UNAVAILABLE = "stream_unavailable"
    PROCESSING = "processing"
    ERROR = "error"


class StreamStatus(str, enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    BUFFERING = "buffering"
    ERROR = "error"


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    device_type: Mapped[str] = mapped_column(String(100), default="raspberry_pi")
    firmware_version: Mapped[str | None] = mapped_column(String(50))
    hardware_info: Mapped[dict] = mapped_column(JSON, default=dict)
    auth_token: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    microphones: Mapped[list["Microphone"]] = relationship(back_populates="device")


class ForestZone(Base):
    __tablename__ = "forest_zones"

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    elevation_meters: Mapped[float | None] = mapped_column(Float)
    habitat_type: Mapped[str | None] = mapped_column(String(100))
    extra_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    microphones: Mapped[list["Microphone"]] = relationship(back_populates="zone")


class Microphone(Base):
    __tablename__ = "microphones"

    id: Mapped[int] = mapped_column(primary_key=True)
    microphone_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id"), nullable=False)
    zone_id: Mapped[int] = mapped_column(ForeignKey("forest_zones.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    channel_number: Mapped[int] = mapped_column(Integer, default=0)
    sample_rate: Mapped[int] = mapped_column(Integer, default=22050)
    channel_count: Mapped[int] = mapped_column(Integer, default=1)
    audio_format: Mapped[str] = mapped_column(String(50), default="wav")
    gain_db: Mapped[float] = mapped_column(Float, default=0.0)
    location_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    connection_status: Mapped[ConnectionStatus] = mapped_column(
        Enum(ConnectionStatus), default=ConnectionStatus.OFFLINE, nullable=False
    )
    stream_status: Mapped[StreamStatus] = mapped_column(
        Enum(StreamStatus), default=StreamStatus.INACTIVE, nullable=False
    )
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime)
    last_audio_received: Mapped[datetime | None] = mapped_column(DateTime)
    total_audio_processed_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    total_detections: Mapped[int] = mapped_column(Integer, default=0)
    is_enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    device: Mapped["Device"] = relationship(back_populates="microphones")
    zone: Mapped["ForestZone"] = relationship(back_populates="microphones")
    recordings: Mapped[list["Recording"]] = relationship(back_populates="microphone")
    detections: Mapped[list["Detection"]] = relationship(back_populates="microphone")
    unknown_events: Mapped[list["UnknownEvent"]] = relationship(back_populates="microphone")

    __table_args__ = (
        UniqueConstraint("device_id", "channel_number", name="uq_device_channel"),
        Index("ix_microphone_status", "connection_status", "stream_status"),
        Index("ix_microphone_zone_active", "zone_id", "is_enabled"),
    )