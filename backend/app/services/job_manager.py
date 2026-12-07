import asyncio
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, List, Optional, Set
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.recording import (
    Recording,
    RecordingChunk,
    ProcessingJob,
    ProcessingJobStatus,
    ProcessingStage,
)

logger = logging.getLogger(__name__)


class BackgroundJobManager:
    """
    Centralized, persistent background job manager for WildEcho AI.
    - Completely decoupled from HTTP requests and frontend dashboard views.
    - Enforces separate concurrency limits so live audio is never starved by long batch jobs.
    - Prevents duplicate jobs for the same recording.
    - Supports per-job pause, resume (from chunk checkpoints), and cancel without affecting other jobs.
    - Recovers interrupted jobs on application startup.
    """

    def __init__(self, max_concurrent_batch_jobs: int = 2):
        self._max_concurrent = max_concurrent_batch_jobs
        self._semaphore = asyncio.Semaphore(max_concurrent_batch_jobs)
        self._tasks: Dict[str, asyncio.Task] = {}
        self._cancelled: Set[str] = set()
        self._paused: Set[str] = set()
        self._ws_manager = None

    def set_ws_manager(self, ws_manager) -> None:
        self._ws_manager = ws_manager

    def is_cancelled(self, job_id: str) -> bool:
        return job_id in self._cancelled

    def is_paused(self, job_id: str) -> bool:
        return job_id in self._paused

    async def _broadcast_job_update(self, job_id: str, status: str, progress: float = 0.0, stage: Optional[str] = None):
        if self._ws_manager is None:
            return
        try:
            await self._ws_manager.broadcast_to_channel(
                "jobs",
                {
                    "type": "job_progress",
                    "job_id": job_id,
                    "status": status,
                    "progress_percent": progress,
                    "current_stage": stage,
                    "timestamp": datetime.utcnow().isoformat(),
                },
            )
        except Exception:
            pass

    async def submit_recording_job(
        self,
        recording_id: int,
        job_id: Optional[str] = None,
        resume: bool = True,
    ) -> Dict[str, Any]:
        """Submit or reuse an active background analysis job for a recording."""
        from app.database.base import async_session_maker

        async with async_session_maker() as session:
            # Check if an active job already exists for this recording (prevent duplicates)
            existing_res = await session.execute(
                select(ProcessingJob)
                .where(
                    ProcessingJob.recording_id == recording_id,
                    ProcessingJob.status.in_([
                        ProcessingJobStatus.PENDING,
                        ProcessingJobStatus.QUEUED,
                        ProcessingJobStatus.RUNNING,
                    ]),
                )
                .order_by(ProcessingJob.created_at.desc())
                .limit(1)
            )
            existing = existing_res.scalar_one_or_none()
            if existing and existing.job_id in self._tasks and not self._tasks[existing.job_id].done():
                return {
                    "job_id": existing.job_id,
                    "recording_id": recording_id,
                    "status": existing.status.value,
                    "reused": True,
                }

            # Resolve or create ProcessingJob row
            job = None
            if job_id:
                job = (await session.execute(
                    select(ProcessingJob).where(ProcessingJob.job_id == job_id)
                )).scalar_one_or_none()
            if not job and existing:
                job = existing
            if not job:
                job = ProcessingJob(
                    job_id=job_id or f"job_{uuid.uuid4().hex[:12]}",
                    recording_id=recording_id,
                    job_type="full_analysis",
                    status=ProcessingJobStatus.QUEUED,
                    total_stages=8,
                )
                session.add(job)
            else:
                job.status = ProcessingJobStatus.QUEUED
                job.error_message = None

            await session.commit()
            resolved_job_id = job.job_id

        self._cancelled.discard(resolved_job_id)
        self._paused.discard(resolved_job_id)

        # Spawn independent background task
        task = asyncio.create_task(
            self._run_job_wrapper(recording_id, resolved_job_id, resume=resume),
            name=f"wildecho_job_{resolved_job_id}",
        )
        self._tasks[resolved_job_id] = task
        await self._broadcast_job_update(resolved_job_id, "queued", 0.0, "upload")
        return {
            "job_id": resolved_job_id,
            "recording_id": recording_id,
            "status": "queued",
            "reused": False,
        }

    async def _run_job_wrapper(self, recording_id: int, job_id: str, resume: bool = True) -> None:
        from app.database.base import async_session_maker
        from app.services.analysis_service import AnalysisService

        try:
            async with self._semaphore:
                if self.is_cancelled(job_id):
                    await self._set_job_status(job_id, ProcessingJobStatus.CANCELLED)
                    return
                if self.is_paused(job_id):
                    await self._set_job_status(job_id, ProcessingJobStatus.PAUSED)
                    return

                async with async_session_maker() as bg_session:
                    analysis_service = AnalysisService(bg_session)
                    await analysis_service.process_recording(
                        recording_id,
                        job_id,
                        resume=resume,
                        cancel_check=lambda: self.is_cancelled(job_id),
                        pause_check=lambda: self.is_paused(job_id),
                    )
        except asyncio.CancelledError:
            logger.info(f"Background job {job_id} was cancelled")
            await self._set_job_status(job_id, ProcessingJobStatus.CANCELLED)
        except Exception as e:
            logger.error(f"Unhandled error in background job {job_id}: {e}", exc_info=True)
            await self._set_job_status(job_id, ProcessingJobStatus.FAILED, error=str(e))
        finally:
            self._tasks.pop(job_id, None)

    async def _set_job_status(
        self, job_id: str, status: ProcessingJobStatus, error: Optional[str] = None
    ) -> None:
        from app.database.base import async_session_maker

        async with async_session_maker() as session:
            values: Dict[str, Any] = {"status": status, "updated_at": datetime.utcnow()}
            if status in (ProcessingJobStatus.COMPLETED, ProcessingJobStatus.FAILED, ProcessingJobStatus.CANCELLED):
                values["completed_at"] = datetime.utcnow()
            if error:
                values["error_message"] = error
            await session.execute(
                update(ProcessingJob).where(ProcessingJob.job_id == job_id).values(**values)
            )
            await session.commit()
        await self._broadcast_job_update(job_id, status.value)

    async def cancel_job(self, job_id: str) -> bool:
        """Cancel only the specified job without affecting any other running job."""
        self._cancelled.add(job_id)
        self._paused.discard(job_id)
        task = self._tasks.get(job_id)
        if task and not task.done():
            task.cancel()
        await self._set_job_status(job_id, ProcessingJobStatus.CANCELLED)
        return True

    async def pause_job(self, job_id: str) -> bool:
        """Request cooperative pause at the next chunk checkpoint."""
        self._paused.add(job_id)
        await self._set_job_status(job_id, ProcessingJobStatus.PAUSED)
        return True

    async def resume_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Resume a paused or interrupted job from its last completed chunk checkpoint."""
        from app.database.base import async_session_maker

        async with async_session_maker() as session:
            job = (await session.execute(
                select(ProcessingJob).where(ProcessingJob.job_id == job_id)
            )).scalar_one_or_none()
            if not job:
                return None
            rec_id = job.recording_id

        self._paused.discard(job_id)
        self._cancelled.discard(job_id)
        return await self.submit_recording_job(rec_id, job_id=job_id, resume=True)

    async def recover_interrupted_jobs(self) -> int:
        """Automatically resume jobs left RUNNING/QUEUED/PENDING after an unexpected shutdown."""
        from app.database.base import async_session_maker

        recovered = 0
        async with async_session_maker() as session:
            res = await session.execute(
                select(ProcessingJob).where(
                    ProcessingJob.status.in_([
                        ProcessingJobStatus.RUNNING,
                        ProcessingJobStatus.QUEUED,
                    ])
                )
            )
            jobs = res.scalars().all()
            targets = [(j.recording_id, j.job_id) for j in jobs]

        for rec_id, jid in targets:
            if jid not in self._tasks:
                logger.info(f"Recovering interrupted background job {jid} for recording {rec_id}")
                await self.submit_recording_job(rec_id, job_id=jid, resume=True)
                recovered += 1
        return recovered

    async def list_jobs(self, session: AsyncSession, active_only: bool = False, limit: int = 30) -> List[Dict[str, Any]]:
        """Return centralized status snapshot of jobs across all dashboards."""
        query = select(ProcessingJob, Recording.original_filename, Recording.duration_seconds).join(
            Recording, Recording.id == ProcessingJob.recording_id
        )
        if active_only:
            query = query.where(
                ProcessingJob.status.in_([
                    ProcessingJobStatus.PENDING,
                    ProcessingJobStatus.QUEUED,
                    ProcessingJobStatus.RUNNING,
                    ProcessingJobStatus.PAUSED,
                ])
            )
        query = query.order_by(ProcessingJob.updated_at.desc()).limit(limit)
        rows = (await session.execute(query)).all()

        out: List[Dict[str, Any]] = []
        for job, filename, duration in rows:
            chunks_done = await session.scalar(
                select(func.count(RecordingChunk.id)).where(
                    RecordingChunk.recording_id == job.recording_id,
                    RecordingChunk.status == "completed",
                )
            ) or 0
            events_total = await session.scalar(
                select(func.coalesce(func.sum(RecordingChunk.events_detected), 0)).where(
                    RecordingChunk.recording_id == job.recording_id
                )
            ) or 0
            out.append({
                "job_id": job.job_id,
                "recording_id": job.recording_id,
                "original_filename": filename,
                "duration_seconds": duration,
                "job_type": job.job_type,
                "status": job.status.value if hasattr(job.status, "value") else str(job.status),
                "current_stage": job.current_stage.value if job.current_stage and hasattr(job.current_stage, "value") else job.current_stage,
                "progress_percent": job.progress_percent or 0.0,
                "completed_stages": job.completed_stages or 0,
                "total_stages": job.total_stages or 8,
                "chunks_completed": int(chunks_done),
                "events_detected": int(events_total),
                "error_message": job.error_message,
                "is_running_locally": job.job_id in self._tasks and not self._tasks[job.job_id].done(),
                "started_at": job.started_at.isoformat() if job.started_at else None,
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
                "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            })
        return out


# Process-wide singleton job manager
job_manager = BackgroundJobManager(max_concurrent_batch_jobs=2)
