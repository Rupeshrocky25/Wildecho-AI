from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from app.models.recording import RecordingStatus, ProcessingJobStatus, ProcessingStage


class RecordingBase(BaseModel):
    microphone_id: int
    original_filename: str
    file_size_bytes: int
    duration_seconds: Optional[float] = None
    sample_rate: Optional[int] = None
    channel_count: Optional[int] = None
    bit_depth: Optional[int] = None
    audio_format: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")


class RecordingCreate(RecordingBase):
    pass


class RecordingResponse(RecordingBase):
    id: int
    recording_id: str
    stored_filename: str
    file_path: str
    status: RecordingStatus
    upload_started_at: datetime
    upload_completed_at: Optional[datetime]
    processing_started_at: Optional[datetime]
    processing_completed_at: Optional[datetime]
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class RecordingListResponse(BaseModel):
    recordings: List[RecordingResponse]
    total: int
    page: int
    page_size: int


class ProcessingJobBase(BaseModel):
    recording_id: int
    job_type: str
    max_retries: int = 3


class ProcessingJobCreate(ProcessingJobBase):
    pass


class ProcessingJobResponse(ProcessingJobBase):
    id: int
    job_id: str
    status: ProcessingJobStatus
    current_stage: Optional[ProcessingStage] = None
    progress_percent: float
    stage_progress_percent: float
    total_stages: int
    completed_stages: int
    error_message: Optional[str]
    error_details: Dict[str, Any]
    retry_count: int
    celery_task_id: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProcessingJobStatusResponse(BaseModel):
    job_id: str
    status: ProcessingJobStatus
    current_stage: Optional[ProcessingStage] = None
    progress_percent: float
    stage_progress_percent: float
    error_message: Optional[str] = None
    estimated_time_remaining: Optional[float] = None


class RecordingDetailResponse(RecordingResponse):
    processing_jobs: List[ProcessingJobResponse] = []