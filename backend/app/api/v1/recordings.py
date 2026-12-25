import os
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.database.base import get_session
from app.services.recording_service import RecordingService
from app.services.analysis_service import AnalysisService
from app.schemas.recording import (
    RecordingResponse, RecordingListResponse,
    ProcessingJobResponse, ProcessingJobStatusResponse,
    RecordingDetailResponse,
)
from app.models.recording import RecordingStatus

logger = logging.getLogger(__name__)

router = APIRouter()


async def _run_process_recording(recording_id: int, job_id: str):
    """Delegate background analysis execution to the centralized BackgroundJobManager."""
    from app.services.job_manager import job_manager
    await job_manager.submit_recording_job(recording_id, job_id=job_id, resume=True)


@router.post("/upload", response_model=RecordingDetailResponse)
async def upload_recording(
    background_tasks: BackgroundTasks,
    microphone_id: Optional[int] = Form(None),
    file: UploadFile = File(...),
    metadata: Optional[str] = Form(None),
    session: AsyncSession = Depends(get_session),
):
    """Upload an audio recording."""
    # Validate file
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    # Check file size
    content = await file.read()
    file_size = len(content)

    max_size = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if file_size > max_size:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max size: {settings.MAX_UPLOAD_SIZE_MB}MB"
        )

    # Parse metadata
    import json
    meta = json.loads(metadata) if metadata else {}

    # Resolve or create default input channel
    from app.models.microphone import Microphone, Device, ForestZone
    from sqlalchemy import select

    mic = None
    if microphone_id:
        mic_res = await session.execute(select(Microphone).where(Microphone.id == microphone_id))
        mic = mic_res.scalar_one_or_none()

    if not mic:
        mic_res = await session.execute(select(Microphone).limit(1))
        mic = mic_res.scalar_one_or_none()
        if not mic:
            zone_res = await session.execute(select(ForestZone).limit(1))
            zone = zone_res.scalar_one_or_none()
            if not zone:
                zone = ForestZone(zone_id="DEFAULT", name="Default Monitoring Zone", is_active=True)
                session.add(zone)
                await session.flush()
            dev_res = await session.execute(select(Device).limit(1))
            dev = dev_res.scalar_one_or_none()
            if not dev:
                dev = Device(device_id="DEV-DEFAULT", name="Default Ingestion Unit", is_active=True)
                session.add(dev)
                await session.flush()
            mic = Microphone(
                microphone_id="MIC-DEFAULT",
                name="Primary Input",
                device_id=dev.id,
                zone_id=zone.id,
                channel_number=0,
                is_enabled=True,
            )
            session.add(mic)
            await session.flush()
        microphone_id = mic.id

    # Create recording
    service = RecordingService(session)
    recording = await service.create_recording(
        microphone_id=microphone_id,
        original_filename=file.filename,
        file_size=file_size,
        file_content=content,
        metadata=meta,
    )

    # Start analysis in centralized persistent background job manager (survives navigation)
    from app.services.job_manager import job_manager
    jobs = recording.processing_jobs if hasattr(recording, "processing_jobs") and recording.processing_jobs else []
    job_id = jobs[0].job_id if jobs else None
    await job_manager.submit_recording_job(recording.id, job_id=job_id, resume=True)

    return recording


