import logging
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.unknown_event_service import UnknownEventService
from app.schemas.unknown_event import (
    UnknownEventResponse, UnknownEventListResponse,
    ResearcherIdentificationCreate, ResearcherIdentificationResponse,
    UnknownEventIdentificationRequest,
)
from app.models.unknown_event import UnknownEventStatus

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("", response_model=UnknownEventListResponse)
async def list_unknown_events(
    status: Optional[UnknownEventStatus] = Query(None),
    microphone_id: Optional[int] = Query(None),
    zone_id: Optional[int] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """List unknown events with filters."""
    service = UnknownEventService(session)
    return await service.list_events(
        status=status,
        microphone_id=microphone_id,
        zone_id=zone_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )


@router.get("/{event_id}", response_model=UnknownEventResponse)
async def get_unknown_event(
    event_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get unknown event by ID."""
    service = UnknownEventService(session)
    event = await service.get_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Unknown event not found")
    return event


@router.get("/uuid/{event_uuid}", response_model=UnknownEventResponse)
async def get_unknown_event_by_uuid(
    event_uuid: str,
    session: AsyncSession = Depends(get_session),
):
    """Get unknown event by UUID."""
    service = UnknownEventService(session)
    event = await service.get_event_by_uuid(event_uuid)
    if not event:
        raise HTTPException(status_code=404, detail="Unknown event not found")
    return event


@router.post("/{event_id}/identify", response_model=ResearcherIdentificationResponse)
async def submit_identification(
    event_id: int,
    identification: ResearcherIdentificationCreate,
    researcher_id: int = Query(..., description="Researcher user ID"),
    session: AsyncSession = Depends(get_session),
):
    """Submit a researcher identification for an unknown event."""
    service = UnknownEventService(session)
    try:
        ident = await service.submit_identification(event_id, identification, researcher_id)
        return ident
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{event_id}/process", response_model=dict)
async def process_identification(
    event_id: int,
    request: UnknownEventIdentificationRequest,
    researcher_id: int = Query(..., description="Researcher user ID"),
    session: AsyncSession = Depends(get_session),
):
    """Process a complete identification request with action."""
    service = UnknownEventService(session)
    try:
        result = await service.process_identification_request(event_id, request, researcher_id)
        return result
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/stats/summary")
async def get_unknown_event_stats(
    session: AsyncSession = Depends(get_session),
):
    """Get unknown event statistics."""
    service = UnknownEventService(session)
    return await service.get_event_stats()


@router.get("/pending/count")
async def get_pending_review_count(
    session: AsyncSession = Depends(get_session),
):
    """Get count of events pending review."""
    service = UnknownEventService(session)
    count = await service.get_pending_review_count()
    return {"pending_count": count}