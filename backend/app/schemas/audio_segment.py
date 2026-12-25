from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from app.models.audio_segment import SegmentStatus, PatternStatus


class AudioSegmentResponse(BaseModel):
    id: int
    segment_id: str
    recording_id: int
    channel_index: int
    start_time_seconds: float
    end_time_seconds: float
    duration_seconds: float
    file_path: str
    file_size_bytes: Optional[int]
    sample_rate: int
    rms_level_db: float
    peak_level_db: float
    spectral_centroid: Optional[float]
    spectral_bandwidth: Optional[float]
    spectral_rolloff: Optional[float]
    zero_crossing_rate: Optional[float]
    mfcc_features: Optional[List[Any]]
    mel_spectrogram_path: Optional[str]
    status: SegmentStatus
    embedding: Optional[List[float]]
    embedding_model: Optional[str]
    embedding_version: Optional[str]
    recording_filename: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AcousticPatternResponse(BaseModel):
    id: int
    pattern_id: str
    name: Optional[str]
    description: Optional[str]
    cluster_id: Optional[int]
    representative_segment_id: Optional[int]
    occurrence_count: int
    avg_duration_seconds: float
    avg_spectral_centroid: Optional[float]
    avg_spectral_bandwidth: Optional[float]
    status: PatternStatus
    candidate_species_id: Optional[int]
    candidate_call_type_id: Optional[int]
    verified_species_id: Optional[int]
    verified_call_type_id: Optional[int]
    verified_by: Optional[int]
    verified_at: Optional[datetime]
    human_label: Optional[str] = None
    sound_category: Optional[str] = None
    is_biological: bool = True
    is_unique: bool = False
    parent_pattern_id: Optional[int] = None
    merged_into_pattern_id: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AcousticPatternDetailResponse(AcousticPatternResponse):
    occurrences: List["PatternOccurrenceResponse"] = []
    candidate_species: Optional["SpeciesBasicResponse"] = None
    candidate_call_type: Optional["CallTypeBasicResponse"] = None
    verified_species: Optional["SpeciesBasicResponse"] = None
    verified_call_type: Optional["CallTypeBasicResponse"] = None


class PatternOccurrenceResponse(BaseModel):
    id: int
    pattern_id: int
    audio_segment_id: int
    similarity_score: float
    is_representative: bool
    created_at: datetime
    audio_segment: Optional[AudioSegmentResponse] = None

    class Config:
        from_attributes = True


class SimilarityMatchResponse(BaseModel):
    pattern_id: str
    pattern_name: Optional[str]
    similarity_score: float
    species_id: Optional[int]
    species_name: Optional[str]
    species_scientific_name: Optional[str]
    call_type_id: Optional[int]
    call_type_name: Optional[str]
    reference_recording_id: Optional[str]
    audio_segment_id: str
    segment_start_time: float
    segment_duration: float


class SpeciesBasicResponse(BaseModel):
    id: int
    species_id: str
    common_name: str
    scientific_name: str
    status: str
    verification_status: str

    class Config:
        from_attributes = True


class CallTypeBasicResponse(BaseModel):
    id: int
    call_type_id: str
    name: str

    class Config:
        from_attributes = True


# Resolve forward references
AcousticPatternDetailResponse.model_rebuild()