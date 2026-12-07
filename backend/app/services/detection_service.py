import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func, update, and_, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.detection import Detection, DetectionSpecies, DetectionStatus
from app.models.microphone import Microphone
from app.models.audio_segment import AudioSegment
from app.schemas.detection import DetectionFilterParams

logger = logging.getLogger(__name__)


class DetectionService:
    """Service for managing detections."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_detection(
        self,
        microphone_id: int,
        zone_id: int,
        audio_segment_id: Optional[int],
        start_time: datetime,
        end_time: datetime,
        detection_method: str,
        model_version: Optional[str],
        overall_confidence: float,
        species_detections: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Detection:
        """Create a new detection with species."""
        detection = Detection(
            detection_id=f"det_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{microphone_id}",
            microphone_id=microphone_id,
            zone_id=zone_id,
            audio_segment_id=audio_segment_id,
            start_time=start_time,
            end_time=end_time,
            duration_seconds=(end_time - start_time).total_seconds(),
            detection_method=detection_method,
            model_version=model_version,
            overall_confidence=overall_confidence,
            status=DetectionStatus.PENDING,
            extra_metadata=metadata or {},
        )
        self.session.add(detection)
        await self.session.flush()

        # Add species detections
        for i, sp in enumerate(species_detections):
            det_sp = DetectionSpecies(
                detection_id=detection.id,
                species_id=sp["species_id"],
                call_type_id=sp.get("call_type_id"),
                confidence=sp["confidence"],
                similarity_score=sp.get("similarity_score"),
                is_primary=(i == 0),
                match_method=sp.get("match_method", "similarity"),
                extra_metadata=sp.get("metadata", {}),
            )
            self.session.add(det_sp)

        await self.session.commit()
        await self.session.refresh(detection)
        return detection

    async def get_detection(self, detection_id: int) -> Optional[Detection]:
        """Get detection by ID with species."""
        result = await self.session.execute(
            select(Detection)
            .options(
                selectinload(Detection.microphone),
                selectinload(Detection.zone),
                selectinload(Detection.audio_segment),
                selectinload(Detection.species_detections).selectinload(DetectionSpecies.species),
                selectinload(Detection.species_detections).selectinload(DetectionSpecies.call_type),
            )
            .where(Detection.id == detection_id)
        )
        return result.scalar_one_or_none()

    async def get_detection_by_uuid(self, detection_uuid: str) -> Optional[Detection]:
        """Get detection by UUID."""
        result = await self.session.execute(
            select(Detection)
            .options(
                selectinload(Detection.microphone),
                selectinload(Detection.zone),
                selectinload(Detection.species_detections).selectinload(DetectionSpecies.species),
            )
            .where(Detection.detection_id == detection_uuid)
        )
        return result.scalar_one_or_none()

    async def list_detections(
        self, params: DetectionFilterParams
    ) -> Dict[str, Any]:
        """List detections with filters."""
        query = select(Detection).options(
            selectinload(Detection.microphone),
            selectinload(Detection.zone),
            selectinload(Detection.species_detections).selectinload(DetectionSpecies.species),
            selectinload(Detection.species_detections).selectinload(DetectionSpecies.call_type),
        )

        if params.species_id:
            query = query.join(DetectionSpecies).where(
                DetectionSpecies.species_id == params.species_id
            )
        if params.microphone_id:
            query = query.where(Detection.microphone_id == params.microphone_id)
        if params.zone_id:
            query = query.where(Detection.zone_id == params.zone_id)
        if params.start_time:
            query = query.where(Detection.start_time >= params.start_time)
        if params.end_time:
            query = query.where(Detection.end_time <= params.end_time)
        if params.min_confidence is not None:
            query = query.where(Detection.overall_confidence >= params.min_confidence)
        if params.max_confidence is not None:
            query = query.where(Detection.overall_confidence <= params.max_confidence)
        if params.status:
            query = query.where(Detection.status == params.status)
        if params.detection_method:
            query = query.where(Detection.detection_method == params.detection_method)
        if params.model_version:
            query = query.where(Detection.model_version == params.model_version)

        count_query = select(func.count()).select_from(query.subquery())
        total = await self.session.scalar(count_query) or 0

        query = query.order_by(desc(Detection.start_time))
        query = query.offset((params.page - 1) * params.page_size).limit(params.page_size)

        result = await self.session.execute(query)
        detections = result.scalars().all()

        return {
            "detections": detections,
            "total": total,
            "page": params.page,
            "page_size": params.page_size,
        }

    async def get_recent_detections(
        self, limit: int = 50, hours: int = 24
    ) -> List[Detection]:
        """Get recent detections."""
        since = datetime.utcnow() - timedelta(hours=hours)
        result = await self.session.execute(
            select(Detection)
            .options(
                selectinload(Detection.microphone),
                selectinload(Detection.species_detections).selectinload(DetectionSpecies.species),
            )
            .where(Detection.start_time >= since)
            .order_by(desc(Detection.start_time))
            .limit(limit)
        )
        return result.scalars().all()

    async def get_detections_by_microphone(
        self, microphone_id: int, limit: int = 100
    ) -> List[Detection]:
        """Get detections for a specific microphone."""
        result = await self.session.execute(
            select(Detection)
            .options(
                selectinload(Detection.species_detections).selectinload(DetectionSpecies.species),
            )
            .where(Detection.microphone_id == microphone_id)
            .order_by(desc(Detection.start_time))
            .limit(limit)
        )
        return result.scalars().all()

    async def get_detections_by_zone(
        self, zone_id: int, limit: int = 100
    ) -> List[Detection]:
        """Get detections for a specific zone."""
        result = await self.session.execute(
            select(Detection)
            .options(
                selectinload(Detection.microphone),
                selectinload(Detection.species_detections).selectinload(DetectionSpecies.species),
            )
            .where(Detection.zone_id == zone_id)
            .order_by(desc(Detection.start_time))
            .limit(limit)
        )
        return result.scalars().all()

    async def update_detection_status(
        self, detection_id: int, status: DetectionStatus, reviewer_id: Optional[int] = None, notes: Optional[str] = None
    ) -> bool:
        """Update detection review status."""
        values = {
            "status": status,
            "updated_at": datetime.utcnow(),
        }
        if reviewer_id:
            values["reviewed_by"] = reviewer_id
            values["reviewed_at"] = datetime.utcnow()
        if notes:
            values["review_notes"] = notes

        result = await self.session.execute(
            update(Detection).where(Detection.id == detection_id).values(**values)
        )
        await self.session.commit()
        return result.rowcount > 0

    async def get_detection_stats(
        self, hours: int = 24, zone_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Get detection statistics."""
        since = datetime.utcnow() - timedelta(hours=hours)

        base_query = select(func.count(Detection.id)).where(Detection.start_time >= since)
        if zone_id:
            base_query = base_query.where(Detection.zone_id == zone_id)

        total = await self.session.scalar(base_query) or 0

        by_status = {}
        for status in DetectionStatus:
            count = await self.session.scalar(
                base_query.where(Detection.status == status)
            )
            by_status[status.value] = count or 0

        by_species = await self.session.execute(
            select(
                func.count(DetectionSpecies.id),
                DetectionSpecies.species_id
            )
            .join(Detection, DetectionSpecies.detection_id == Detection.id)
            .where(Detection.start_time >= since)
            .group_by(DetectionSpecies.species_id)
            .order_by(func.count(DetectionSpecies.id).desc())
            .limit(20)
        )
        top_species = [
            {"species_id": row[1], "count": row[0]}
            for row in by_species.all()
        ]

        by_microphone = await self.session.execute(
            select(
                func.count(Detection.id),
                Detection.microphone_id
            )
            .where(Detection.start_time >= since)
            .group_by(Detection.microphone_id)
            .order_by(func.count(Detection.id).desc())
        )
        top_microphones = [
            {"microphone_id": row[1], "count": row[0]}
            for row in by_microphone.all()
        ]

        return {
            "total_detections": total,
            "by_status": by_status,
            "top_species": top_species,
            "top_microphones": top_microphones,
            "period_hours": hours,
        }

    async def consolidate_detections(
        self, time_window_seconds: float = 2.0, similarity_threshold: float = 0.9
    ) -> int:
        """Consolidate overlapping detections of the same species."""
        # This is a complex operation - simplified version
        # In production, this would use more sophisticated logic
        logger.info("Detection consolidation not fully implemented")
        return 0