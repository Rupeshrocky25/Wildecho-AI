import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.unknown_event import UnknownEvent, ResearcherIdentification, UnknownEventStatus
from app.models.species import Species
from app.models.audio_segment import AudioSegment
from app.schemas.unknown_event import ResearcherIdentificationCreate, UnknownEventIdentificationRequest

logger = logging.getLogger(__name__)


class UnknownEventService:
    """Service for managing unknown acoustic events."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_unknown_event(
        self,
        microphone_id: int,
        zone_id: int,
        audio_segment_id: int,
        detection_id: Optional[int],
        detected_at: datetime,
        duration_seconds: float,
        confidence: float,
        top_matches: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> UnknownEvent:
        """Create a new unknown event."""
        event = UnknownEvent(
            event_id=f"unk_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{microphone_id}",
            microphone_id=microphone_id,
            zone_id=zone_id,
            audio_segment_id=audio_segment_id,
            detection_id=detection_id,
            detected_at=detected_at,
            duration_seconds=duration_seconds,
            confidence=confidence,
            top_matches=top_matches,
            status=UnknownEventStatus.NEW,
            extra_metadata=metadata or {},
        )
        self.session.add(event)
        await self.session.commit()
        await self.session.refresh(event)
        return event

    async def get_event(self, event_id: int) -> Optional[UnknownEvent]:
        """Get unknown event by ID."""
        result = await self.session.execute(
            select(UnknownEvent)
            .options(
                selectinload(UnknownEvent.microphone),
                selectinload(UnknownEvent.zone),
                selectinload(UnknownEvent.audio_segment),
                selectinload(UnknownEvent.detection),
                selectinload(UnknownEvent.assigned_species),
                selectinload(UnknownEvent.assigned_call_type),
                selectinload(UnknownEvent.identifications).selectinload(ResearcherIdentification.researcher),
            )
            .where(UnknownEvent.id == event_id)
        )
        return result.scalar_one_or_none()

    async def get_event_by_uuid(self, event_uuid: str) -> Optional[UnknownEvent]:
        """Get unknown event by UUID."""
        result = await self.session.execute(
            select(UnknownEvent)
            .options(
                selectinload(UnknownEvent.microphone),
                selectinload(UnknownEvent.zone),
                selectinload(UnknownEvent.audio_segment),
                selectinload(UnknownEvent.identifications),
            )
            .where(UnknownEvent.event_id == event_uuid)
        )
        return result.scalar_one_or_none()

    async def list_events(
        self,
        status: Optional[UnknownEventStatus] = None,
        microphone_id: Optional[int] = None,
        zone_id: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Dict[str, Any]:
        """List unknown events with filters."""
        query = select(UnknownEvent).options(
            selectinload(UnknownEvent.microphone),
            selectinload(UnknownEvent.zone),
            selectinload(UnknownEvent.identifications),
        )

        if status:
            query = query.where(UnknownEvent.status == status)
        if microphone_id:
            query = query.where(UnknownEvent.microphone_id == microphone_id)
        if zone_id:
            query = query.where(UnknownEvent.zone_id == zone_id)
        if start_date:
            query = query.where(UnknownEvent.detected_at >= start_date)
        if end_date:
            query = query.where(UnknownEvent.detected_at <= end_date)

        count_query = select(func.count()).select_from(query.subquery())
        total = await self.session.scalar(count_query) or 0

        query = query.order_by(UnknownEvent.detected_at.desc())
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await self.session.execute(query)
        events = result.scalars().all()

        return {
            "events": events,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    async def submit_identification(
        self, event_id: int, identification: ResearcherIdentificationCreate, researcher_id: int
    ) -> ResearcherIdentification:
        """Submit a researcher identification for an unknown event."""
        event = await self.get_event(event_id)
        if not event:
            raise ValueError("Unknown event not found")

        import uuid
        ident = ResearcherIdentification(
            identification_id=f"id_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}",
            unknown_event_id=event_id,
            researcher_id=researcher_id,
            identified_species_id=identification.identified_species_id,
            identified_call_type_id=identification.identified_call_type_id,
            new_species_proposed=identification.new_species_proposed,
            proposed_common_name=identification.proposed_common_name,
            proposed_scientific_name=identification.proposed_scientific_name,
            proposed_call_type_name=identification.proposed_call_type_name,
            confidence_level=identification.confidence_level,
            notes=identification.notes,
            supporting_evidence=identification.supporting_evidence,
            status="submitted",
        )
        self.session.add(ident)

        # Update event status
        event.status = UnknownEventStatus.UNDER_REVIEW
        event.updated_at = datetime.utcnow()

        await self.session.commit()
        await self.session.refresh(ident)
        return ident

    async def process_identification_request(
        self, event_id: int, request: UnknownEventIdentificationRequest, researcher_id: int
    ) -> Dict[str, Any]:
        """Process a complete identification request with action."""
        event = await self.get_event(event_id)
        if not event:
            raise ValueError("Unknown event not found")

        # Submit the identification
        ident = await self.submit_identification(event_id, request.identification, researcher_id)

        action = request.action
        result = {"identification_id": ident.identification_id, "action": action}

        if action == "identify" and request.identification.identified_species_id:
            # Link to existing species
            event.assigned_species_id = request.identification.identified_species_id
            event.assigned_call_type_id = request.identification.identified_call_type_id
            event.status = UnknownEventStatus.LINKED_TO_SPECIES
            event.reviewed_by = researcher_id
            event.reviewed_at = datetime.utcnow()

        elif action == "create_species" and request.identification.new_species_proposed:
            # Create candidate species
            event.candidate_species_name = request.identification.proposed_common_name
            event.candidate_call_type_name = request.identification.proposed_call_type_name
            event.status = UnknownEventStatus.NEW_CANDIDATE_SPECIES
            event.reviewed_by = researcher_id
            event.reviewed_at = datetime.utcnow()

        elif action == "create_call_type" and request.identification.identified_species_id:
            # Create new call type for existing species
            event.assigned_species_id = request.identification.identified_species_id
            event.candidate_call_type_name = request.identification.proposed_call_type_name
            event.status = UnknownEventStatus.NEW_CALL_TYPE
            event.reviewed_by = researcher_id
            event.reviewed_at = datetime.utcnow()

        elif action == "mark_non_target":
            event.status = UnknownEventStatus.NON_TARGET_AUDIO
            event.reviewed_by = researcher_id
            event.reviewed_at = datetime.utcnow()

        elif action == "reject":
            event.status = UnknownEventStatus.REJECTED
            event.reviewed_by = researcher_id
            event.reviewed_at = datetime.utcnow()

        elif action == "archive":
            event.status = UnknownEventStatus.ARCHIVED
            event.reviewed_by = researcher_id
            event.reviewed_at = datetime.utcnow()

        event.updated_at = datetime.utcnow()
        ident.status = "reviewed"
        ident.reviewed_by = researcher_id
        ident.reviewed_at = datetime.utcnow()
        ident.review_decision = action

        await self.session.commit()
        return result

    async def get_pending_review_count(self) -> int:
        """Get count of events pending review."""
        return await self.session.scalar(
            select(func.count(UnknownEvent.id)).where(
                UnknownEvent.status.in_([
                    UnknownEventStatus.NEW,
                    UnknownEventStatus.UNDER_REVIEW,
                ])
            )
        ) or 0

    async def get_event_stats(self) -> Dict[str, Any]:
        """Get unknown event statistics."""
        by_status = {}
        for status in UnknownEventStatus:
            count = await self.session.scalar(
                select(func.count(UnknownEvent.id)).where(UnknownEvent.status == status)
            )
            by_status[status.value] = count or 0

        recent = await self.session.scalar(
            select(func.count(UnknownEvent.id)).where(
                UnknownEvent.detected_at >= datetime.utcnow().replace(hour=0, minute=0, second=0)
            )
        )

        return {
            "by_status": by_status,
            "total": sum(by_status.values()),
            "pending_review": by_status.get("new", 0) + by_status.get("under_review", 0),
            "today": recent or 0,
        }