import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.library_service import LibraryService
from app.schemas.audio_segment import AcousticPatternResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/stats")
async def get_library_stats(
    session: AsyncSession = Depends(get_session),
):
    """Get comprehensive library statistics."""
    service = LibraryService(session)
    return await service.get_library_stats()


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
        raise HTTPException(status_code=404, detail=str(e))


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
    session: AsyncSession = Depends(get_session),
):
    """List all acoustic patterns."""
    from app.models.audio_segment import AcousticPattern, PatternStatus
    from sqlalchemy import select

    query = select(AcousticPattern)
    if status:
        try:
            status_enum = PatternStatus(status)
            query = query.where(AcousticPattern.status == status_enum)
        except ValueError:
            pass

    result = await session.execute(query.order_by(AcousticPattern.created_at.desc()))
    return result.scalars().all()