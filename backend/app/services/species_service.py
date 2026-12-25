import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func, update, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.species import (
    Species, SpeciesAlias, CallType, ReferenceRecording,
    SpeciesStatus, VerificationStatus
)
from app.models.audio_segment import AudioSegment, AcousticPattern
from app.schemas.species import SpeciesCreate, SpeciesUpdate, CallTypeCreate, ReferenceRecordingCreate, SpeciesAliasCreate

logger = logging.getLogger(__name__)


class SpeciesService:
    """Service for managing species and sound library."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # Species CRUD
    async def create_species(
        self, data: SpeciesCreate, created_by: int = 1
    ) -> Species:
        """Disallow manual text-only species creation without associated uploaded audio."""
        raise ValueError(
            "Cannot create a Species Library entry without an uploaded audio recording "
            "and analyzed sound segment. Use create_species_from_audio via pattern identification."
        )

    async def create_species_from_audio(
        self,
        data: SpeciesCreate,
        audio_segment_id: int,
        source_recording_id: int,
        created_by: int = 1,
    ) -> Species:
        """Create (or reuse) a Species Library entry backed by a verified uploaded audio clip."""
        from pathlib import Path
        from app.models.recording import Recording

        if not data.common_name or not data.common_name.strip():
            raise ValueError("Species name cannot be empty")

        seg = (await self.session.execute(
            select(AudioSegment).where(AudioSegment.id == audio_segment_id)
        )).scalar_one_or_none()
        if not seg or not seg.file_path or not Path(seg.file_path).exists():
            raise ValueError("Valid analyzed audio segment file is required to create a species entry")

        rec = (await self.session.execute(
            select(Recording).where(Recording.id == source_recording_id)
        )).scalar_one_or_none()
        if not rec:
            raise ValueError("Valid uploaded source recording is required to create a species entry")

        # Prevent duplicate species entries (case-insensitive)
        existing = (await self.session.execute(
            select(Species)
            .options(selectinload(Species.aliases), selectinload(Species.call_types))
            .where(func.lower(Species.common_name) == data.common_name.strip().lower())
            .limit(1)
        )).scalar_one_or_none()
        if existing:
            return existing

        count_query = await self.session.execute(select(func.count(Species.id)))
        species_count = count_query.scalar() or 0
        species_id = f"sp_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{species_count + 1:04d}"

        species = Species(
            species_id=species_id,
            common_name=data.common_name.strip(),
            scientific_name=(data.scientific_name or data.common_name).strip(),
            local_name=data.local_name,
            description=data.description,
            taxonomy_class=data.taxonomy_class,
            taxonomy_order=data.taxonomy_order,
            taxonomy_family=data.taxonomy_family,
            taxonomy_genus=data.taxonomy_genus,
            conservation_status=data.conservation_status,
            geographic_range=data.geographic_range,
            extra_metadata=data.metadata or {},
            created_by=created_by,
            status=SpeciesStatus.VERIFIED,
            verification_status=VerificationStatus.RESEARCHER_IDENTIFIED,
        )

        self.session.add(species)
        await self.session.commit()
        await self.session.refresh(species)
        return species

    async def get_species(self, species_id: int) -> Optional[Species]:
        """Get species by ID."""
        result = await self.session.execute(
            select(Species)
            .options(selectinload(Species.aliases), selectinload(Species.call_types))
            .where(Species.id == species_id)
        )
        return result.scalar_one_or_none()

    async def get_species_by_uuid(self, species_uuid: str) -> Optional[Species]:
        """Get species by UUID."""
        result = await self.session.execute(
            select(Species)
            .options(selectinload(Species.aliases), selectinload(Species.call_types))
            .where(Species.species_id == species_uuid)
        )
        return result.scalar_one_or_none()

    async def list_species(
        self,
        status: Optional[SpeciesStatus] = None,
        verification_status: Optional[VerificationStatus] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Dict[str, Any]:
        """List species with filters."""
        query = select(Species).options(
            selectinload(Species.aliases), selectinload(Species.call_types)
        )

        if status:
            query = query.where(Species.status == status)
        if verification_status:
            query = query.where(Species.verification_status == verification_status)
        if search:
            query = query.where(
                or_(
                    Species.common_name.ilike(f"%{search}%"),
                    Species.scientific_name.ilike(f"%{search}%"),
                    Species.local_name.ilike(f"%{search}%"),
                )
            )

        count_query = select(func.count()).select_from(query.subquery())
        total = await self.session.scalar(count_query) or 0

        query = query.order_by(Species.common_name)
        query = query.offset((page - 1) * page_size).limit(page_size)

        result = await self.session.execute(query)
        species = result.scalars().all()

        return {
            "species": species,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    async def update_species(
        self, species_id: int, data: SpeciesUpdate
    ) -> Optional[Species]:
        """Update species."""
        species = await self.get_species(species_id)
        if not species:
            return None

        update_data = data.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(species, key, value)

        species.updated_at = datetime.utcnow()
        await self.session.commit()
        await self.session.refresh(species)
        return species

    async def verify_species(
        self, species_id: int, verified_by: int
    ) -> Optional[Species]:
        """Mark species as verified."""
        species = await self.get_species(species_id)
        if not species:
            return None

        species.status = SpeciesStatus.VERIFIED
        species.verification_status = VerificationStatus.EXPERT_VERIFIED
        species.verified_by = verified_by
        species.verified_at = datetime.utcnow()
        species.updated_at = datetime.utcnow()

        await self.session.commit()
        await self.session.refresh(species)
        return species

    async def reject_species(self, species_id: int) -> Optional[Species]:
        """Reject a species."""
        species = await self.get_species(species_id)
        if not species:
            return None

        species.status = SpeciesStatus.REJECTED
        species.verification_status = VerificationStatus.REJECTED
        species.updated_at = datetime.utcnow()

        await self.session.commit()
        await self.session.refresh(species)
        return species

    async def delete_species(self, species_id: int) -> bool:
        """Delete a species."""
        species = await self.get_species(species_id)
        if not species:
            return False
        await self.session.delete(species)
        await self.session.commit()
        return True

    # Aliases
    async def add_alias(
        self, species_id: int, alias_data: SpeciesAliasCreate
    ) -> SpeciesAlias:
        """Add an alias for a species."""
        alias = SpeciesAlias(
            species_id=species_id,
            alias=alias_data.alias,
            alias_type=alias_data.alias_type,
            language=alias_data.language,
            is_primary=alias_data.is_primary,
        )
        self.session.add(alias)
        await self.session.commit()
        await self.session.refresh(alias)
        return alias

    async def remove_alias(self, alias_id: int) -> bool:
        """Remove a species alias."""
        result = await self.session.execute(
            select(SpeciesAlias).where(SpeciesAlias.id == alias_id)
        )
        alias = result.scalar_one_or_none()
        if alias:
            await self.session.delete(alias)
            await self.session.commit()
            return True
        return False

    # Call Types
    async def create_call_type(
        self, species_id: int, data: CallTypeCreate
    ) -> CallType:
        """Create a call type for a species."""
        call_type_id = f"ct_{species_id}_{data.name.lower().replace(' ', '_')}"

        call_type = CallType(
            call_type_id=call_type_id,
            species_id=species_id,
            name=data.name,
            description=data.description,
            typical_frequency_range_hz=data.typical_frequency_range_hz,
            typical_duration_seconds=data.typical_duration_seconds,
            is_primary=data.is_primary,
            extra_metadata=data.metadata or {},
        )
        self.session.add(call_type)
        await self.session.commit()
        await self.session.refresh(call_type)
        return call_type

    async def get_call_type(self, call_type_id: int) -> Optional[CallType]:
        """Get call type by ID."""
        result = await self.session.execute(
            select(CallType).where(CallType.id == call_type_id)
        )
        return result.scalar_one_or_none()

    async def list_call_types(self, species_id: int) -> List[CallType]:
        """List call types for a species."""
        result = await self.session.execute(
            select(CallType).where(CallType.species_id == species_id)
        )
        return result.scalars().all()

    async def update_call_type(
        self, call_type_id: int, data: Dict[str, Any]
    ) -> Optional[CallType]:
        """Update a call type."""
        call_type = await self.get_call_type(call_type_id)
        if not call_type:
            return None

        for key, value in data.items():
            if hasattr(call_type, key):
                setattr(call_type, key, value)

        call_type.updated_at = datetime.utcnow()
        await self.session.commit()
        await self.session.refresh(call_type)
        return call_type

    async def delete_call_type(self, call_type_id: int) -> bool:
        """Delete a call type."""
        call_type = await self.get_call_type(call_type_id)
        if not call_type:
            return False
        await self.session.delete(call_type)
        await self.session.commit()
        return True

    # Reference Recordings
    async def add_reference_recording(
        self, data: ReferenceRecordingCreate, added_by: int
    ) -> ReferenceRecording:
        """Add a reference recording to the library."""
        import uuid
        reference_id = f"ref_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"

        reference = ReferenceRecording(
            reference_id=reference_id,
            species_id=data.species_id,
            call_type_id=data.call_type_id,
            audio_segment_id=data.audio_segment_id,
            source_recording_id=data.source_recording_id,
            quality_score=data.quality_score,
            snr_db=data.snr_db,
            is_primary_reference=data.is_primary_reference,
            notes=data.notes,
            added_by=added_by,
        )
        self.session.add(reference)
        await self.session.commit()
        await self.session.refresh(reference)

        # Update species reference count
        await self._update_species_counts(data.species_id)

        return reference

    async def get_reference_recording(
        self, reference_id: int
    ) -> Optional[ReferenceRecording]:
        """Get reference recording by ID."""
        result = await self.session.execute(
            select(ReferenceRecording)
            .options(
                selectinload(ReferenceRecording.species),
                selectinload(ReferenceRecording.call_type),
                selectinload(ReferenceRecording.audio_segment),
            )
            .where(ReferenceRecording.id == reference_id)
        )
        return result.scalar_one_or_none()

    async def list_reference_recordings(
        self,
        species_id: Optional[int] = None,
        call_type_id: Optional[int] = None,
    ) -> List[ReferenceRecording]:
        """List reference recordings."""
        query = select(ReferenceRecording).options(
            selectinload(ReferenceRecording.species),
            selectinload(ReferenceRecording.call_type),
            selectinload(ReferenceRecording.audio_segment),
        )

        if species_id:
            query = query.where(ReferenceRecording.species_id == species_id)
        if call_type_id:
            query = query.where(ReferenceRecording.call_type_id == call_type_id)

        result = await self.session.execute(query)
        return result.scalars().all()

    async def approve_reference(
        self, reference_id: int, approved_by: int
    ) -> Optional[ReferenceRecording]:
        """Approve a reference recording."""
        reference = await self.get_reference_recording(reference_id)
        if not reference:
            return None

        reference.approved_by = approved_by
        reference.approved_at = datetime.utcnow()
        reference.updated_at = datetime.utcnow()

        await self.session.commit()
        await self.session.refresh(reference)

        # Update species counts
        await self._update_species_counts(reference.species_id)

        return reference

    async def _update_species_counts(self, species_id: int):
        """Update species reference and detection counts."""
        ref_count = await self.session.scalar(
            select(func.count(ReferenceRecording.id)).where(
                ReferenceRecording.species_id == species_id
            )
        )

        await self.session.execute(
            update(Species)
            .where(Species.id == species_id)
            .values(reference_count=ref_count or 0, updated_at=datetime.utcnow())
        )
        await self.session.commit()

    # Library Statistics
    async def get_library_stats(self) -> Dict[str, Any]:
        """Get sound library statistics."""
        total_species = await self.session.scalar(select(func.count(Species.id)))
        verified_species = await self.session.scalar(
            select(func.count(Species.id)).where(Species.status == SpeciesStatus.VERIFIED)
        )
        total_call_types = await self.session.scalar(select(func.count(CallType.id)))
        total_references = await self.session.scalar(select(func.count(ReferenceRecording.id)))
        total_patterns = await self.session.scalar(select(func.count(AcousticPattern.id)))
        verified_patterns = await self.session.scalar(
            select(func.count(AcousticPattern.id)).where(
                AcousticPattern.status.in_([
                    "verified", "matched_to_species"
                ])
            )
        )

        return {
            "total_species": total_species or 0,
            "verified_species": verified_species or 0,
            "candidate_species": (total_species or 0) - (verified_species or 0),
            "total_call_types": total_call_types or 0,
            "total_reference_recordings": total_references or 0,
            "total_patterns": total_patterns or 0,
            "verified_patterns": verified_patterns or 0,
        }