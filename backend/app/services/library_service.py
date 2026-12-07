import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.species import Species, CallType, ReferenceRecording, SpeciesStatus
from app.models.audio_segment import AudioSegment, AcousticPattern, PatternStatus
from app.models.model_management import LibraryVersion
from app.services.species_service import SpeciesService
from app.recognition.engine import RecognitionEngine
from app.core.config import settings

logger = logging.getLogger(__name__)


class LibraryService:
    """Service for managing the dynamic sound library."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.species_service = SpeciesService(session)
        self.recognition = RecognitionEngine()

    async def approve_pattern(
        self,
        pattern_id: int,
        species_id: int,
        call_type_id: Optional[int],
        verified_by: int,
        notes: Optional[str] = None,
        create_reference: bool = True,
    ) -> Dict[str, Any]:
        """Approve a discovered pattern as a reference for a species/call type."""
        result = await self.session.execute(
            select(AcousticPattern)
            .options(selectinload(AcousticPattern.representative_segment))
            .where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            raise ValueError("Pattern not found")

        # Verify species exists
        species = await self.species_service.get_species(species_id)
        if not species:
            raise ValueError("Species not found")

        # Verify call type if provided
        if call_type_id:
            call_type = await self.species_service.get_call_type(call_type_id)
            if not call_type or call_type.species_id != species_id:
                raise ValueError("Invalid call type for species")

        # Update pattern
        pattern.verified_species_id = species_id
        pattern.verified_call_type_id = call_type_id
        pattern.verified_by = verified_by
        pattern.verified_at = datetime.utcnow()
        pattern.status = PatternStatus.VERIFIED
        pattern.verification_notes = notes
        pattern.updated_at = datetime.utcnow()

        result_data = {
            "pattern_id": pattern.pattern_id,
            "species_id": species_id,
            "call_type_id": call_type_id,
            "reference_created": False,
        }

        # Create reference recording from representative segment
        if create_reference and pattern.representative_segment:
            ref = await self.species_service.add_reference_recording(
                ReferenceRecordingCreate(
                    species_id=species_id,
                    call_type_id=call_type_id or (await self._get_or_create_default_call_type(species_id)).id,
                    audio_segment_id=pattern.representative_segment_id,
                    quality_score=1.0,
                    is_primary_reference=False,
                    notes=notes or f"Approved from pattern {pattern.pattern_id}",
                ),
                added_by=verified_by,
            )
            await self.species_service.approve_reference(ref.id, verified_by)
            result_data["reference_created"] = True
            result_data["reference_id"] = ref.reference_id

            # Add to similarity index
            if pattern.representative_segment.embedding:
                self.recognition.add_reference_embedding(
                    pattern.representative_segment.embedding,
                    {
                        "entity_type": "reference",
                        "entity_id": ref.id,
                        "species_id": species_id,
                        "call_type_id": call_type_id,
                        "pattern_id": pattern.id,
                    }
                )

        # Create library version
        await self._create_library_version(verified_by, f"Approved pattern {pattern.pattern_id}")

        await self.session.commit()
        return result_data

    async def reject_pattern(self, pattern_id: int, reason: Optional[str] = None) -> bool:
        """Reject a pattern."""
        result = await self.session.execute(
            select(AcousticPattern).where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            return False

        pattern.status = PatternStatus.REJECTED
        pattern.verification_notes = reason
        pattern.updated_at = datetime.utcnow()
        await self.session.commit()
        return True

    async def archive_pattern(self, pattern_id: int) -> bool:
        """Archive a pattern."""
        result = await self.session.execute(
            select(AcousticPattern).where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            return False

        pattern.status = PatternStatus.ARCHIVED
        pattern.updated_at = datetime.utcnow()
        await self.session.commit()
        return True

    async def link_pattern_to_species(
        self,
        pattern_id: int,
        species_id: int,
        call_type_id: Optional[int] = None,
    ) -> bool:
        """Link a pattern to a species without full verification."""
        result = await self.session.execute(
            select(AcousticPattern).where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            return False

        species = await self.species_service.get_species(species_id)
        if not species:
            return False

        pattern.candidate_species_id = species_id
        pattern.candidate_call_type_id = call_type_id
        pattern.status = PatternStatus.MATCHED_TO_SPECIES
        pattern.updated_at = datetime.utcnow()
        await self.session.commit()
        return True

    async def search_similar(
        self,
        audio_segment_id: int,
        k: int = 10,
        threshold: float = 0.7,
    ) -> List[Dict[str, Any]]:
        """Search for similar sounds in the library."""
        result = await self.session.execute(
            select(AudioSegment).where(AudioSegment.id == audio_segment_id)
        )
        segment = result.scalar_one_or_none()
        if not segment or not segment.embedding:
            return []

        matches = self.recognition.find_similar_patterns(segment.embedding, k=k)
        # Filter by threshold
        return [m for m in matches if m.get("similarity_score", 0) >= threshold]

    async def get_library_stats(self) -> Dict[str, Any]:
        """Get comprehensive library statistics."""
        base_stats = await self.species_service.get_library_stats()

        # Pattern stats
        total_patterns = await self.session.scalar(select(func.count(AcousticPattern.id)))
        by_pattern_status = {}
        for status in PatternStatus:
            count = await self.session.scalar(
                select(func.count(AcousticPattern.id)).where(AcousticPattern.status == status)
            )
            by_pattern_status[status.value] = count or 0

        # Embedding stats
        segments_with_embeddings = await self.session.scalar(
            select(func.count(AudioSegment.id)).where(AudioSegment.embedding.isnot(None))
        )

        # Recent library versions
        recent_versions = await self.session.execute(
            select(LibraryVersion).order_by(LibraryVersion.created_at.desc()).limit(5)
        )

        return {
            **base_stats,
            "total_patterns": total_patterns or 0,
            "patterns_by_status": by_pattern_status,
            "segments_with_embeddings": segments_with_embeddings or 0,
            "recent_versions": [
                {
                    "version": v.version,
                    "species_count": v.species_count,
                    "changes": v.changes_summary,
                    "created_at": v.created_at.isoformat(),
                }
                for v in recent_versions.scalars().all()
            ],
        }

    async def _get_or_create_default_call_type(self, species_id: int) -> CallType:
        """Get or create a default call type for a species."""
        result = await self.session.execute(
            select(CallType).where(CallType.species_id == species_id, CallType.is_primary == True)
        )
        call_type = result.scalar_one_or_none()
        if call_type:
            return call_type

        # Create default
        return await self.species_service.create_call_type(
            species_id,
            CallTypeCreate(
                name="Default Call",
                description="Default call type",
                is_primary=True,
            ),
        )

    async def _create_library_version(self, created_by: int, changes_summary: str):
        """Create a new library version entry."""
        # Get current stats
        stats = await self.get_library_stats()

        # Get previous version
        prev = await self.session.execute(
            select(LibraryVersion).order_by(LibraryVersion.created_at.desc()).limit(1)
        )
        prev_version = prev.scalar_one_or_none()

        version = LibraryVersion(
            version=f"v{datetime.utcnow().strftime('%Y%m%d%H%M')}",
            previous_version=prev_version.version if prev_version else None,
            species_count=stats["total_species"],
            call_types_count=stats["total_call_types"],
            reference_recordings_count=stats["total_reference_recordings"],
            patterns_count=stats["total_patterns"],
            embeddings_count=stats["segments_with_embeddings"],
            index_size_bytes=0,  # TODO: calculate
            changes_summary={"description": changes_summary, "stats": stats},
            created_by=created_by,
        )
        self.session.add(version)