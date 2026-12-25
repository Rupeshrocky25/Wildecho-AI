import logging
from typing import List, Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.library_service import LibraryService
from app.schemas.audio_segment import AcousticPatternResponse

logger = logging.getLogger(__name__)

router = APIRouter()


class LabelReviewRequest(BaseModel):
    clip_id: int = Field(gt=0)
    reviewer_id: int = Field(gt=0)
    action: Literal["confirm", "correct"]
    corrected_label: Optional[str] = Field(default=None, max_length=255)
    reason: Optional[Literal["listened", "incorrect_label", "uncertain"]] = None


@router.post("/patterns/{pattern_id}/label-reviews")
async def save_label_review(
    pattern_id: int,
    request: LabelReviewRequest,
    session: AsyncSession = Depends(get_session),
):
    service = LibraryService(session)
    try:
        return await service.review_label(
            pattern_id, request.clip_id, request.action, request.reviewer_id,
            request.corrected_label, request.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/stats")
async def get_library_stats(
    session: AsyncSession = Depends(get_session),
):
    """Get comprehensive library statistics."""
    service = LibraryService(session)
    return await service.get_library_stats()


@router.get("/species/{species_id}/folders")
async def get_species_folders(
    species_id: int,
    session: AsyncSession = Depends(get_session),
):
    """List transferred Sound Pattern folders and their audio files inside a Species Library entry."""
    from pathlib import Path
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.audio_segment import AcousticPattern, AudioSegment, PatternOccurrence

    result = await session.execute(
        select(AcousticPattern)
        .options(
            selectinload(AcousticPattern.occurrences)
            .selectinload(PatternOccurrence.audio_segment)
            .selectinload(AudioSegment.recording),
        )
        .where(AcousticPattern.verified_species_id == species_id)
        .order_by(AcousticPattern.verified_at.desc(), AcousticPattern.created_at.desc())
    )
    patterns = result.scalars().all()

    folders = []
    for pat in patterns:
        meta = dict(pat.extra_metadata or {})
        transfer = meta.get("transfer_record") or {}
        folder_name = (
            meta.get("folder_name")
            or transfer.get("folder_name")
            or pat.name
            or pat.pattern_id
        )
        files = []
        for idx, occ in enumerate(pat.occurrences):
            seg = occ.audio_segment
            if not seg:
                continue
            clip_name = Path(seg.file_path).name if seg.file_path else f"clip_{idx + 1:03d}.wav"
            files.append({
                "occurrence_id": occ.id,
                "segment_id": seg.id,
                "clip_name": clip_name,
                "recording_id": seg.recording_id,
                "original_filename": seg.recording.original_filename if seg.recording else f"Recording #{seg.recording_id}",
                "start_time_seconds": seg.start_time_seconds,
                "end_time_seconds": seg.end_time_seconds,
                "duration_seconds": seg.duration_seconds,
                "similarity_score": occ.similarity_score,
                "is_representative": occ.is_representative,
                "audio_url": f"/api/v1/analysis/segments/{seg.id}/audio",
            })
        folders.append({
            "id": pat.id,
            "pattern_id": pat.pattern_id,
            "folder_name": folder_name,
            "human_label": pat.human_label,
            "identification_status": meta.get("identification_status", "confirmed"),
            "transferred_at": transfer.get("transferred_at") or (pat.verified_at.isoformat() if pat.verified_at else None),
            "occurrence_count": len(files) or pat.occurrence_count,
            "representative_segment_id": pat.representative_segment_id,
            "avg_duration_seconds": pat.avg_duration_seconds,
            "avg_spectral_centroid": pat.avg_spectral_centroid,
            "files": files,
        })
    return folders


@router.post("/patterns/{pattern_id}/approve")
async def approve_pattern(
    pattern_id: int,
    species_id: int = Query(..., description="Species ID to associate with pattern"),
    call_type_id: Optional[int] = Query(None, description="Call type ID (optional)"),
    verified_by: int = Query(..., description="User ID of verifier"),
    notes: Optional[str] = Query(None),
    create_reference: bool = Query(True, description="Create reference recording"),
    session: AsyncSession = Depends(get_session),
):
    """Approve a discovered pattern as a reference for a species."""
    service = LibraryService(session)
    try:
        result = await service.approve_pattern(
            pattern_id=pattern_id,
            species_id=species_id,
            call_type_id=call_type_id,
            verified_by=verified_by,
            notes=notes,
            create_reference=create_reference,
        )
        return result
    except ValueError as e:
        msg = str(e)
        status_code = 409 if "already been transferred" in msg.lower() else 404
        raise HTTPException(status_code=status_code, detail=msg)


@router.delete("/patterns/{pattern_id}")
async def delete_pattern(
    pattern_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Delete a discovered sound pattern folder from Sound Discovery without deleting original recordings."""
    from sqlalchemy import select, delete
    from app.models.audio_segment import AcousticPattern, PatternOccurrence

    result = await session.execute(select(AcousticPattern).where(AcousticPattern.id == pattern_id))
    pattern = result.scalar_one_or_none()
    if not pattern:
        raise HTTPException(status_code=404, detail="Pattern not found")

    await session.execute(delete(PatternOccurrence).where(PatternOccurrence.pattern_id == pattern_id))
    await session.delete(pattern)
    await session.commit()
    return {"success": True, "deleted_pattern_id": pattern_id}


@router.post("/patterns/{pattern_id}/reject")
async def reject_pattern(
    pattern_id: int,
    reason: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Reject a pattern."""
    service = LibraryService(session)
    success = await service.reject_pattern(pattern_id, reason)
    if not success:
        raise HTTPException(status_code=404, detail="Pattern not found")
    return {"success": True}


@router.post("/patterns/{pattern_id}/archive")
async def archive_pattern(
    pattern_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Archive a pattern."""
    service = LibraryService(session)
    success = await service.archive_pattern(pattern_id)
    if not success:
        raise HTTPException(status_code=404, detail="Pattern not found")
    return {"success": True}


@router.post("/patterns/{pattern_id}/link")
async def link_pattern_to_species(
    pattern_id: int,
    species_id: int = Query(...),
    call_type_id: Optional[int] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Link a pattern to a species without full verification."""
    service = LibraryService(session)
    success = await service.link_pattern_to_species(pattern_id, species_id, call_type_id)
    if not success:
        raise HTTPException(status_code=404, detail="Pattern or species not found")
    return {"success": True}


@router.get("/segments/{segment_id}/similar")
async def search_similar(
    segment_id: int,
    k: int = Query(10, ge=1, le=50),
    threshold: float = Query(0.7, ge=0.0, le=1.0),
    session: AsyncSession = Depends(get_session),
):
    """Search for similar sounds in the library."""
    service = LibraryService(session)
    matches = await service.search_similar(segment_id, k=k, threshold=threshold)
    return matches


@router.get("/patterns", response_model=List[AcousticPatternResponse])
async def list_patterns(
    status: Optional[str] = Query(None),
    active_discovery_only: bool = Query(False, description="Only return unsaved sound patterns awaiting review"),
    session: AsyncSession = Depends(get_session),
):
    """List acoustic patterns (optionally filtered to unsaved Sound Discovery cards only)."""
    from app.models.audio_segment import AcousticPattern, PatternStatus
    from sqlalchemy import select

    query = select(AcousticPattern)
    if active_discovery_only:
        query = query.where(
            AcousticPattern.status.in_([
                PatternStatus.DISCOVERED,
                PatternStatus.CLUSTERED,
            ])
        )
    elif status:
        try:
            status_enum = PatternStatus(status)
            query = query.where(AcousticPattern.status == status_enum)
        except ValueError:
            pass

    result = await session.execute(query.order_by(AcousticPattern.created_at.desc()))
    return result.scalars().all()


@router.patch("/patterns/{pattern_id}/rename")
async def rename_pattern(
    pattern_id: int,
    name: str = Query(..., description="New temporary or descriptive name for the pattern card"),
    session: AsyncSession = Depends(get_session),
):
    """Rename a discovered sound pattern card in Sound Discovery."""
    service = LibraryService(session)
    try:
        return await service.rename_pattern(pattern_id, name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/patterns/{pattern_id}/identify")
async def identify_pattern(
    pattern_id: int,
    label: str = Query(..., description="Human-assigned species or sound name"),
    verified_by: int = Query(1, description="User ID"),
    is_biological: bool = Query(True, description="True for species library, False for non-biological sound"),
    sound_category: Optional[str] = Query(None),
    species_id: Optional[int] = Query(None),
    scientific_name: Optional[str] = Query(None),
    call_type_name: Optional[str] = Query(None),
    notes: Optional[str] = Query(None),
    identification_status: str = Query("confirmed", description="confirmed or provisional"),
    session: AsyncSession = Depends(get_session),
):
    """Save and transfer a Sound Pattern card and all its occurrences to the Species Library."""
    service = LibraryService(session)
    try:
        return await service.identify_pattern(
            pattern_id=pattern_id,
            label=label,
            verified_by=verified_by,
            is_biological=is_biological,
            sound_category=sound_category,
            species_id=species_id,
            scientific_name=scientific_name,
            call_type_name=call_type_name,
            notes=notes,
            identification_status=identification_status,
        )
    except ValueError as e:
        msg = str(e)
        status_code = 409 if "already been transferred" in msg.lower() else 404
        raise HTTPException(status_code=status_code, detail=msg)


@router.post("/patterns/{pattern_id}/split")
async def split_pattern(
    pattern_id: int,
    segment_ids: List[int] = Query(..., description="Segment IDs to move into the new group"),
    new_name: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Split selected occurrences out of an acoustic group into a new group."""
    service = LibraryService(session)
    try:
        return await service.split_pattern(pattern_id, segment_ids, new_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/patterns/merge")
async def merge_patterns(
    pattern_ids: List[int] = Query(..., description="Pattern IDs to merge into the first"),
    merged_name: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Merge multiple acoustic groups while preserving source references and history."""
    service = LibraryService(session)
    try:
        return await service.merge_patterns(pattern_ids, merged_name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/patterns/{pattern_id}/similar")
async def search_similar_for_pattern(
    pattern_id: int,
    k: int = Query(10, ge=1, le=50),
    threshold: float = Query(0.65, ge=0.0, le=1.0),
    session: AsyncSession = Depends(get_session),
):
    """Compare a discovered acoustic group against existing library entries."""
    service = LibraryService(session)
    return await service.search_similar_for_pattern(pattern_id, k=k, threshold=threshold)


@router.post("/patterns/{pattern_id}/confirm-match")
async def confirm_suggested_match(
    pattern_id: int,
    verified_by: int = Query(1),
    species_id: Optional[int] = Query(None),
    call_type_id: Optional[int] = Query(None),
    notes: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Confirm an automatic or suggested species match and save all occurrences as references."""
    service = LibraryService(session)
    try:
        return await service.confirm_suggested_match(
            pattern_id=pattern_id,
            verified_by=verified_by,
            species_id=species_id,
            call_type_id=call_type_id,
            notes=notes,
        )
    except ValueError as e:
        msg = str(e)
        status_code = 409 if "already been transferred" in msg.lower() else 404
        raise HTTPException(status_code=status_code, detail=msg)


@router.post("/patterns/{pattern_id}/reject-match")
async def reject_suggested_match(
    pattern_id: int,
    reason: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Reject a suggested or auto-matched species assignment and retain the acoustic group as unidentified."""
    service = LibraryService(session)
    try:
        return await service.reject_suggested_match(pattern_id=pattern_id, reason=reason)
    except ValueError as e:
        msg = str(e)
        status_code = 409 if "already been transferred" in msg.lower() else 404
        raise HTTPException(status_code=status_code, detail=msg)
