from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from app.models.detection import DetectionStatus


class DetectionSpeciesResponse(BaseModel):
    id: int
    detection_id: int
    species_id: int
    species_common_name: Optional[str] = None
    species_scientific_name: Optional[str] = None
    call_type_id: Optional[int] = None
    call_type_name: Optional[str] = None
    confidence: float
    similarity_score: Optional[float] = None
    is_primary: bool
    match_method: str
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")

    class Config:
        from_attributes = True


class DetectionResponse(BaseModel):
    id: int
    detection_id: str
    microphone_id: int
    microphone_name: Optional[str] = None
    zone_id: int
    zone_name: Optional[str] = None
    audio_segment_id: Optional[int] = None
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    detection_method: str
    model_version: Optional[str] = None
    overall_confidence: float
    status: DetectionStatus
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    review_notes: Optional[str] = None
    species_detections: List[DetectionSpeciesResponse] = []
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DetectionListResponse(BaseModel):
    detections: List[DetectionResponse]
    total: int
    page: int
    page_size: int


class DetectionFilterParams(BaseModel):
    species_id: Optional[int] = None
    microphone_id: Optional[int] = None
    zone_id: Optional[int] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    min_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    max_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    status: Optional[DetectionStatus] = None
    detection_method: Optional[str] = None
    model_version: Optional[str] = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=500)