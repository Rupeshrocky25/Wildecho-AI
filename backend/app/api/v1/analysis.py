import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.analysis_service import AnalysisService
from app.schemas.audio_segment import (
    AudioSegmentResponse, AcousticPatternResponse, AcousticPatternDetailResponse,
    SimilarityMatchResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/recordings/{recording_id}/segments", response_model=List[AudioSegmentResponse])
async def get_recording_segments(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get all audio segments for a recording."""
    from app.models.audio_segment import AudioSegment
    from sqlalchemy import select

    result = await session.execute(
        select(AudioSegment).where(AudioSegment.recording_id == recording_id)
        .order_by(AudioSegment.start_time_seconds)
    )
    return result.scalars().all()


@router.get("/segments/{segment_id}", response_model=AudioSegmentResponse)
async def get_audio_segment(
    segment_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get audio segment by ID."""
    from app.models.audio_segment import AudioSegment
    from sqlalchemy import select

    result = await session.execute(
        select(AudioSegment).where(AudioSegment.id == segment_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Audio segment not found")
    return segment


@router.get("/segments/{segment_id}/audio")
async def get_segment_audio(
    segment_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get audio file for a segment."""
    import os
    from fastapi.responses import FileResponse
    from app.models.audio_segment import AudioSegment
    from sqlalchemy import select

    result = await session.execute(
        select(AudioSegment).where(AudioSegment.id == segment_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Audio segment not found")

    if not os.path.exists(segment.file_path):
        raise HTTPException(status_code=404, detail="Audio file not found")

    return FileResponse(
        segment.file_path,
        media_type="audio/wav",
        filename=f"{segment.segment_id}.wav",
    )


@router.get("/segments/{segment_id}/spectrogram")
async def get_segment_spectrogram(
    segment_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get spectrogram data for a segment."""
    from app.models.audio_segment import AudioSegment
    from sqlalchemy import select

    result = await session.execute(
        select(AudioSegment).where(AudioSegment.id == segment_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Audio segment not found")

    if segment.mel_spectrogram_path and os.path.exists(segment.mel_spectrogram_path):
        from fastapi.responses import FileResponse
        return FileResponse(
            segment.mel_spectrogram_path,
            media_type="image/png",
        )

    # Generate on the fly
    from app.audio.processor import AudioProcessor
    from app.audio.spectrogram import SpectrogramGenerator

    processor = AudioProcessor()
    spec_gen = SpectrogramGenerator()

    y, sr = await processor.load_audio(segment.file_path)
    spec_data = spec_gen.generate_spectrogram_data(y, sr)
    return spec_data


@router.get("/segments/{segment_id}/waveform")
async def get_segment_waveform(
    segment_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get waveform data for a segment."""
    from app.models.audio_segment import AudioSegment
    from sqlalchemy import select

    result = await session.execute(
        select(AudioSegment).where(AudioSegment.id == segment_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Audio segment not found")

    from app.audio.processor import AudioProcessor
    from app.audio.spectrogram import SpectrogramGenerator

    processor = AudioProcessor()
    spec_gen = SpectrogramGenerator()

    y, sr = await processor.load_audio(segment.file_path)
    waveform_data = spec_gen.generate_waveform_data(y, sr)
    return waveform_data


@router.post("/segments/{segment_id}/analyze")
async def analyze_segment(
    segment_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Run recognition analysis on a segment."""
    service = AnalysisService(session)
    results = await service.analyze_audio_segment(segment_id)
    return results


# Pattern endpoints
@router.get("/recordings/{recording_id}/patterns", response_model=List[AcousticPatternResponse])
async def get_recording_patterns(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get discovered patterns for a recording."""
    from app.models.audio_segment import AcousticPattern, AudioSegment, PatternOccurrence
    from sqlalchemy import select

    # Get patterns through segments
    result = await session.execute(
        select(AcousticPattern)
        .join(PatternOccurrence, AcousticPattern.id == PatternOccurrence.pattern_id)
        .join(AudioSegment, PatternOccurrence.audio_segment_id == AudioSegment.id)
        .where(AudioSegment.recording_id == recording_id)
        .distinct()
    )
    return result.scalars().all()


@router.get("/patterns/{pattern_id}", response_model=AcousticPatternDetailResponse)
async def get_pattern(
    pattern_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get pattern folder by ID with all audio occurrences and original recording names."""
    from app.models.audio_segment import AcousticPattern, AudioSegment, PatternOccurrence
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    result = await session.execute(
        select(AcousticPattern)
        .options(
            selectinload(AcousticPattern.occurrences)
            .selectinload(PatternOccurrence.audio_segment)
            .selectinload(AudioSegment.recording),
            selectinload(AcousticPattern.representative_segment).selectinload(AudioSegment.recording),
            selectinload(AcousticPattern.candidate_species),
            selectinload(AcousticPattern.candidate_call_type),
            selectinload(AcousticPattern.verified_species),
            selectinload(AcousticPattern.verified_call_type),
        )
        .where(AcousticPattern.id == pattern_id)
    )
    pattern = result.scalar_one_or_none()
    if not pattern:
        raise HTTPException(status_code=404, detail="Pattern not found")
    # Attach original recording filename for folder file view without extra queries
    for occ in pattern.occurrences:
        seg = occ.audio_segment
        if seg is not None:
            setattr(seg, "recording_filename", seg.recording.original_filename if seg.recording else None)
    if pattern.representative_segment is not None:
        rep = pattern.representative_segment
        setattr(rep, "recording_filename", rep.recording.original_filename if rep.recording else None)
    return pattern


@router.get("/segments/{segment_id}/similar", response_model=List[SimilarityMatchResponse])
async def find_similar_sounds(
    segment_id: int,
    k: int = Query(10, ge=1, le=50),
    threshold: float = Query(0.7, ge=0.0, le=1.0),
    session: AsyncSession = Depends(get_session),
):
    """Find similar sounds in the library."""
    from app.models.audio_segment import AudioSegment
    from sqlalchemy import select

    result = await session.execute(
        select(AudioSegment).where(AudioSegment.id == segment_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Audio segment not found")

    if not segment.embedding:
        raise HTTPException(status_code=400, detail="Segment has no embedding")

    service = AnalysisService(session)
    matches = service.recognition.find_similar_patterns(segment.embedding, k=k)
    # Filter by threshold
    return [m for m in matches if m.get("similarity_score", 0) >= threshold]


@router.get("/recordings/{recording_id}/chunks")
async def get_recording_chunks(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get streaming chunk coverage and resumable status for a recording."""
    from app.models.recording import RecordingChunk
    from sqlalchemy import select

    result = await session.execute(
        select(RecordingChunk)
        .where(RecordingChunk.recording_id == recording_id)
        .order_by(RecordingChunk.chunk_index)
    )
    chunks = result.scalars().all()
    return [
        {
            "chunk_id": c.chunk_id,
            "recording_id": c.recording_id,
            "chunk_index": c.chunk_index,
            "start_time_seconds": c.start_time_seconds,
            "end_time_seconds": c.end_time_seconds,
            "duration_seconds": c.duration_seconds,
            "status": c.status,
            "rms_db": c.rms_db,
            "peak_db": c.peak_db,
            "noise_floor_db": c.noise_floor_db,
            "clipping_count": c.clipping_count,
            "events_detected": c.events_detected,
        }
        for c in chunks
    ]


@router.get("/recordings/{recording_id}/silence")
async def get_recording_silence(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get adaptive silence and empty-audio intervals for a recording."""
    from app.models.recording import SilenceInterval
    from sqlalchemy import select

    result = await session.execute(
        select(SilenceInterval)
        .where(SilenceInterval.recording_id == recording_id)
        .order_by(SilenceInterval.interval_index)
    )
    intervals = result.scalars().all()
    return [
        {
            "interval_index": iv.interval_index,
            "start_time_seconds": iv.start_time_seconds,
            "end_time_seconds": iv.end_time_seconds,
            "duration_seconds": iv.duration_seconds,
            "mean_db": iv.mean_db,
            "peak_db": iv.peak_db,
            "interval_type": iv.interval_type,
        }
        for iv in intervals
    ]


@router.get("/recordings/{recording_id}/timeline")
async def get_recording_timeline(
    recording_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get complete timeline coverage, silence boundaries, audio quality, and preprocessing config."""
    from app.models.recording import Recording, SilenceInterval
    from sqlalchemy import select

    rec = (await session.execute(select(Recording).where(Recording.id == recording_id))).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found")

    sil_res = await session.execute(
        select(SilenceInterval)
        .where(SilenceInterval.recording_id == recording_id)
        .order_by(SilenceInterval.interval_index)
    )
    silence = sil_res.scalars().all()
    meta = rec.extra_metadata or {}
    return {
        "recording_id": rec.id,
        "original_filename": rec.original_filename,
        "duration_seconds": rec.duration_seconds,
        "status": rec.status,
        "timeline": meta.get("timeline", {}),
        "audio_quality": meta.get("audio_quality", {}),
        "preprocessing_config": meta.get("preprocessing_config", {}),
        "silence_intervals": [
            {
                "interval_index": iv.interval_index,
                "start_time_seconds": iv.start_time_seconds,
                "end_time_seconds": iv.end_time_seconds,
                "duration_seconds": iv.duration_seconds,
                "mean_db": iv.mean_db,
                "peak_db": iv.peak_db,
                "interval_type": iv.interval_type,
            }
            for iv in silence
        ],
    }