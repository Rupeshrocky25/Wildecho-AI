import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.microphone_service import MicrophoneService
from app.schemas.microphone import (
    MicrophoneCreate, MicrophoneUpdate, MicrophoneResponse, MicrophoneStatusResponse,
    DeviceCreate, DeviceResponse,
    ForestZoneCreate, ForestZoneResponse,
)
from app.models.microphone import ConnectionStatus, StreamStatus

logger = logging.getLogger(__name__)

router = APIRouter()


# Device endpoints
@router.post("/devices", response_model=DeviceResponse)
async def register_device(
    data: DeviceCreate,
    session: AsyncSession = Depends(get_session),
):
    """Register a new device."""
    service = MicrophoneService(session)
    device = await service.register_device(data)
    return device


@router.get("/devices/{device_id}", response_model=DeviceResponse)
async def get_device(
    device_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get device by ID."""
    service = MicrophoneService(session)
    device = await service.get_device(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


@router.get("/devices/uuid/{device_uuid}", response_model=DeviceResponse)
async def get_device_by_uuid(
    device_uuid: str,
    session: AsyncSession = Depends(get_session),
):
    """Get device by UUID."""
    service = MicrophoneService(session)
    device = await service.get_device_by_uuid(device_uuid)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    return device


# Zone endpoints
@router.post("/zones", response_model=ForestZoneResponse)
async def create_zone(
    data: ForestZoneCreate,
    session: AsyncSession = Depends(get_session),
):
    """Create a new forest zone."""
    service = MicrophoneService(session)
    zone = await service.create_zone(data)
    return zone


@router.get("/zones", response_model=List[ForestZoneResponse])
async def list_zones(
    active_only: bool = Query(True),
    session: AsyncSession = Depends(get_session),
):
    """List all zones."""
    service = MicrophoneService(session)
    return await service.list_zones(active_only)


@router.get("/zones/{zone_id}", response_model=ForestZoneResponse)
async def get_zone(
    zone_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get zone by ID."""
    service = MicrophoneService(session)
    zone = await service.get_zone(zone_id)
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    return zone


# Microphone endpoints
@router.post("", response_model=MicrophoneResponse)
async def register_microphone(
    data: MicrophoneCreate,
    session: AsyncSession = Depends(get_session),
):
    """Register a new microphone."""
    service = MicrophoneService(session)
    microphone = await service.register_microphone(data)
    return microphone


@router.get("", response_model=List[MicrophoneResponse])
async def list_microphones(
    zone_id: Optional[int] = Query(None),
    device_id: Optional[int] = Query(None),
    enabled_only: bool = Query(True),
    session: AsyncSession = Depends(get_session),
):
    """List microphones with filters."""
    service = MicrophoneService(session)
    return await service.list_microphones(zone_id, device_id, enabled_only)


@router.get("/{microphone_id}", response_model=MicrophoneResponse)
async def get_microphone(
    microphone_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get microphone by ID."""
    service = MicrophoneService(session)
    microphone = await service.get_microphone(microphone_id)
    if not microphone:
        raise HTTPException(status_code=404, detail="Microphone not found")
    return microphone


@router.get("/uuid/{microphone_uuid}", response_model=MicrophoneResponse)
async def get_microphone_by_uuid(
    microphone_uuid: str,
    session: AsyncSession = Depends(get_session),
):
    """Get microphone by UUID."""
    service = MicrophoneService(session)
    microphone = await service.get_microphone_by_uuid(microphone_uuid)
    if not microphone:
        raise HTTPException(status_code=404, detail="Microphone not found")
    return microphone


@router.patch("/{microphone_id}", response_model=MicrophoneResponse)
async def update_microphone(
    microphone_id: int,
    data: MicrophoneUpdate,
    session: AsyncSession = Depends(get_session),
):
    """Update microphone settings."""
    service = MicrophoneService(session)
    microphone = await service.update_microphone(microphone_id, data)
    if not microphone:
        raise HTTPException(status_code=404, detail="Microphone not found")
    return microphone


@router.get("/{microphone_id}/status", response_model=MicrophoneStatusResponse)
async def get_microphone_status(
    microphone_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get microphone status for live dashboard."""
    service = MicrophoneService(session)
    microphone = await service.get_microphone(microphone_id)
    if not microphone:
        raise HTTPException(status_code=404, detail="Microphone not found")

    return MicrophoneStatusResponse(
        microphone_id=microphone.microphone_id,
        device_id=microphone.device.device_id if microphone.device else "",
        zone_id=microphone.zone.zone_id if microphone.zone else "",
        name=microphone.name,
        connection_status=microphone.connection_status,
        stream_status=microphone.stream_status,
        last_heartbeat=microphone.last_heartbeat,
        last_audio_received=microphone.last_audio_received,
        sample_rate=microphone.sample_rate,
        channel_count=microphone.channel_count,
        is_enabled=microphone.is_enabled,
    )


@router.post("/{microphone_id}/heartbeat")
async def microphone_heartbeat(
    microphone_id: int,
    audio_received: bool = Query(False),
    session: AsyncSession = Depends(get_session),
):
    """Receive microphone heartbeat."""
    service = MicrophoneService(session)
    success = await service.update_microphone_heartbeat(microphone_id, audio_received)
    if not success:
        raise HTTPException(status_code=404, detail="Microphone not found")
    return {"success": True}


@router.get("/stats/summary")
async def get_microphone_stats(
    session: AsyncSession = Depends(get_session),
):
    """Get microphone statistics."""
    service = MicrophoneService(session)
    return await service.get_microphone_stats()