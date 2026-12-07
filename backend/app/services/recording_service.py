import os
import uuid
import logging
import aiofiles
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict, Any, BinaryIO
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.recording import Recording, RecordingChannel, ProcessingJob, RecordingStatus, ProcessingJobStatus, ProcessingStage
from app.models.audio_segment import AudioSegment
from app.core.config import settings
from app.audio.processor import AudioProcessor

logger = logging.getLogger(__name__)


class RecordingService:
    """Service for managing audio recordings."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.processor = AudioProcessor()
        self.storage_root = Path(settings.STORAGE_ROOT) / settings.RECORDINGS_PATH

    async def create_recording(
        self,
        microphone_id: int,
        original_filename: str,
        file_size: int,
        file_content: BinaryIO,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Recording:
        """Create a new recording record and save the file."""
        recording_id = f"rec_{uuid.uuid4().hex[:12]}"
        safe_filename = Path(original_filename).name or "audio.wav"
        stored_filename = f"{recording_id}_{safe_filename}"
        file_path = self.storage_root / stored_filename

        self.storage_root.mkdir(parents=True, exist_ok=True)

        # Save file
        async with aiofiles.open(file_path, "wb") as f:
            if hasattr(file_content, "read"):
                content = file_content.read()
                if asyncio.iscoroutine(content):
                    content = await content
            else:
                content = file_content
            await f.write(content)

        # Probe audio info immediately if available
        info = await self.processor.get_audio_info(str(file_path))

        # Create recording record
        recording = Recording(
            recording_id=recording_id,
            microphone_id=microphone_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_path=str(file_path),
            file_size_bytes=file_size,
            duration_seconds=info.get("duration_seconds", 0.0),
            sample_rate=info.get("sample_rate", 22050),
            channel_count=info.get("channels", 1),
            audio_format=info.get("format", "WAV"),
            status=RecordingStatus.UPLOADED,
            upload_completed_at=datetime.utcnow(),
            extra_metadata=metadata or {},
        )

        self.session.add(recording)
        await self.session.flush()

        # Create processing job
        job = ProcessingJob(
            job_id=f"job_{uuid.uuid4().hex[:12]}",
            recording_id=recording.id,
            job_type="full_analysis",
            status=ProcessingJobStatus.PENDING,
            total_stages=8,
        )
        self.session.add(job)

        await self.session.commit()
        return await self.get_recording(recording.id)

    async def get_recording(self, recording_id: int) -> Optional[Recording]:
        """Get recording by ID."""
        result = await self.session.execute(
            select(Recording)
            .options(
                selectinload(Recording.microphone),
                selectinload(Recording.processing_jobs),
                selectinload(Recording.channels),
            )
            .where(Recording.id == recording_id)
        )
        return result.scalar_one_or_none()

    async def get_recording_by_uuid(self, recording_uuid: str) -> Optional[Recording]:
        """Get recording by UUID."""
        result = await self.session.execute(
            select(Recording)
            .options(
                selectinload(Recording.microphone),
                selectinload(Recording.processing_jobs),
                selectinload(Recording.channels),
            )
            .where(Recording.recording_id == recording_uuid)
        )
        return result.scalar_one_or_none()

    async def list_recordings(
        self,
        microphone_id: Optional[int] = None,
        status: Optional[RecordingStatus] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Dict[str, Any]:
        """List recordings with pagination."""
        query = select(Recording).options(selectinload(Recording.microphone))

        if microphone_id:
            query = query.where(Recording.microphone_id == microphone_id)
        if status:
            query = query.where(Recording.status == status)

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total = await self.session.scalar(count_query) or 0

        # Paginate
        query = query.order_by(Recording.created_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await self.session.execute(query)
        recordings = result.scalars().all()

        return {
            "recordings": recordings,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    async def update_recording_status(
        self, recording_id: int, status: RecordingStatus, error: Optional[str] = None
    ) -> bool:
        """Update recording status."""
        values = {"status": status, "updated_at": datetime.utcnow()}
        if status == RecordingStatus.PROCESSING:
            values["processing_started_at"] = datetime.utcnow()
        elif status in (RecordingStatus.COMPLETED, RecordingStatus.FAILED):
            values["processing_completed_at"] = datetime.utcnow()
        if error:
            values["error_message"] = error

        result = await self.session.execute(
            update(Recording).where(Recording.id == recording_id).values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def update_recording_audio_info(
        self,
        recording_id: int,
        duration: float,
        sample_rate: int,
        channel_count: int,
        bit_depth: Optional[int] = None,
        audio_format: Optional[str] = None,
    ) -> bool:
        """Update recording with decoded audio info."""
        values: Dict[str, Any] = {
            "duration_seconds": duration,
            "sample_rate": sample_rate,
            "channel_count": channel_count,
            "updated_at": datetime.utcnow(),
        }
        if bit_depth is not None:
            values["bit_depth"] = bit_depth
        if audio_format is not None:
            values["audio_format"] = audio_format

        result = await self.session.execute(
            update(Recording)
            .where(Recording.id == recording_id)
            .values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def create_channel(
        self,
        recording_id: int,
        channel_index: int,
        file_path: str,
        sample_rate: int,
        duration: float,
        rms_db: Optional[float] = None,
        peak_db: Optional[float] = None,
    ) -> RecordingChannel:
        """Create a recording channel record."""
        channel = RecordingChannel(
            recording_id=recording_id,
            channel_index=channel_index,
            file_path=file_path,
            sample_rate=sample_rate,
            duration_seconds=duration,
            rms_level_db=rms_db,
            peak_level_db=peak_db,
        )
        self.session.add(channel)
        await self.session.commit()
        await self.session.refresh(channel)
        return channel

    async def get_processing_job(self, job_id: str) -> Optional[ProcessingJob]:
        """Get processing job by ID."""
        result = await self.session.execute(
            select(ProcessingJob).where(ProcessingJob.job_id == job_id)
        )
        return result.scalar_one_or_none()

    async def update_job_progress(
        self,
        job_id: str,
        status: Optional[ProcessingJobStatus] = None,
        stage: Optional[ProcessingStage] = None,
        progress: Optional[float] = None,
        stage_progress: Optional[float] = None,
        completed_stages: Optional[int] = None,
        error: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> bool:
        """Update processing job progress."""
        values = {"updated_at": datetime.utcnow()}

        if status:
            values["status"] = status
            if status == ProcessingJobStatus.RUNNING:
                values["started_at"] = datetime.utcnow()
            elif status in (ProcessingJobStatus.COMPLETED, ProcessingJobStatus.FAILED, ProcessingJobStatus.CANCELLED):
                values["completed_at"] = datetime.utcnow()
        if stage:
            values["current_stage"] = stage
        if progress is not None:
            values["progress_percent"] = progress
        if stage_progress is not None:
            values["stage_progress_percent"] = stage_progress
        if completed_stages is not None:
            values["completed_stages"] = completed_stages
        if error:
            values["error_message"] = error
            values["error_details"] = {"error": error, "timestamp": datetime.utcnow().isoformat()}
        if task_id:
            values["celery_task_id"] = task_id

        result = await self.session.execute(
            update(ProcessingJob).where(ProcessingJob.job_id == job_id).values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def get_jobs_for_recording(self, recording_id: int) -> List[ProcessingJob]:
        """Get all processing jobs for a recording."""
        result = await self.session.execute(
            select(ProcessingJob).where(ProcessingJob.recording_id == recording_id)
        )
        return result.scalars().all()

    async def delete_recording(self, recording_id: int, delete_file: bool = True) -> bool:
        """Delete a recording, its associated segments/references, and any orphaned empty species."""
        from sqlalchemy import delete as sql_delete
        from app.models.audio_segment import AudioSegment, PatternOccurrence, AcousticPattern
        from app.models.species import ReferenceRecording, Species, CallType

        recording = await self.get_recording(recording_id)
        if not recording:
            return False

        # Find species that have references linked to this recording
        affected_species_ids = set(
            (await self.session.execute(
                select(ReferenceRecording.species_id).where(ReferenceRecording.source_recording_id == recording_id)
            )).scalars().all()
        )

        # Clean up references, segments, occurrences, chunks, silence intervals
        seg_res = await self.session.execute(
            select(AudioSegment.id, AudioSegment.file_path, AudioSegment.mel_spectrogram_path).where(
                AudioSegment.recording_id == recording_id
            )
        )
        seg_rows = seg_res.all()
        seg_ids = [r[0] for r in seg_rows]

        await self.session.execute(
            sql_delete(ReferenceRecording).where(ReferenceRecording.source_recording_id == recording_id)
        )
        if seg_ids:
            await self.session.execute(
                sql_delete(PatternOccurrence).where(PatternOccurrence.audio_segment_id.in_(seg_ids))
            )
            await self.session.execute(
                sql_delete(AcousticPattern).where(AcousticPattern.representative_segment_id.in_(seg_ids))
            )
            await self.session.execute(
                sql_delete(AudioSegment).where(AudioSegment.id.in_(seg_ids))
            )
        await self.session.execute(
            sql_delete(RecordingChannel).where(RecordingChannel.recording_id == recording_id)
        )
        await self.session.execute(
            sql_delete(ProcessingJob).where(ProcessingJob.recording_id == recording_id)
        )

        if delete_file:
            if recording.file_path:
                try:
                    Path(recording.file_path).unlink(missing_ok=True)
                except Exception as e:
                    logger.warning(f"Failed to delete recording file: {e}")
            for _, fp, sp in seg_rows:
                for p in (fp, sp):
                    if p:
                        try:
                            Path(p).unlink(missing_ok=True)
                        except Exception:
                            pass

        await self.session.delete(recording)
        await self.session.flush()

        # Remove orphaned species that no longer have any associated uploaded recording
        for sp_id in affected_species_ids:
            rem_refs = await self.session.scalar(
                select(func.count(ReferenceRecording.id)).where(ReferenceRecording.species_id == sp_id)
            )
            if not rem_refs:
                await self.session.execute(sql_delete(CallType).where(CallType.species_id == sp_id))
                await self.session.execute(sql_delete(Species).where(Species.id == sp_id))
            else:
                await self.session.execute(
                    update(Species).where(Species.id == sp_id).values(reference_count=rem_refs)
                )

        await self.session.commit()
        return True

    async def get_recording_stats(self) -> Dict[str, Any]:
        """Get recording statistics."""
        total = await self.session.scalar(select(func.count(Recording.id)))
        total_size = await self.session.scalar(select(func.sum(Recording.file_size_bytes)))
        total_duration = await self.session.scalar(select(func.sum(Recording.duration_seconds)))

        by_status = {}
        for status in RecordingStatus:
            count = await self.session.scalar(
                select(func.count(Recording.id)).where(Recording.status == status)
            )
            by_status[status.value] = count

        return {
            "total_recordings": total or 0,
            "total_size_bytes": total_size or 0,
            "total_duration_seconds": total_duration or 0,
            "by_status": by_status,
        }