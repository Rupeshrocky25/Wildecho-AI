from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from app.models.species import SpeciesStatus, VerificationStatus


class SpeciesAliasBase(BaseModel):
    alias: str = Field(min_length=1, max_length=255)
    alias_type: str = Field(default="common", max_length=50)
    language: str = Field(default="en", max_length=10)
    is_primary: bool = False


class SpeciesAliasCreate(SpeciesAliasBase):
    species_id: int


class SpeciesAliasResponse(SpeciesAliasBase):
    id: int
    species_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class SpeciesBase(BaseModel):
    common_name: str = Field(min_length=1, max_length=255)
    scientific_name: str = Field(min_length=1, max_length=255)
    local_name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    taxonomy_class: Optional[str] = Field(default=None, max_length=100)
    taxonomy_order: Optional[str] = Field(default=None, max_length=100)
    taxonomy_family: Optional[str] = Field(default=None, max_length=100)
    taxonomy_genus: Optional[str] = Field(default=None, max_length=100)
    conservation_status: Optional[str] = Field(default=None, max_length=50)
    geographic_range: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")


class SpeciesCreate(SpeciesBase):
    pass


class SpeciesUpdate(BaseModel):
    common_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    scientific_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    local_name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    taxonomy_class: Optional[str] = Field(default=None, max_length=100)
    taxonomy_order: Optional[str] = Field(default=None, max_length=100)
    taxonomy_family: Optional[str] = Field(default=None, max_length=100)
    taxonomy_genus: Optional[str] = Field(default=None, max_length=100)
    conservation_status: Optional[str] = Field(default=None, max_length=50)
    geographic_range: Optional[str] = None
    status: Optional[SpeciesStatus] = None
    verification_status: Optional[VerificationStatus] = None
    metadata: Optional[Dict[str, Any]] = None


class SpeciesResponse(SpeciesBase):
    id: int
    species_id: str
    status: SpeciesStatus
    verification_status: VerificationStatus
    reference_count: int
    detection_count: int
    created_by: int
    verified_by: Optional[int]
    verified_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class SpeciesDetailResponse(SpeciesResponse):
    aliases: List[SpeciesAliasResponse] = []
    call_types: List["CallTypeResponse"] = []


class SpeciesListResponse(BaseModel):
    species: List[SpeciesResponse]
    total: int
    page: int
    page_size: int


class CallTypeBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    typical_frequency_range_hz: Optional[List[float]] = Field(default=None, min_length=2, max_length=2)
    typical_duration_seconds: Optional[List[float]] = Field(default=None, min_length=2, max_length=2)
    is_primary: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")


class CallTypeCreate(CallTypeBase):
    species_id: Optional[int] = None


class CallTypeResponse(CallTypeBase):
    id: int
    call_type_id: str
    species_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ReferenceRecordingBase(BaseModel):
    quality_score: float = Field(default=1.0, ge=0.0, le=1.0)
    snr_db: Optional[float] = None
    is_primary_reference: bool = False
    notes: Optional[str] = None


class ReferenceRecordingCreate(ReferenceRecordingBase):
    species_id: int
    call_type_id: int
    audio_segment_id: int
    source_recording_id: Optional[int] = None


class ReferenceRecordingResponse(ReferenceRecordingBase):
    id: int
    reference_id: str
    species_id: int
    call_type_id: int
    audio_segment_id: int
    source_recording_id: Optional[int]
    added_by: int
    approved_by: Optional[int]
    approved_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Resolve forward references
SpeciesDetailResponse.model_rebuild()