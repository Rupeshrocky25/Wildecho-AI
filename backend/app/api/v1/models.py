import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.model_service import ModelService
from app.schemas.model_management import (
    ModelVersionResponse, ModelEvaluationResponse,
    TrainingDatasetCreate, TrainingDatasetResponse,
    TrainingJobCreate, TrainingJobResponse,
    LibraryVersionResponse,
)
from app.models.model_management import ModelStatus, TrainingJobStatus

logger = logging.getLogger(__name__)

router = APIRouter()


# Model Version endpoints
@router.get("", response_model=List[ModelVersionResponse])
async def list_model_versions(
    status: Optional[ModelStatus] = Query(None),
    model_name: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """List model versions."""
    service = ModelService(session)
    return await service.list_model_versions(status, model_name)


@router.get("/production", response_model=ModelVersionResponse)
async def get_production_model(
    session: AsyncSession = Depends(get_session),
):
    """Get current production model."""
    service = ModelService(session)
    model = await service.get_production_model()
    if not model:
        raise HTTPException(status_code=404, detail="No production model deployed")
    return model


@router.get("/{version_id}", response_model=ModelVersionResponse)
async def get_model_version(
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get model version by ID."""
    service = ModelService(session)
    model = await service.get_model_version(version_id)
    if not model:
        raise HTTPException(status_code=404, detail="Model version not found")
    return model


@router.post("/{version_id}/deploy")
async def deploy_model(
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Deploy a model version to production."""
    service = ModelService(session)
    success = await service.deploy_model(version_id)
    if not success:
        raise HTTPException(status_code=404, detail="Model version not found")
    return {"success": True, "message": "Model deployed to production"}


@router.post("/{version_id}/rollback")
async def rollback_model(
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Rollback to a previous model version."""
    service = ModelService(session)
    success = await service.rollback_model(version_id)
    if not success:
        raise HTTPException(status_code=404, detail="Model version not found")
    return {"success": True, "message": "Model rolled back"}


# Model Evaluation endpoints
@router.get("/{version_id}/evaluations", response_model=List[ModelEvaluationResponse])
async def get_model_evaluations(
    version_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get all evaluations for a model version."""
    service = ModelService(session)
    return await service.get_evaluations_for_model(version_id)


# Training Dataset endpoints
@router.post("/datasets", response_model=TrainingDatasetResponse)
async def create_dataset(
    data: TrainingDatasetCreate,
    created_by: int = Query(..., description="User ID creating the dataset"),
    session: AsyncSession = Depends(get_session),
):
    """Create a training dataset."""
    service = ModelService(session)
    return await service.create_dataset(data.model_dump(), created_by)


@router.get("/datasets", response_model=List[TrainingDatasetResponse])
async def list_datasets(
    active_only: bool = Query(False),
    session: AsyncSession = Depends(get_session),
):
    """List training datasets."""
    service = ModelService(session)
    return await service.list_datasets(active_only)


@router.get("/datasets/{dataset_id}", response_model=TrainingDatasetResponse)
async def get_dataset(
    dataset_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get dataset by ID."""
    service = ModelService(session)
    dataset = await service.get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset


@router.post("/datasets/{dataset_id}/approve")
async def approve_dataset(
    dataset_id: int,
    approved_by: int = Query(..., description="User ID approving the dataset"),
    session: AsyncSession = Depends(get_session),
):
    """Approve a dataset for training."""
    service = ModelService(session)
    success = await service.approve_dataset(dataset_id, approved_by)
    if not success:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {"success": True, "message": "Dataset approved"}


# Training Job endpoints
@router.post("/training-jobs", response_model=TrainingJobResponse)
async def create_training_job(
    data: TrainingJobCreate,
    created_by: int = Query(..., description="User ID creating the training job"),
    session: AsyncSession = Depends(get_session),
):
    """Create a training job."""
    service = ModelService(session)
    return await service.create_training_job(data.model_dump(), created_by)


@router.get("/training-jobs", response_model=List[TrainingJobResponse])
async def list_training_jobs(
    status: Optional[TrainingJobStatus] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """List training jobs."""
    service = ModelService(session)
    return await service.list_training_jobs(status)


@router.get("/training-jobs/{job_id}", response_model=TrainingJobResponse)
async def get_training_job(
    job_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get training job by ID."""
    service = ModelService(session)
    job = await service.get_training_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Training job not found")
    return job


@router.get("/stats/summary")
async def get_model_stats(
    session: AsyncSession = Depends(get_session),
):
    """Get model management statistics."""
    service = ModelService(session)
    return await service.get_model_stats()