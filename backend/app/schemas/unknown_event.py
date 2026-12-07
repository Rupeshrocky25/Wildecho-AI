from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from app.models.unknown_event import UnknownEventStatus


class ResearcherIdentificationCreate(BaseModel):
    identified_species_id: Optional[int] = None
    identified_call_type_id: Optional[int] = None
    new_species_proposed: bool = False
    proposed_common_name: Optional[str] = Field(default=None, max_length=255)
    proposed_scientific_name: Optional[str] = Field(default=None, max_length=255)
    proposed_call_type_name: Optional[str] = Field(default=None, max_length=255)
    confidence_level: str = Field(pattern="^(certain|probable|possible|uncertain)$")
    notes: Optional[str] = None
    supporting_evidence: List[Dict[str, Any]] = Field(default_factory=list)


class ResearcherIdentificationResponse(BaseModel):
    id: int
    identification_id: str
    unknown_event_id: int
    researcher_id: int
    identified_species_id: Optional[int]
    identified_call_type_id: Optional[int]
    new_species_proposed: bool
    proposed_common_name: Optional[str]
    proposed_scientific_name: Optional[str]
    proposed_call_type_name: Optional[str]
    confidence_level: str
    notes: Optional[str]
    supporting_evidence: List[Dict[str, Any]]
    status: str
    reviewed_by: Optional[int]
    reviewed_at: Optional[datetime]
    review_decision: Optional[str]
    review_notes: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class UnknownEventResponse(BaseModel):
    id: int
    event_id: str
    microphone_id: int
    microphone_name: Optional[str] = None
    zone_id: int
    zone_name: Optional[str] = None
    audio_segment_id: int
    detection_id: Optional[int] = None
    detected_at: datetime
    duration_seconds: float
    confidence: float
    top_matches: List[Dict[str, Any]]
    status: UnknownEventStatus
    assigned_species_id: Optional[int] = None
    assigned_call_type_id: Optional[int] = None
    candidate_species_name: Optional[str] = None
    candidate_call_type_name: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")
    identifications: List[ResearcherIdentificationResponse] = []
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class UnknownEventListResponse(BaseModel):
    events: List[UnknownEventResponse]
    total: int
    page: int
    page_size: int


class UnknownEventIdentificationRequest(BaseModel):
    identification: ResearcherIdentificationCreate
    action: str = Field(pattern="^(identify|create_species|create_call_type|mark_non_target|reject|archive)$")