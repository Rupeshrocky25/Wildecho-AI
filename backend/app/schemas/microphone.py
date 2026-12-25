from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from app.models.microphone import ConnectionStatus, StreamStatus


class DeviceBase(BaseModel):
    device_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    device_type: str = Field(default="raspberry_pi", max_length=100)
    firmware_version: Optional[str] = Field(default=None, max_length=50)
    hardware_info: Dict[str, Any] = Field(default_factory=dict)


class DeviceCreate(DeviceBase):
    auth_token: Optional[str] = Field(default=None, max_length=255)


class DeviceResponse(DeviceBase):
    id: int
    is_active: bool
    last_seen: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ForestZoneBase(BaseModel):
    zone_id: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    elevation_meters: Optional[float] = None
    habitat_type: Optional[str] = Field(default=None, max_length=100)
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")


class ForestZoneCreate(ForestZoneBase):
    pass


class ForestZoneResponse(ForestZoneBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MicrophoneBase(BaseModel):
    microphone_id: str = Field(min_length=1, max_length=100)
    device_id: int
    zone_id: int
    name: str = Field(min_length=1, max_length=255)
    channel_number: int = Field(default=0, ge=0)
    sample_rate: int = Field(default=22050, gt=0)
    channel_count: int = Field(default=1, gt=0)
    audio_format: str = Field(default="wav", max_length=50)
    gain_db: float = Field(default=0.0)
    location_metadata: Dict[str, Any] = Field(default_factory=dict)


class MicrophoneCreate(MicrophoneBase):
    pass


class MicrophoneUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    channel_number: Optional[int] = Field(default=None, ge=0)
    sample_rate: Optional[int] = Field(default=None, gt=0)
    channel_count: Optional[int] = Field(default=None, gt=0)
    audio_format: Optional[str] = Field(default=None, max_length=50)
    gain_db: Optional[float] = None
    location_metadata: Optional[Dict[str, Any]] = None
    is_enabled: Optional[bool] = None


class MicrophoneResponse(MicrophoneBase):
    id: int
    connection_status: ConnectionStatus
    stream_status: StreamStatus
    last_heartbeat: Optional[datetime]
    last_audio_received: Optional[datetime]
    total_audio_processed_seconds: float
    total_detections: int
    is_enabled: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MicrophoneStatusResponse(BaseModel):
    microphone_id: str
    device_id: str
    zone_id: str
    name: str
    connection_status: ConnectionStatus
    stream_status: StreamStatus
    last_heartbeat: Optional[datetime]
    last_audio_received: Optional[datetime]
    sample_rate: int
    channel_count: int
    is_enabled: bool