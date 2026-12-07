import asyncio
import logging
from celery import shared_task
from app.workers.celery_app import celery_app
from app.database.base import async_session_maker
from app.services.recording_service import RecordingService
from app.services.analysis_service import AnalysisService
from app.services.microphone_service import MicrophoneService
from app.models.recording import ProcessingJobStatus, ProcessingStage
from app.models.microphone import ConnectionStatus, StreamStatus
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


@shared_task(bind=True, name="app.workers.tasks.process_recording_task")
def process_recording_task(self, recording_id: int, job_id: str):
    """Celery task to process a recording."""
    async def _process():
        async with async_session_maker() as session:
            recording_service = RecordingService(session)
            analysis_service = AnalysisService(session)

            # Update job status
            await recording_service.update_job_progress(
                job_id, status=ProcessingJobStatus.RUNNING, stage=ProcessingStage.DECODING
            )

            success = await analysis_service.process_recording(recording_id, job_id)
            return {"success": success, "recording_id": recording_id}

    return asyncio.run(_process())


@shared_task(bind=True, name="app.workers.tasks.train_model_task")
def train_model_task(self, training_job_id: int):
    """Celery task to train a model."""
    async def _train():
        async with async_session_maker() as session:
            from app.services.model_service import ModelService
            model_service = ModelService(session)

            # Update job status
            await model_service.update_training_job(
                training_job_id, status="training", progress=0.0
            )

            # TODO: Implement actual training logic
            # This would involve:
            # 1. Loading dataset
            # 2. Preparing data loaders
            # 3. Training loop
            # 4. Validation
            # 5. Saving model
            # 6. Creating model version

            await model_service.update_training_job(
                training_job_id, status="completed", progress=100.0
            )
            return {"success": True, "job_id": training_job_id}

    return asyncio.run(_train())


@shared_task(name="app.workers.tasks.check_stale_microphones")
def check_stale_microphones():
    """Check for microphones that haven't sent heartbeat."""
    async def _check():
        async with async_session_maker() as session:
            mic_service = MicrophoneService(session)
            stale = await mic_service.check_stale_microphones(timeout_seconds=60)

            for mic in stale:
                await mic_service.mark_microphone_offline(mic.id)
                logger.warning("microphone_marked_offline", microphone_id=mic.microphone_id)

            return {"stale_count": len(stale)}

    return asyncio.run(_check())


@shared_task(name="app.workers.tasks.cleanup_old_jobs")
def cleanup_old_jobs():
    """Clean up old completed/failed jobs."""
    async def _cleanup():
        async with async_session_maker() as session:
            from sqlalchemy import select, delete
            from app.models.recording import ProcessingJob, ProcessingJobStatus
            from datetime import datetime, timedelta

            # Delete jobs older than 30 days that are completed/failed/cancelled
            cutoff = datetime.utcnow() - timedelta(days=30)
            result = await session.execute(
                delete(ProcessingJob).where(
                    ProcessingJob.status.in_([
                        ProcessingJobStatus.COMPLETED,
                        ProcessingJobStatus.FAILED,
                        ProcessingJobStatus.CANCELLED,
                    ]),
                    ProcessingJob.completed_at < cutoff,
                )
            )
            await session.commit()
            return {"deleted_count": result.rowcount}

    return asyncio.run(_cleanup())


@shared_task(name="app.workers.tasks.generate_library_report")
def generate_library_report():
    """Generate periodic library report."""
    async def _report():
        async with async_session_maker() as session:
            from app.services.library_service import LibraryService
            library_service = LibraryService(session)
            stats = await library_service.get_library_stats()
            logger.info("library_report", **stats)
            return stats

    return asyncio.run(_report())