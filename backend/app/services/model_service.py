import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.model_management import (
    ModelVersion, ModelEvaluation, TrainingDataset, TrainingJob,
    ModelStatus, TrainingJobStatus
)
from app.core.config import settings

logger = logging.getLogger(__name__)


class ModelService:
    """Service for managing ML models and training."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # Model Version Management
    async def create_model_version(
        self,
        version: str,
        model_name: str,
        model_type: str,
        framework: str,
        architecture: str,
        model_path: str,
        config_path: Optional[str] = None,
        labels_path: Optional[str] = None,
        supported_species: Optional[List[str]] = None,
        supported_call_types: Optional[List[str]] = None,
        input_sample_rate: int = 22050,
        input_channels: int = 1,
        input_duration_seconds: float = 5.0,
        training_job_id: Optional[int] = None,
    ) -> ModelVersion:
        """Register a new model version."""
        model = ModelVersion(
            version=version,
            model_name=model_name,
            model_type=model_type,
            framework=framework,
            architecture=architecture,
            model_path=model_path,
            config_path=config_path,
            labels_path=labels_path,
            supported_species=supported_species or [],
            supported_call_types=supported_call_types or [],
            input_sample_rate=input_sample_rate,
            input_channels=input_channels,
            input_duration_seconds=input_duration_seconds,
            status=ModelStatus.TRAINING,
            training_job_id=training_job_id,
        )
        self.session.add(model)
        await self.session.commit()
        await self.session.refresh(model)
        return model

    async def get_model_version(self, version_id: int) -> Optional[ModelVersion]:
        """Get model version by ID."""
        result = await self.session.execute(
            select(ModelVersion).where(ModelVersion.id == version_id)
        )
        return result.scalar_one_or_none()

    async def get_model_by_version(self, version: str) -> Optional[ModelVersion]:
        """Get model version by version string."""
        result = await self.session.execute(
            select(ModelVersion).where(ModelVersion.version == version)
        )
        return result.scalar_one_or_none()

    async def get_production_model(self) -> Optional[ModelVersion]:
        """Get current production model."""
        result = await self.session.execute(
            select(ModelVersion).where(ModelVersion.is_production == True)
        )
        return result.scalar_one_or_none()

    async def list_model_versions(
        self,
        status: Optional[ModelStatus] = None,
        model_name: Optional[str] = None,
    ) -> List[ModelVersion]:
        """List model versions."""
        query = select(ModelVersion)
        if status:
            query = query.where(ModelVersion.status == status)
        if model_name:
            query = query.where(ModelVersion.model_name == model_name)
        query = query.order_by(ModelVersion.created_at.desc())
        result = await self.session.execute(query)
        return result.scalars().all()

    async def deploy_model(self, version_id: int) -> bool:
        """Deploy a model version to production."""
        # First, deprecate current production model
        await self.session.execute(
            update(ModelVersion)
            .where(ModelVersion.is_production == True)
            .values(is_production=False, status=ModelStatus.DEPRECATED, deprecated_at=datetime.utcnow())
        )

        # Deploy new model
        result = await self.session.execute(
            update(ModelVersion)
            .where(ModelVersion.id == version_id)
            .values(is_production=True, status=ModelStatus.ACTIVE, deployed_at=datetime.utcnow())
        )
        await self.session.commit()
        return result.rowcount > 0

    async def rollback_model(self, version_id: int) -> bool:
        """Rollback to a previous model version."""
        return await self.deploy_model(version_id)

    async def update_model_status(
        self, version_id: int, status: ModelStatus, metrics: Optional[Dict] = None
    ) -> bool:
        """Update model version status."""
        values = {"status": status, "updated_at": datetime.utcnow()}
        if metrics:
            values["metrics"] = metrics
        result = await self.session.execute(
            update(ModelVersion).where(ModelVersion.id == version_id).values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    # Model Evaluation
    async def create_evaluation(
        self,
        model_version_id: int,
        dataset_name: str,
        dataset_version: str,
        num_samples: int,
        num_species: int,
        overall_accuracy: Optional[float] = None,
        macro_f1: Optional[float] = None,
        weighted_f1: Optional[float] = None,
        per_class_metrics: Optional[Dict] = None,
        confusion_matrix: Optional[List[List[int]]] = None,
        inference_time_ms: Optional[float] = None,
        evaluation_config: Optional[Dict] = None,
        evaluated_by: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> ModelEvaluation:
        """Create a model evaluation record."""
        eval = ModelEvaluation(
            evaluation_id=f"eval_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            model_version_id=model_version_id,
            dataset_name=dataset_name,
            dataset_version=dataset_version,
            num_samples=num_samples,
            num_species=num_species,
            overall_accuracy=overall_accuracy,
            macro_f1=macro_f1,
            weighted_f1=weighted_f1,
            per_class_metrics=per_class_metrics or {},
            confusion_matrix=confusion_matrix,
            inference_time_ms=inference_time_ms,
            evaluation_config=evaluation_config or {},
            evaluated_by=evaluated_by,
            notes=notes,
        )
        self.session.add(eval)
        await self.session.commit()
        await self.session.refresh(eval)
        return eval

    async def get_evaluations_for_model(self, model_version_id: int) -> List[ModelEvaluation]:
        """Get all evaluations for a model version."""
        result = await self.session.execute(
            select(ModelEvaluation)
            .where(ModelEvaluation.model_version_id == model_version_id)
            .order_by(ModelEvaluation.evaluated_at.desc())
        )
        return result.scalars().all()

    # Training Dataset
    async def create_dataset(self, data: Dict[str, Any], created_by: int) -> TrainingDataset:
        """Create a training dataset."""
        dataset = TrainingDataset(
            dataset_id=f"ds_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            name=data["name"],
            version=data["version"],
            description=data.get("description"),
            species_list=data.get("species_list", []),
            call_types_list=data.get("call_types_list", []),
            train_split=data.get("train_split", 0.7),
            val_split=data.get("val_split", 0.15),
            test_split=data.get("test_split", 0.15),
            split_strategy=data.get("split_strategy", "recording_level"),
            augmentation_config=data.get("augmentation_config", {}),
            source_recordings=data.get("source_recordings", []),
            source_reference_recordings=data.get("source_reference_recordings", []),
            created_by=created_by,
        )
        self.session.add(dataset)
        await self.session.commit()
        await self.session.refresh(dataset)
        return dataset

    async def get_dataset(self, dataset_id: int) -> Optional[TrainingDataset]:
        """Get dataset by ID."""
        result = await self.session.execute(
            select(TrainingDataset).where(TrainingDataset.id == dataset_id)
        )
        return result.scalar_one_or_none()

    async def list_datasets(self, active_only: bool = False) -> List[TrainingDataset]:
        """List training datasets."""
        query = select(TrainingDataset)
        if active_only:
            query = query.where(TrainingDataset.is_active == True)
        query = query.order_by(TrainingDataset.created_at.desc())
        result = await self.session.execute(query)
        return result.scalars().all()

    async def approve_dataset(self, dataset_id: int, approved_by: int) -> bool:
        """Approve a dataset for training."""
        result = await self.session.execute(
            update(TrainingDataset)
            .where(TrainingDataset.id == dataset_id)
            .values(is_active=True, approved_by=approved_by, approved_at=datetime.utcnow())
        )
        await self.session.commit()
        return result.rowcount > 0

    # Training Jobs
    async def create_training_job(self, data: Dict[str, Any], created_by: int) -> TrainingJob:
        """Create a training job."""
        job = TrainingJob(
            job_id=f"train_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            dataset_id=data["dataset_id"],
            model_name=data["model_name"],
            model_type=data["model_type"],
            base_model_version_id=data.get("base_model_version_id"),
            total_epochs=data.get("total_epochs", 10),
            learning_rate=data.get("learning_rate", 0.001),
            batch_size=data.get("batch_size", 32),
            optimizer=data.get("optimizer", "adam"),
            loss_function=data.get("loss_function", "cross_entropy"),
            training_config=data.get("training_config", {}),
            created_by=created_by,
        )
        self.session.add(job)
        await self.session.commit()
        await self.session.refresh(job)
        return job

    async def get_training_job(self, job_id: int) -> Optional[TrainingJob]:
        """Get training job by ID."""
        result = await self.session.execute(
            select(TrainingJob).where(TrainingJob.id == job_id)
        )
        return result.scalar_one_or_none()

    async def update_training_job(
        self,
        job_id: int,
        status: Optional[TrainingJobStatus] = None,
        progress: Optional[float] = None,
        current_epoch: Optional[int] = None,
        train_metrics: Optional[Dict] = None,
        val_metrics: Optional[Dict] = None,
        test_metrics: Optional[Dict] = None,
        error: Optional[str] = None,
    ) -> bool:
        """Update training job progress."""
        values = {"updated_at": datetime.utcnow()}
        if status:
            values["status"] = status
            if status == TrainingJobStatus.TRAINING:
                values["started_at"] = datetime.utcnow()
            elif status in (TrainingJobStatus.COMPLETED, TrainingJobStatus.FAILED, TrainingJobStatus.CANCELLED):
                values["completed_at"] = datetime.utcnow()
        if progress is not None:
            values["progress_percent"] = progress
        if current_epoch is not None:
            values["current_epoch"] = current_epoch
        if train_metrics:
            values["train_metrics"] = train_metrics
        if val_metrics:
            values["val_metrics"] = val_metrics
        if test_metrics:
            values["test_metrics"] = test_metrics
        if error:
            values["error_message"] = error

        result = await self.session.execute(
            update(TrainingJob).where(TrainingJob.id == job_id).values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def list_training_jobs(self, status: Optional[TrainingJobStatus] = None) -> List[TrainingJob]:
        """List training jobs."""
        query = select(TrainingJob)
        if status:
            query = query.where(TrainingJob.status == status)
        query = query.order_by(TrainingJob.created_at.desc())
        result = await self.session.execute(query)
        return result.scalars().all()

    async def get_model_stats(self) -> Dict[str, Any]:
        """Get model management statistics."""
        total_models = await self.session.scalar(select(func.count(ModelVersion.id)))
        production = await self.session.scalar(
            select(func.count(ModelVersion.id)).where(ModelVersion.is_production == True)
        )
        by_status = {}
        for status in ModelStatus:
            count = await self.session.scalar(
                select(func.count(ModelVersion.id)).where(ModelVersion.status == status)
            )
            by_status[status.value] = count or 0

        total_jobs = await self.session.scalar(select(func.count(TrainingJob.id)))
        active_jobs = await self.session.scalar(
            select(func.count(TrainingJob.id)).where(
                TrainingJob.status.in_([
                    TrainingJobStatus.PREPARING_DATA,
                    TrainingJobStatus.TRAINING,
                    TrainingJobStatus.VALIDATING,
                ])
            )
        )

        return {
            "total_model_versions": total_models or 0,
            "production_models": production or 0,
            "models_by_status": by_status,
            "total_training_jobs": total_jobs or 0,
            "active_training_jobs": active_jobs or 0,
        }