@router.get("", response_model=RecordingListResponse)
async def list_recordings(
    microphone_id: Optional[int] = Query(None),
    status: Optional[RecordingStatus] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """List recordings with pagination."""
    service = RecordingService(session)
    result = await service.list_recordings(
        microphone_id=microphone_id,
        status=status,
        page=page,
        page_size=page_size,
    )
    return result


@router.get("/{recording_id}", response_model=RecordingResponse)
async def get_recording(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get recording by ID."""
    service = RecordingService(session)
    recording = await service.get_recording(recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")
    return recording


@router.get("/{recording_id}/audio")
async def get_recording_audio(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get the original audio file."""
    service = RecordingService(session)
    recording = await service.get_recording(recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")

    if not os.path.exists(recording.file_path):
        raise HTTPException(status_code=404, detail="Audio file not found")

    return FileResponse(
        recording.file_path,
        media_type="audio/wav",
        filename=recording.original_filename,
    )


@router.get("/{recording_id}/jobs", response_model=List[ProcessingJobResponse])
async def get_recording_jobs(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get processing jobs for a recording."""
    service = RecordingService(session)
    jobs = await service.get_jobs_for_recording(recording_id)
    return jobs


@router.get("/jobs/all")
async def list_all_jobs(
    limit: int = Query(30, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
):
    """Centralized status snapshot of all active and recent background analysis jobs."""
    from app.services.job_manager import job_manager
    return await job_manager.list_jobs(session, active_only=False, limit=limit)


@router.get("/jobs/active")
async def list_active_jobs(
    limit: int = Query(30, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
):
    """Centralized status snapshot of currently active/paused background analysis jobs."""
    from app.services.job_manager import job_manager
    return await job_manager.list_jobs(session, active_only=True, limit=limit)


@router.get("/jobs/{job_id}", response_model=ProcessingJobResponse)
async def get_job(
    job_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get processing job by ID."""
    service = RecordingService(session)
    job = await service.get_processing_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/jobs/{job_id}/status", response_model=ProcessingJobStatusResponse)
async def get_job_status(
    job_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Get processing job status."""
    service = RecordingService(session)
    job = await service.get_processing_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return ProcessingJobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        current_stage=job.current_stage,
        progress_percent=job.progress_percent,
        stage_progress_percent=job.stage_progress_percent,
        error_message=job.error_message,
    )


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Cancel only the specified processing job without affecting other running jobs."""
    from app.services.job_manager import job_manager
    service = RecordingService(session)
    job = await service.get_processing_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status not in ["pending", "queued", "running", "paused"]:
        raise HTTPException(status_code=400, detail="Job cannot be cancelled")

    await job_manager.cancel_job(job_id)
    return {"success": True, "job_id": job_id, "status": "cancelled"}


@router.post("/jobs/{job_id}/pause")
async def pause_job(
    job_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Pause the specified processing job cleanly at its next chunk checkpoint."""
    from app.services.job_manager import job_manager
    service = RecordingService(session)
    job = await service.get_processing_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    await job_manager.pause_job(job_id)
    return {"success": True, "job_id": job_id, "status": "paused"}


@router.post("/jobs/{job_id}/resume")
async def resume_job(
    job_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Resume a paused or interrupted job from its last completed chunk checkpoint."""
    from app.services.job_manager import job_manager
    res = await job_manager.resume_job(job_id)
    if not res:
        raise HTTPException(status_code=404, detail="Job not found")
    return res


@router.post("/{recording_id}/analyze")
async def start_or_resume_analysis(
    recording_id: int,
    resume: bool = Query(True, description="Resume from last completed chunk if interrupted"),
    session: AsyncSession = Depends(get_session),
):
    """Start or resume offline audio analysis using the centralized job manager (no duplicates)."""
    from app.services.job_manager import job_manager
    service = RecordingService(session)
    recording = await service.get_recording(recording_id)
    if not recording:
        raise HTTPException(status_code=404, detail="Recording not found")

    return await job_manager.submit_recording_job(recording.id, resume=resume)


@router.delete("/{recording_id}")
async def delete_recording(
    recording_id: int,
    delete_file: bool = Query(True),
    session: AsyncSession = Depends(get_session),
):
    """Delete a recording."""
    service = RecordingService(session)
    success = await service.delete_recording(recording_id, delete_file)
    if not success:
        raise HTTPException(status_code=404, detail="Recording not found")
    return {"success": True, "message": "Recording deleted"}


@router.get("/stats/summary")
async def get_recording_stats(
    session: AsyncSession = Depends(get_session),
):
    """Get recording statistics."""
    service = RecordingService(session)
    return await service.get_recording_stats()