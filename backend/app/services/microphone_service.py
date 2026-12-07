import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func, update, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.microphone import (
    Microphone, Device, ForestZone,
    ConnectionStatus, StreamStatus
)
from app.schemas.microphone import (
    MicrophoneCreate, MicrophoneUpdate,
    DeviceCreate, ForestZoneCreate
)

logger = logging.getLogger(__name__)


class MicrophoneService:
    """Service for managing microphones, devices, and zones."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # Device management
    async def register_device(self, data: DeviceCreate) -> Device:
        """Register a new device."""
        device = Device(
            device_id=data.device_id,
            name=data.name,
            device_type=data.device_type,
            firmware_version=data.firmware_version,
            hardware_info=data.hardware_info,
            auth_token=data.auth_token,
        )
        self.session.add(device)
        await self.session.commit()
        await self.session.refresh(device)
        return device

    async def get_device(self, device_id: int) -> Optional[Device]:
        """Get device by ID."""
        result = await self.session.execute(
            select(Device).options(selectinload(Device.microphones)).where(Device.id == device_id)
        )
        return result.scalar_one_or_none()

    async def get_device_by_uuid(self, device_uuid: str) -> Optional[Device]:
        """Get device by UUID."""
        result = await self.session.execute(
            select(Device).options(selectinload(Device.microphones)).where(Device.device_id == device_uuid)
        )
        return result.scalar_one_or_none()

    async def authenticate_device(self, device_id: str, token: str) -> Optional[Device]:
        """Authenticate a device."""
        result = await self.session.execute(
            select(Device).where(Device.device_id == device_id, Device.auth_token == token)
        )
        return result.scalar_one_or_none()

    async def update_device_heartbeat(self, device_id: int) -> bool:
        """Update device last seen timestamp."""
        result = await self.session.execute(
            update(Device)
            .where(Device.id == device_id)
            .values(last_seen=datetime.utcnow())
        )
        await self.session.commit()
        return result.rowcount > 0

    # Zone management
    async def create_zone(self, data: ForestZoneCreate) -> ForestZone:
        """Create a new forest zone."""
        zone = ForestZone(**data.model_dump())
        self.session.add(zone)
        await self.session.commit()
        await self.session.refresh(zone)
        return zone

    async def get_zone(self, zone_id: int) -> Optional[ForestZone]:
        """Get zone by ID."""
        result = await self.session.execute(
            select(ForestZone).options(selectinload(ForestZone.microphones)).where(ForestZone.id == zone_id)
        )
        return result.scalar_one_or_none()

    async def get_zone_by_uuid(self, zone_uuid: str) -> Optional[ForestZone]:
        """Get zone by UUID."""
        result = await self.session.execute(
            select(ForestZone).where(ForestZone.zone_id == zone_uuid)
        )
        return result.scalar_one_or_none()

    async def list_zones(self, active_only: bool = True) -> List[ForestZone]:
        """List all zones."""
        query = select(ForestZone)
        if active_only:
            query = query.where(ForestZone.is_active == True)
        result = await self.session.execute(query)
        return result.scalars().all()

    # Microphone management
    async def register_microphone(self, data: MicrophoneCreate) -> Microphone:
        """Register a new microphone."""
        microphone = Microphone(**data.model_dump())
        self.session.add(microphone)
        await self.session.commit()
        await self.session.refresh(microphone)
        return microphone

    async def get_microphone(self, microphone_id: int) -> Optional[Microphone]:
        """Get microphone by ID."""
        result = await self.session.execute(
            select(Microphone)
            .options(
                selectinload(Microphone.device),
                selectinload(Microphone.zone),
            )
            .where(Microphone.id == microphone_id)
        )
        return result.scalar_one_or_none()

    async def get_microphone_by_uuid(self, microphone_uuid: str) -> Optional[Microphone]:
        """Get microphone by UUID."""
        result = await self.session.execute(
            select(Microphone)
            .options(
                selectinload(Microphone.device),
                selectinload(Microphone.zone),
            )
            .where(Microphone.microphone_id == microphone_uuid)
        )
        return result.scalar_one_or_none()

    async def list_microphones(
        self,
        zone_id: Optional[int] = None,
        device_id: Optional[int] = None,
        enabled_only: bool = True,
    ) -> List[Microphone]:
        """List microphones with filters."""
        query = select(Microphone).options(
            selectinload(Microphone.device),
            selectinload(Microphone.zone),
        )
        if zone_id:
            query = query.where(Microphone.zone_id == zone_id)
        if device_id:
            query = query.where(Microphone.device_id == device_id)
        if enabled_only:
            query = query.where(Microphone.is_enabled == True)

        result = await self.session.execute(query)
        return result.scalars().all()

    async def update_microphone(
        self, microphone_id: int, data: MicrophoneUpdate
    ) -> Optional[Microphone]:
        """Update microphone settings."""
        mic = await self.get_microphone(microphone_id)
        if not mic:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(mic, key, value)

        mic.updated_at = datetime.utcnow()
        await self.session.commit()
        await self.session.refresh(mic)
        return mic

    async def update_microphone_status(
        self,
        microphone_id: int,
        connection_status: Optional[ConnectionStatus] = None,
        stream_status: Optional[StreamStatus] = None,
    ) -> bool:
        """Update microphone connection/stream status."""
        values = {"updated_at": datetime.utcnow()}
        if connection_status:
            values["connection_status"] = connection_status
        if stream_status:
            values["stream_status"] = stream_status

        result = await self.session.execute(
            update(Microphone).where(Microphone.id == microphone_id).values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def update_microphone_heartbeat(
        self, microphone_id: int, audio_received: bool = False
    ) -> bool:
        """Update microphone heartbeat."""
        values = {
            "last_heartbeat": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }
        if audio_received:
            values["last_audio_received"] = datetime.utcnow()

        result = await self.session.execute(
            update(Microphone).where(Microphone.id == microphone_id).values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def get_online_microphones(self) -> List[Microphone]:
        """Get all online microphones."""
        result = await self.session.execute(
            select(Microphone)
            .options(selectinload(Microphone.device), selectinload(Microphone.zone))
            .where(
                Microphone.is_enabled == True,
                Microphone.connection_status == ConnectionStatus.ONLINE,
            )
        )
        return result.scalars().all()

    async def check_stale_microphones(self, timeout_seconds: int = 60) -> List[Microphone]:
        """Find microphones that haven't sent heartbeat."""
        threshold = datetime.utcnow() - timedelta(seconds=timeout_seconds)
        result = await self.session.execute(
            select(Microphone).where(
                Microphone.is_enabled == True,
                Microphone.connection_status == ConnectionStatus.ONLINE,
                Microphone.last_heartbeat < threshold,
            )
        )
        return result.scalars().all()

    async def mark_microphone_offline(self, microphone_id: int) -> bool:
        """Mark microphone as offline."""
        return await self.update_microphone_status(
            microphone_id,
            connection_status=ConnectionStatus.OFFLINE,
            stream_status=StreamStatus.INACTIVE,
        )

    async def increment_detection_count(self, microphone_id: int) -> bool:
        """Increment detection counter for microphone."""
        result = await self.session.execute(
            update(Microphone)
            .where(Microphone.id == microphone_id)
            .values(
                total_detections=Microphone.total_detections + 1,
                updated_at=datetime.utcnow(),
            )
        )
        await self.session.commit()
        return result.rowcount > 0

    async def get_microphone_stats(self) -> Dict[str, Any]:
        """Get microphone statistics."""
        total = await self.session.scalar(select(func.count(Microphone.id)))
        online = await self.session.scalar(
            select(func.count(Microphone.id)).where(
                Microphone.connection_status == ConnectionStatus.ONLINE
            )
        )
        by_zone = await self.session.execute(
            select(
                func.count(Microphone.id),
                Microphone.zone_id
            )
            .where(Microphone.is_enabled == True)
            .group_by(Microphone.zone_id)
        )
        zone_stats = {row[1]: row[0] for row in by_zone.all()}

        return {
            "total": total or 0,
            "online": online or 0,
            "offline": (total or 0) - (online or 0),
            "by_zone": zone_stats,
        }