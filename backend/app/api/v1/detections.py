import logging
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.detection_service import DetectionService
from app.schemas.detection import (
    DetectionResponse, DetectionListResponse, DetectionFilterParams,
)
from app.models.detection import DetectionStatus

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("", response_model=DetectionListResponse)
async def list_detections(
    species_id: Optional[int] = Query(None),
    microphone_id: Optional[int] = Query(None),
    zone_id: Optional[int] = Query(None),
    start_time: Optional[datetime] = Query(None),
    end_time: Optional[datetime] = Query(None),
    min_confidence: Optional[float] = Query(None, ge=0.0, le=1.0),
    max_confidence: Optional[float] = Query(None, ge=0.0, le=1.0),
    status: Optional[DetectionStatus] = Query(None),
    detection_method: Optional[str] = Query(None),
    model_version: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """List detections with filters."""
    service = DetectionService(session)
    params = DetectionFilterParams(
        species_id=species_id,
        microphone_id=microphone_id,
        zone_id=zone_id,
        start_time=start_time,
        end_time=end_time,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
        status=status,
        detection_method=detection_method,
        model_version=model_version,
        page=page,
        page_size=page_size,
    )
    return await service.list_detections(params)


@router.get("/recent", response_model=List[DetectionResponse])
async def get_recent_detections(
    limit: int = Query(50, ge=1, le=200),
    hours: int = Query(24, ge=1, le=168),
    session: AsyncSession = Depends(get_session),
):
    """Get recent detections."""
    service = DetectionService(session)
    return await service.get_recent_detections(limit=limit, hours=hours)


@router.get("/{detection_id}", response_model=DetectionResponse)
async def get_detection(
    detection_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get detection by ID."""
    service = DetectionService(session)
    detection = await service.get_detection(detection_id)
    if not detection:
        raise HTTPException(status_code=404, detail="Detection not found")
    return detection


@router.get("/uuid/{detection_uuid}", response_model=DetectionResponse)
async def get_detection_by_uuid(
    detection_uuid: str,
    session: AsyncSession = Depends(get_session),
):
    """Get detection by UUID."""
    service = DetectionService(session)
    detection = await service.get_detection_by_uuid(detection_uuid)
    if not detection:
        raise HTTPException(status_code=404, detail="Detection not found")
    return detection


@router.get("/microphone/{microphone_id}", response_model=List[DetectionResponse])
async def get_detections_by_microphone(
    microphone_id: int,
    limit: int = Query(100, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """Get detections for a specific microphone."""
    service = DetectionService(session)
    return await service.get_detections_by_microphone(microphone_id, limit)


@router.get("/zone/{zone_id}", response_model=List[DetectionResponse])
async def get_detections_by_zone(
    zone_id: int,
    limit: int = Query(100, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """Get detections for a specific zone."""
    service = DetectionService(session)
    return await service.get_detections_by_zone(zone_id, limit)


@router.patch("/{detection_id}/status")
async def update_detection_status(
    detection_id: int,
    status: DetectionStatus = Query(...),
    reviewer_id: Optional[int] = Query(None),
    notes: Optional[str] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Update detection review status."""
    service = DetectionService(session)
    success = await service.update_detection_status(detection_id, status, reviewer_id, notes)
    if not success:
        raise HTTPException(status_code=404, detail="Detection not found")
    return {"success": True}


@router.get("/stats/summary")
async def get_detection_stats(
    hours: int = Query(24, ge=1, le=168),
    zone_id: Optional[int] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """Get detection statistics."""
    service = DetectionService(session)
    return await service.get_detection_stats(hours=hours, zone_id=zone_id)