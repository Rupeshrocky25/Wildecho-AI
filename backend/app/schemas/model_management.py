from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, AliasChoices
from app.models.model_management import ModelStatus, TrainingJobStatus


class ModelVersionResponse(BaseModel):
    id: int
    version: str
    model_name: str
    model_type: str
    framework: str
    architecture: str
    model_path: str
    config_path: Optional[str]
    labels_path: Optional[str]
    supported_species: List[str]
    supported_call_types: List[str]
    input_sample_rate: int
    input_channels: int
    input_duration_seconds: float
    status: ModelStatus
    is_production: bool
    training_job_id: Optional[int]
    metrics: Dict[str, Any]
    deployed_at: Optional[datetime]
    deprecated_at: Optional[datetime]
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ModelEvaluationResponse(BaseModel):
    id: int
    evaluation_id: str
    model_version_id: int
    dataset_name: str
    dataset_version: str
    num_samples: int
    num_species: int
    overall_accuracy: Optional[float]
    macro_f1: Optional[float]
    weighted_f1: Optional[float]
    per_class_metrics: Dict[str, Any]
    confusion_matrix: Optional[List[List[int]]]
    inference_time_ms: Optional[float]
    evaluation_config: Dict[str, Any]
    evaluated_by: Optional[int]
    evaluated_at: datetime
    notes: Optional[str]

    class Config:
        from_attributes = True


class TrainingDatasetBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    version: str = Field(min_length=1, max_length=50)
    description: Optional[str] = None
    species_list: List[str] = Field(default_factory=list)
    call_types_list: List[str] = Field(default_factory=list)
    train_split: float = Field(default=0.7, ge=0.0, le=1.0)
    val_split: float = Field(default=0.15, ge=0.0, le=1.0)
    test_split: float = Field(default=0.15, ge=0.0, le=1.0)
    split_strategy: str = Field(default="recording_level")
    augmentation_config: Dict[str, Any] = Field(default_factory=dict)


class TrainingDatasetCreate(TrainingDatasetBase):
    pass


class TrainingDatasetResponse(TrainingDatasetBase):
    id: int
    dataset_id: str
    total_samples: int
    total_duration_seconds: float
    class_distribution: Dict[str, Any]
    source_recordings: List[int]
    source_reference_recordings: List[int]
    created_by: int
    approved_by: Optional[int]
    approved_at: Optional[datetime]
    is_active: bool
    metadata: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("extra_metadata", "metadata"), serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TrainingJobBase(BaseModel):
    dataset_id: int
    model_name: str = Field(max_length=100)
    model_type: str = Field(max_length=50)
    base_model_version_id: Optional[int] = None
    total_epochs: int = Field(gt=0)
    learning_rate: float = Field(gt=0)
    batch_size: int = Field(gt=0)
    optimizer: str = Field(max_length=50)
    loss_function: str = Field(max_length=50)
    training_config: Dict[str, Any] = Field(default_factory=dict)


class TrainingJobCreate(TrainingJobBase):
    pass


class TrainingJobResponse(TrainingJobBase):
    id: int
    job_id: str
    status: TrainingJobStatus
    progress_percent: float
    current_epoch: int
    train_metrics: Dict[str, Any]
    val_metrics: Dict[str, Any]
    test_metrics: Dict[str, Any]
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_by: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class LibraryVersionResponse(BaseModel):
    id: int
    version: str
    previous_version: Optional[str]
    species_count: int
    call_types_count: int
    reference_recordings_count: int
    patterns_count: int
    embeddings_count: int
    index_size_bytes: int
    changes_summary: Dict[str, Any]
    created_by: int
    created_at: datetime

    class Config:
        from_attributes = True