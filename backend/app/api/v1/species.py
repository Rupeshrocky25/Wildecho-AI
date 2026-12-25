import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.services.species_service import SpeciesService
from app.schemas.species import (
    SpeciesCreate, SpeciesUpdate, SpeciesResponse, SpeciesDetailResponse, SpeciesListResponse,
    CallTypeCreate, CallTypeResponse,
    ReferenceRecordingCreate, ReferenceRecordingResponse,
    SpeciesAliasCreate, SpeciesAliasResponse,
)
from app.models.species import SpeciesStatus, VerificationStatus

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("", response_model=SpeciesResponse)
async def create_species(
    data: SpeciesCreate,
    created_by: int = Query(1, description="User ID creating the species"),
    session: AsyncSession = Depends(get_session),
):
    """
    Manual text-only species creation is disabled.
    Species Library entries must originate from an uploaded and analyzed audio recording.
    """
    raise HTTPException(
        status_code=400,
        detail=(
            "Species Library entries cannot be created manually without an associated "
            "uploaded audio recording and analyzed sound clip. Upload and analyze an audio "
            "file first, then identify a discovered sound pattern."
        ),
    )


@router.get("", response_model=SpeciesListResponse)
async def list_species(
    status: Optional[SpeciesStatus] = Query(None),
    verification_status: Optional[VerificationStatus] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """List species with filters."""
    service = SpeciesService(session)
    result = await service.list_species(
        status=status,
        verification_status=verification_status,
        search=search,
        page=page,
        page_size=page_size,
    )
    return result


@router.get("/{species_id}", response_model=SpeciesDetailResponse)
async def get_species(
    species_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get species by ID with details."""
    service = SpeciesService(session)
    species = await service.get_species(species_id)
    if not species:
        raise HTTPException(status_code=404, detail="Species not found")
    return species


@router.get("/uuid/{species_uuid}", response_model=SpeciesDetailResponse)
async def get_species_by_uuid(
    species_uuid: str,
    session: AsyncSession = Depends(get_session),
):
    """Get species by UUID."""
    service = SpeciesService(session)
    species = await service.get_species_by_uuid(species_uuid)
    if not species:
        raise HTTPException(status_code=404, detail="Species not found")
    return species


@router.patch("/{species_id}", response_model=SpeciesResponse)
async def update_species(
    species_id: int,
    data: SpeciesUpdate,
    session: AsyncSession = Depends(get_session),
):
    """Update a species."""
    service = SpeciesService(session)
    species = await service.update_species(species_id, data)
    if not species:
        raise HTTPException(status_code=404, detail="Species not found")
    return species


@router.delete("/{species_id}")
async def delete_species(
    species_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Delete a species."""
    service = SpeciesService(session)
    success = await service.delete_species(species_id)
    if not success:
        raise HTTPException(status_code=404, detail="Species not found")
    return {"message": "Species deleted successfully", "id": species_id}


@router.post("/{species_id}/verify", response_model=SpeciesResponse)
async def verify_species(
    species_id: int,
    verified_by: int = Query(..., description="User ID verifying the species"),
    session: AsyncSession = Depends(get_session),
):
    """Mark a species as verified."""
    service = SpeciesService(session)
    species = await service.verify_species(species_id, verified_by)
    if not species:
        raise HTTPException(status_code=404, detail="Species not found")
    return species


@router.post("/{species_id}/reject", response_model=SpeciesResponse)
async def reject_species(
    species_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Reject a species."""
    service = SpeciesService(session)
    species = await service.reject_species(species_id)
    if not species:
        raise HTTPException(status_code=404, detail="Species not found")
    return species


# Aliases
@router.post("/{species_id}/aliases", response_model=SpeciesAliasResponse)
async def add_alias(
    species_id: int,
    data: SpeciesAliasCreate,
    session: AsyncSession = Depends(get_session),
):
    """Add an alias for a species."""
    service = SpeciesService(session)
    alias = await service.add_alias(species_id, data)
    return alias


@router.delete("/aliases/{alias_id}")
async def remove_alias(
    alias_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Remove a species alias."""
    service = SpeciesService(session)
    success = await service.remove_alias(alias_id)
    if not success:
        raise HTTPException(status_code=404, detail="Alias not found")
    return {"success": True}


# Call Types
@router.post("/{species_id}/call-types", response_model=CallTypeResponse)
async def create_call_type(
    species_id: int,
    data: CallTypeCreate,
    session: AsyncSession = Depends(get_session),
):
    """Create a call type for a species."""
    service = SpeciesService(session)
    call_type = await service.create_call_type(species_id, data)
    return call_type


@router.get("/{species_id}/call-types", response_model=List[CallTypeResponse])
async def list_call_types(
    species_id: int,
    session: AsyncSession = Depends(get_session),
):
    """List call types for a species."""
    service = SpeciesService(session)
    return await service.list_call_types(species_id)


@router.get("/call-types/{call_type_id}", response_model=CallTypeResponse)
async def get_call_type(
    call_type_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get call type by ID."""
    service = SpeciesService(session)
    call_type = await service.get_call_type(call_type_id)
    if not call_type:
        raise HTTPException(status_code=404, detail="Call type not found")
    return call_type


@router.patch("/call-types/{call_type_id}", response_model=CallTypeResponse)
async def update_call_type(
    call_type_id: int,
    data: dict,
    session: AsyncSession = Depends(get_session),
):
    """Update a call type."""
    service = SpeciesService(session)
    call_type = await service.update_call_type(call_type_id, data)
    if not call_type:
        raise HTTPException(status_code=404, detail="Call type not found")
    return call_type


# Reference Recordings
@router.post("/references", response_model=ReferenceRecordingResponse)
async def add_reference_recording(
    data: ReferenceRecordingCreate,
    added_by: int = Query(..., description="User ID adding the reference"),
    session: AsyncSession = Depends(get_session),
):
    """Add a reference recording to the library."""
    service = SpeciesService(session)
    reference = await service.add_reference_recording(data, added_by)
    return reference


@router.get("/references", response_model=List[ReferenceRecordingResponse])
async def list_reference_recordings(
    species_id: Optional[int] = Query(None),
    call_type_id: Optional[int] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    """List reference recordings."""
    service = SpeciesService(session)
    return await service.list_reference_recordings(species_id, call_type_id)


@router.get("/references/{reference_id}", response_model=ReferenceRecordingResponse)
async def get_reference_recording(
    reference_id: int,
    session: AsyncSession = Depends(get_session),
):
    """Get reference recording by ID."""
    service = SpeciesService(session)
    reference = await service.get_reference_recording(reference_id)
    if not reference:
        raise HTTPException(status_code=404, detail="Reference recording not found")
    return reference


@router.post("/references/{reference_id}/approve", response_model=ReferenceRecordingResponse)
async def approve_reference(
    reference_id: int,
    approved_by: int = Query(..., description="User ID approving the reference"),
    session: AsyncSession = Depends(get_session),
):
    """Approve a reference recording."""
    service = SpeciesService(session)
    reference = await service.approve_reference(reference_id, approved_by)
    if not reference:
        raise HTTPException(status_code=404, detail="Reference recording not found")
    return reference


@router.get("/stats/library")
async def get_library_stats(
    session: AsyncSession = Depends(get_session),
):
    """Get sound library statistics."""
    service = SpeciesService(session)
    return await service.get_library_stats()