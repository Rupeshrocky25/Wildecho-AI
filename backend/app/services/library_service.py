import logging
import uuid
from datetime import datetime
from typing import List, Optional, Dict, Any
import numpy as np
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.species import Species, CallType, ReferenceRecording, SpeciesStatus, VerificationStatus
from app.models.audio_segment import AudioSegment, AcousticPattern, PatternOccurrence, PatternStatus
from app.models.model_management import LibraryVersion
from app.schemas.species import SpeciesCreate, CallTypeCreate, ReferenceRecordingCreate
from app.services.clip_provenance import clip_provenance
from app.services.location_filter import has_location, redact_location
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

        verified_by = await self._resolve_user_id(verified_by)

        # Verify call type if provided
        if call_type_id:
            call_type = await self.species_service.get_call_type(call_type_id)
            if not call_type or call_type.species_id != species_id:
                raise ValueError("Invalid call type for species")

        # Update pattern (preserving original discovery group identity & history)
        pattern.verified_species_id = species_id
        pattern.verified_call_type_id = call_type_id
        pattern.verified_by = verified_by
        pattern.verified_at = datetime.utcnow()
        pattern.human_label = species.common_name
        pattern.is_biological = True
        pattern.status = PatternStatus.VERIFIED
        pattern.verification_notes = notes
        pattern.updated_at = datetime.utcnow()
        meta = dict(pattern.extra_metadata or {})
        history = list(meta.get("identification_history", []))
        history.append({
            "action": "approved_species",
            "species_id": species_id,
            "species_name": species.common_name,
            "verified_by": verified_by,
            "timestamp": datetime.utcnow().isoformat(),
        })
        meta["identification_history"] = history
        pattern.extra_metadata = meta

        result_data = {
            "pattern_id": pattern.pattern_id,
            "species_id": species_id,
            "call_type_id": call_type_id,
            "reference_created": False,
        }

        # Create reference recording from representative segment (deduplicated)
        if create_reference and pattern.representative_segment:
            existing_ref = (await self.session.execute(
                select(ReferenceRecording).where(
                    ReferenceRecording.species_id == species_id,
                    ReferenceRecording.audio_segment_id == pattern.representative_segment_id,
                )
            )).scalar_one_or_none()
            if existing_ref:
                ref = existing_ref
                if not ref.approved_by:
                    await self.species_service.approve_reference(ref.id, verified_by)
                result_data["reference_created"] = False
                result_data["reference_id"] = ref.reference_id
            else:
                ref = await self.species_service.add_reference_recording(
                    ReferenceRecordingCreate(
                        species_id=species_id,
                        call_type_id=call_type_id or (await self._get_or_create_default_call_type(species_id)).id,
                        audio_segment_id=pattern.representative_segment_id,
                        source_recording_id=pattern.representative_segment.recording_id,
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
                        "species_name": species.common_name,
                        "call_type_id": call_type_id,
                        "pattern_id": pattern.id,
                    }
                )

        # Create library version
        await self._create_library_version(verified_by, f"Approved pattern {pattern.pattern_id}")

        await self.session.commit()
        return result_data

    async def rename_pattern(self, pattern_id: int, new_name: str) -> Dict[str, Any]:
        """Rename a discovered sound pattern card in Sound Discovery."""
        if not new_name or not new_name.strip():
            raise ValueError("Pattern name cannot be empty")
        result = await self.session.execute(
            select(AcousticPattern).where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            raise ValueError("Pattern not found")
        pattern.name = new_name.strip()
        pattern.updated_at = datetime.utcnow()
        await self.session.commit()
        return {"id": pattern.id, "pattern_id": pattern.pattern_id, "name": pattern.name}

    async def identify_pattern(
        self,
        pattern_id: int,
        label: str,
        verified_by: int = 1,
        is_biological: bool = True,
        sound_category: Optional[str] = None,
        species_id: Optional[int] = None,
        scientific_name: Optional[str] = None,
        call_type_name: Optional[str] = None,
        notes: Optional[str] = None,
        identification_status: str = "confirmed",
    ) -> Dict[str, Any]:
        """
        Save & transfer a Sound Pattern card and ALL of its audio occurrences to the Species Library.
        Marks the pattern VERIFIED so it is removed from active Sound Discovery while preserving
        its original group identity, extracted clips, timestamps, embeddings, and transfer history.
        """
        result = await self.session.execute(
            select(AcousticPattern)
            .options(
                selectinload(AcousticPattern.representative_segment),
                selectinload(AcousticPattern.occurrences).selectinload(PatternOccurrence.audio_segment),
            )
            .where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            raise ValueError("Pattern not found")

        # Prevent accidental duplicate folder transfers
        existing_meta = dict(pattern.extra_metadata or {})
        if pattern.status == PatternStatus.VERIFIED and existing_meta.get("transfer_record"):
            raise ValueError(
                "This sound pattern folder has already been transferred to the Species Library."
            )
        original_folder_name = (
            existing_meta.get("folder_name")
            or pattern.name
            or pattern.pattern_id
        )

        if is_biological:
            verified_by = await self._resolve_user_id(verified_by)
            # Resolve or create species in existing Species Library
            target_species = None
            if species_id:
                target_species = await self.species_service.get_species(species_id)
            if not target_species:
                existing = await self.species_service.list_species(search=label, page=1, page_size=10)
                for sp in existing.get("species", []):
                    if sp.common_name.lower() == label.strip().lower():
                        target_species = sp
                        break
            if not target_species:
                from pathlib import Path as _Path
                rep_seg = pattern.representative_segment
                if not rep_seg or not rep_seg.file_path or not _Path(rep_seg.file_path).exists():
                    raise ValueError(
                        "Cannot create a Species Library entry without an uploaded audio recording "
                        "and valid extracted sound clip."
                    )
                target_species = await self.species_service.create_species_from_audio(
                    SpeciesCreate(
                        common_name=label.strip(),
                        scientific_name=(scientific_name or label).strip(),
                        description=notes or f"Saved from sound pattern {pattern.pattern_id}",
                    ),
                    audio_segment_id=rep_seg.id,
                    source_recording_id=rep_seg.recording_id,
                    created_by=verified_by,
                )
                await self.session.flush()

            call_type = None
            if call_type_name:
                ct_res = await self.session.execute(
                    select(CallType).where(
                        CallType.species_id == target_species.id,
                        func.lower(CallType.name) == call_type_name.strip().lower(),
                    )
                )
                call_type = ct_res.scalar_one_or_none()
                if not call_type:
                    call_type = await self.species_service.create_call_type(
                        target_species.id,
                        CallTypeCreate(name=call_type_name.strip(), description="User-assigned call type"),
                    )

            approve_res = await self.approve_pattern(
                pattern_id=pattern.id,
                species_id=target_species.id,
                call_type_id=call_type.id if call_type else None,
                verified_by=verified_by,
                notes=notes,
                create_reference=True,
            )

            # Transfer ALL remaining occurrences in this sound-pattern card to the Species Library entry
            ct_id = call_type.id if call_type else (await self._get_or_create_default_call_type(target_species.id)).id
            transferred_count = 1 if approve_res.get("reference_created") else 0
            for occ in pattern.occurrences:
                seg = occ.audio_segment
                if not seg:
                    continue
                exists = (await self.session.execute(
                    select(ReferenceRecording.id).where(
                        ReferenceRecording.species_id == target_species.id,
                        ReferenceRecording.audio_segment_id == seg.id,
                    )
                )).scalar_one_or_none()
                if not exists:
                    ref = await self.species_service.add_reference_recording(
                        ReferenceRecordingCreate(
                            species_id=target_species.id,
                            call_type_id=ct_id,
                            audio_segment_id=seg.id,
                            source_recording_id=seg.recording_id,
                            quality_score=occ.similarity_score or 1.0,
                            is_primary_reference=False,
                            notes=notes or f"Transferred from {pattern.name or pattern.pattern_id} ({identification_status})",
                        ),
                        added_by=verified_by,
                    )
                    await self.species_service.approve_reference(ref.id, verified_by)
                    transferred_count += 1
                    if seg.embedding:
                        self.recognition.add_reference_embedding(
                            seg.embedding,
                            {
                                "entity_type": "reference",
                                "entity_id": ref.id,
                                "species_id": target_species.id,
                                "species_name": target_species.common_name,
                                "call_type_id": ct_id,
                                "pattern_id": pattern.id,
                                "identification_status": identification_status,
                            },
                        )

            saved_folder_name = label.strip() or original_folder_name
            pattern.name = saved_folder_name
            pattern.sound_category = sound_category or "wildlife"
            pattern.status = PatternStatus.VERIFIED
            meta = dict(pattern.extra_metadata or {})
            meta["folder_name"] = saved_folder_name
            meta["identification_status"] = identification_status
            history = list(meta.get("identification_history", []))
            history.append({
                "action": "label_decision",
                "human_label": label.strip(),
                "identification_status": identification_status,
                "verified_by": pattern.verified_by,
                "timestamp": pattern.verified_at.isoformat() if pattern.verified_at else None,
                "notes": notes,
            })
            meta["identification_history"] = history
            meta["transfer_record"] = {
                "folder_name": saved_folder_name,
                "transferred_to_species_id": target_species.id,
                "transferred_to_name": target_species.common_name,
                "transferred_at": datetime.utcnow().isoformat(),
                "occurrences_transferred": transferred_count,
                "identification_status": identification_status,
            }
            pattern.extra_metadata = meta
            await self.session.commit()
            return {
                **approve_res,
                "folder_name": saved_folder_name,
                "human_label": label.strip(),
                "is_biological": True,
                "occurrences_transferred": transferred_count,
                "identification_status": identification_status,
                "removed_from_discovery": True,
            }

        # Non-biological sound identification (do not force into biological species)
        pattern.human_label = label.strip()
        pattern.name = label.strip()
        pattern.sound_category = sound_category or "non_biological"
        pattern.is_biological = False
        pattern.verified_by = verified_by
        pattern.verified_at = datetime.utcnow()
        pattern.status = PatternStatus.VERIFIED
        pattern.verification_notes = notes
        pattern.updated_at = datetime.utcnow()

        meta = dict(pattern.extra_metadata or {})
        history = list(meta.get("identification_history", []))
        history.append({
            "action": "identified_sound",
            "human_label": label.strip(),
            "sound_category": pattern.sound_category,
            "identification_status": identification_status,
            "verified_by": verified_by,
            "timestamp": datetime.utcnow().isoformat(),
            "notes": notes,
        })
        meta["identification_history"] = history
        pattern.extra_metadata = meta

        # Index representative embedding for future similarity matching
        if pattern.representative_segment and pattern.representative_segment.embedding:
            self.recognition.add_reference_embedding(
                pattern.representative_segment.embedding,
                {
                    "entity_type": "sound_record",
                    "entity_id": pattern.id,
                    "human_label": label.strip(),
                    "sound_category": pattern.sound_category,
                    "pattern_id": pattern.id,
                },
            )

        await self.session.commit()
        return {
            "pattern_id": pattern.pattern_id,
            "human_label": pattern.human_label,
            "sound_category": pattern.sound_category,
            "is_biological": False,
            "reference_created": False,
        }

    async def review_label(self, pattern_id: int, clip_id: int, action: str,
                           reviewer_id: int, corrected_label: Optional[str] = None,
                           reason: Optional[str] = None) -> Dict[str, Any]:
        """Record a confirmation or a provisional label correction."""
        from app.models.user import User

        result = await self.session.execute(
            select(AcousticPattern)
            .options(selectinload(AcousticPattern.occurrences))
            .where(AcousticPattern.id == pattern_id)
            # Lock the row so concurrent reviews cannot overwrite each other.
            .with_for_update()
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            raise ValueError("Pattern not found")
        clip_ids = {occ.audio_segment_id for occ in pattern.occurrences}
        if pattern.representative_segment_id:
            clip_ids.add(pattern.representative_segment_id)
        if clip_id not in clip_ids:
            raise ValueError("Clip does not belong to this pattern")
        if not await self.session.get(User, reviewer_id):
            raise ValueError("Reviewer ID not found")
        # Snapshot the linked verified reference name when one exists.
        reference_label = None
        if pattern.verified_species_id:
            reference_label = await self.session.scalar(
                select(Species.common_name).where(Species.id == pattern.verified_species_id)
            )
        previous_label = pattern.human_label
        if not previous_label:
            raise ValueError("Save an initial label before reviewing it")
        if action not in ("confirm", "correct"):
            raise ValueError("Unknown review action")
        label = previous_label if action == "confirm" else (corrected_label or "").strip()
        if not label or len(label) > 255:
            raise ValueError("A label of 1 to 255 characters is required")
        if action == "correct" and label == previous_label:
            raise ValueError("Enter a different label for a correction")
        if has_location(label):
            raise ValueError("Label contains location details. Correct it without them")
        # Older labels may hold coordinates, so clean the values copied into the record.
        previous_label = redact_location(previous_label)
        reference_label = redact_location(reference_label)
        if reason not in (None, "listened", "incorrect_label", "uncertain"):
            raise ValueError("Unknown review reason")

        from app.models.recording import Recording

        # Used only to match the sample's provenance; the filename is not saved.
        source_filename = await self.session.scalar(
            select(Recording.original_filename)
            .join(AudioSegment, AudioSegment.recording_id == Recording.id)
            .where(AudioSegment.id == clip_id)
        )

        now = datetime.utcnow()
        record = {
            "review_id": str(uuid.uuid4()),
            "pattern_id": pattern.id,
            "clip_id": clip_id,
            "action": action,
            "reference_label": reference_label,
            "previous_label": previous_label,
            "label": label,
            "decision": "confirmed" if action == "confirm" else "provisional",
            "reviewer_id": reviewer_id,
            "recorded_at": now.isoformat() + "Z",
            "reason": reason,
            "provenance": clip_provenance(source_filename),
        }
        meta = dict(pattern.extra_metadata or {})
        records = list(meta.get("label_review_records", []))
        records.append(record)
        meta["label_review_records"] = records
        meta["identification_status"] = record["decision"]
        pattern.extra_metadata = meta
        pattern.human_label = label
        pattern.updated_at = now
        # A label correction does not reassign the linked species or recordings.
        await self.session.commit()
        return record

    async def split_pattern(
        self,
        pattern_id: int,
        segment_ids: List[int],
        new_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Split selected occurrences out of an acoustic group into a new group, preserving history."""
        result = await self.session.execute(
            select(AcousticPattern)
            .options(selectinload(AcousticPattern.occurrences).selectinload(PatternOccurrence.audio_segment))
            .where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            raise ValueError("Pattern not found")

        seg_id_set = set(segment_ids)
        moving = [occ for occ in pattern.occurrences if occ.audio_segment_id in seg_id_set]
        remaining = [occ for occ in pattern.occurrences if occ.audio_segment_id not in seg_id_set]
        if not moving or not remaining:
            raise ValueError("Split must leave at least one occurrence in both original and new groups")

        moving_segs = [occ.audio_segment for occ in moving if occ.audio_segment]
        embs = [np.array(s.embedding) for s in moving_segs if s.embedding]
        new_centroid = None
        if embs:
            c = np.mean(embs, axis=0)
            n = np.linalg.norm(c)
            if n > 0:
                new_centroid = (c / n).tolist()

        new_pattern = AcousticPattern(
            pattern_id=f"pat_{uuid.uuid4().hex[:12]}",
            name=new_name or f"{pattern.name or 'Group'} (Split)",
            representative_segment_id=moving_segs[0].id if moving_segs else None,
            occurrence_count=len(moving),
            avg_duration_seconds=sum(s.duration_seconds for s in moving_segs) / max(1, len(moving_segs)),
            avg_spectral_centroid=(sum(s.spectral_centroid for s in moving_segs if s.spectral_centroid) / max(1, len([s for s in moving_segs if s.spectral_centroid]))) if any(s.spectral_centroid for s in moving_segs) else None,
            centroid_embedding=new_centroid,
            embedding_model=pattern.embedding_model,
            status=PatternStatus.DISCOVERED,
            parent_pattern_id=pattern.id,
            is_unique=(len(moving) == 1),
            extra_metadata={
                "split_from_pattern_id": pattern.id,
                "identification_history": list((pattern.extra_metadata or {}).get("identification_history", [])),
            },
        )
        self.session.add(new_pattern)
        await self.session.flush()

        for i, occ in enumerate(moving):
            occ.pattern_id = new_pattern.id
            occ.is_representative = (i == 0)

        # Update original group counts & representative
        rem_segs = [occ.audio_segment for occ in remaining if occ.audio_segment]
        pattern.occurrence_count = len(remaining)
        pattern.is_unique = (len(remaining) == 1)
        if rem_segs:
            pattern.representative_segment_id = rem_segs[0].id
            pattern.avg_duration_seconds = sum(s.duration_seconds for s in rem_segs) / len(rem_segs)
            rem_embs = [np.array(s.embedding) for s in rem_segs if s.embedding]
            if rem_embs:
                rc = np.mean(rem_embs, axis=0)
                rn = np.linalg.norm(rc)
                if rn > 0:
                    pattern.centroid_embedding = (rc / rn).tolist()
        for i, occ in enumerate(remaining):
            occ.is_representative = (i == 0)

        await self.session.commit()
        return {
            "original_pattern_id": pattern.id,
            "original_occurrence_count": pattern.occurrence_count,
            "new_pattern_id": new_pattern.id,
            "new_occurrence_count": new_pattern.occurrence_count,
        }

    async def merge_patterns(
        self,
        pattern_ids: List[int],
        merged_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Merge multiple acoustic groups into the primary group while preserving source history."""
        if len(pattern_ids) < 2:
            raise ValueError("At least two pattern IDs are required to merge")

        result = await self.session.execute(
            select(AcousticPattern)
            .options(selectinload(AcousticPattern.occurrences).selectinload(PatternOccurrence.audio_segment))
            .where(AcousticPattern.id.in_(pattern_ids))
            .order_by(AcousticPattern.id)
        )
        patterns = result.scalars().all()
        if len(patterns) < 2:
            raise ValueError("Could not find at least two matching patterns")

        target = patterns[0]
        if merged_name:
            target.name = merged_name

        existing_seg_ids = {occ.audio_segment_id for occ in target.occurrences}
        merged_history = list((target.extra_metadata or {}).get("identification_history", []))

        for src in patterns[1:]:
            src_hist = list((src.extra_metadata or {}).get("identification_history", []))
            merged_history.extend(src_hist)
            for occ in list(src.occurrences):
                if occ.audio_segment_id not in existing_seg_ids:
                    occ.pattern_id = target.id
                    occ.is_representative = False
                    existing_seg_ids.add(occ.audio_segment_id)
                else:
                    await self.session.delete(occ)

            src.merged_into_pattern_id = target.id
            src.status = PatternStatus.ARCHIVED
            src.occurrence_count = 0

        await self.session.flush()
        all_occ_res = await self.session.execute(
            select(PatternOccurrence)
            .options(selectinload(PatternOccurrence.audio_segment))
            .where(PatternOccurrence.pattern_id == target.id)
        )
        all_occs = all_occ_res.scalars().all()
        all_segs = [o.audio_segment for o in all_occs if o.audio_segment]

        target.occurrence_count = len(all_occs)
        target.is_unique = (len(all_occs) == 1)
        if all_segs:
            target.avg_duration_seconds = sum(s.duration_seconds for s in all_segs) / len(all_segs)
            embs = [np.array(s.embedding) for s in all_segs if s.embedding]
            if embs:
                c = np.mean(embs, axis=0)
                n = np.linalg.norm(c)
                if n > 0:
                    target.centroid_embedding = (c / n).tolist()

        t_meta = dict(target.extra_metadata or {})
        t_meta["merged_from_pattern_ids"] = [s.id for s in patterns[1:]]
        t_meta["identification_history"] = merged_history
        target.extra_metadata = t_meta

        await self.session.commit()
        return {
            "merged_pattern_id": target.id,
            "occurrence_count": target.occurrence_count,
            "archived_source_ids": [s.id for s in patterns[1:]],
        }

    async def search_similar_for_pattern(
        self, pattern_id: int, k: int = 10, threshold: float = 0.65
    ) -> List[Dict[str, Any]]:
        """Compare a discovered acoustic group against existing library entries."""
        result = await self.session.execute(
            select(AcousticPattern).where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern or not pattern.centroid_embedding:
            return []
        matches = self.recognition.find_similar_patterns(pattern.centroid_embedding, k=k)
        return [m for m in matches if m.get("similarity_score", 0) >= threshold]

    async def confirm_suggested_match(
        self,
        pattern_id: int,
        verified_by: int = 1,
        species_id: Optional[int] = None,
        call_type_id: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Confirm an automatic or suggested species match and index all occurrences as references."""
        result = await self.session.execute(
            select(AcousticPattern)
            .options(selectinload(AcousticPattern.occurrences).selectinload(PatternOccurrence.audio_segment))
            .where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            raise ValueError("Pattern not found")

        target_species_id = species_id or pattern.verified_species_id or pattern.candidate_species_id
        if not target_species_id:
            raise ValueError("No species specified or suggested for this pattern")

        target_call_type_id = call_type_id or pattern.verified_call_type_id or pattern.candidate_call_type_id
        res = await self.approve_pattern(
            pattern_id=pattern.id,
            species_id=target_species_id,
            call_type_id=target_call_type_id,
            verified_by=verified_by,
            notes=notes or "Confirmed suggested match",
            create_reference=True,
        )

        # Also add remaining occurrences as deduplicated reference recordings for stronger future matching
        resolved_uid = await self._resolve_user_id(verified_by)
        ct_id = target_call_type_id or (await self._get_or_create_default_call_type(target_species_id)).id
        added_refs = 0
        for occ in pattern.occurrences:
            seg = occ.audio_segment
            if not seg:
                continue
            exists = (await self.session.execute(
                select(ReferenceRecording.id).where(
                    ReferenceRecording.species_id == target_species_id,
                    ReferenceRecording.audio_segment_id == seg.id,
                )
            )).scalar_one_or_none()
            if not exists:
                ref = await self.species_service.add_reference_recording(
                    ReferenceRecordingCreate(
                        species_id=target_species_id,
                        call_type_id=ct_id,
                        audio_segment_id=seg.id,
                        source_recording_id=seg.recording_id,
                        quality_score=occ.similarity_score or 1.0,
                        is_primary_reference=False,
                        notes="Confirmed from matched acoustic group",
                    ),
                    added_by=resolved_uid,
                )
                await self.species_service.approve_reference(ref.id, resolved_uid)
                added_refs += 1
                if seg.embedding:
                    self.recognition.add_reference_embedding(
                        seg.embedding,
                        {
                            "entity_type": "reference",
                            "entity_id": ref.id,
                            "species_id": target_species_id,
                            "call_type_id": ct_id,
                            "pattern_id": pattern.id,
                        },
                    )

        meta = dict(pattern.extra_metadata or {})
        meta["match_status"] = "human_confirmed"
        pattern.extra_metadata = meta
        await self.session.commit()
        return {**res, "additional_references_saved": added_refs, "match_status": "human_confirmed"}

    async def reject_suggested_match(
        self,
        pattern_id: int,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Reject an automatic or suggested species match while retaining the discovered acoustic group."""
        result = await self.session.execute(
            select(AcousticPattern)
            .options(selectinload(AcousticPattern.occurrences))
            .where(AcousticPattern.id == pattern_id)
        )
        pattern = result.scalar_one_or_none()
        if not pattern:
            raise ValueError("Pattern not found")

        prev_species_id = pattern.verified_species_id or pattern.candidate_species_id
        seg_ids = [occ.audio_segment_id for occ in pattern.occurrences]

        # Remove any auto-matched reference recordings created for this pattern's segments
        if prev_species_id and seg_ids and (pattern.extra_metadata or {}).get("auto_matched"):
            from sqlalchemy import delete as sql_delete
            await self.session.execute(
                sql_delete(ReferenceRecording).where(
                    ReferenceRecording.species_id == prev_species_id,
                    ReferenceRecording.audio_segment_id.in_(seg_ids),
                    ReferenceRecording.notes.like("%Auto-matched%"),
                )
            )
            await self.species_service._update_species_counts(prev_species_id)

        pattern.candidate_species_id = None
        pattern.candidate_call_type_id = None
        pattern.verified_species_id = None
        pattern.verified_call_type_id = None
        pattern.human_label = None
        pattern.status = PatternStatus.DISCOVERED
        pattern.verification_notes = reason or "Suggested match rejected by researcher"
        pattern.updated_at = datetime.utcnow()

        meta = dict(pattern.extra_metadata or {})
        history = list(meta.get("identification_history", []))
        history.append({
            "action": "rejected_suggested_match",
            "previous_species_id": prev_species_id,
            "reason": reason,
            "timestamp": datetime.utcnow().isoformat(),
        })
        meta["identification_history"] = history
        meta["auto_matched"] = False
        meta["match_status"] = "rejected_suggestion"
        meta.pop("suggested_species_name", None)
        pattern.extra_metadata = meta

        await self.session.commit()
        return {"pattern_id": pattern.pattern_id, "status": pattern.status.value, "match_status": "rejected_suggestion"}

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

    async def _resolve_user_id(self, preferred_id: int) -> int:
        from app.models.user import User, Role
        u = (await self.session.execute(select(User).where(User.id == preferred_id))).scalar_one_or_none()
        if u:
            return u.id
        any_u = (await self.session.execute(select(User).limit(1))).scalar_one_or_none()
        if any_u:
            return any_u.id
        role = (await self.session.execute(select(Role).limit(1))).scalar_one_or_none()
        if not role:
            role = Role(name="researcher", description="Local Researcher", permissions={})
            self.session.add(role)
            await self.session.flush()
        new_u = User(email="local@wildecho.ai", username="local_researcher", hashed_password="!", role_id=role.id)
        self.session.add(new_u)
        await self.session.flush()
        return new_u.id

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
            version=f"v{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:4]}",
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
