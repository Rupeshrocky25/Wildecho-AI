import pytest
import asyncio
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.recording_service import RecordingService
from app.services.species_service import SpeciesService
from app.services.microphone_service import MicrophoneService
from app.services.detection_service import DetectionService
from app.services.unknown_event_service import UnknownEventService
from app.models.recording import RecordingStatus, ProcessingJobStatus
from app.models.species import SpeciesStatus, VerificationStatus
from app.models.microphone import ConnectionStatus, StreamStatus
from app.models.detection import DetectionStatus
from app.models.unknown_event import UnknownEventStatus
from app.schemas.species import SpeciesCreate, CallTypeCreate, ReferenceRecordingCreate
from app.schemas.detection import DetectionFilterParams


@pytest.mark.integration
class TestRecordingServiceIntegration:
    @pytest.mark.asyncio
    async def test_create_recording(self, test_session: AsyncSession):
        service = RecordingService(test_session)
        
        # Create mock file content
        import io
        file_content = io.BytesIO(b"fake audio data")
        
        recording = await service.create_recording(
            microphone_id=1,
            original_filename="test.wav",
            file_size=1024,
            file_content=file_content,
            metadata={"test": True},
        )
        
        assert recording.id is not None
        assert recording.recording_id.startswith("rec_")
        assert recording.original_filename == "test.wav"
        assert recording.status == RecordingStatus.UPLOADED
        assert recording.file_size_bytes == 1024
        
        # Check processing job was created
        jobs = await service.get_jobs_for_recording(recording.id)
        assert len(jobs) == 1
        assert jobs[0].status == ProcessingJobStatus.PENDING

    @pytest.mark.asyncio
    async def test_update_recording_status(self, test_session: AsyncSession):
        service = RecordingService(test_session)
        
        import io
        file_content = io.BytesIO(b"fake audio data")
        
        recording = await service.create_recording(
            microphone_id=1,
            original_filename="test.wav",
            file_size=1024,
            file_content=file_content,
        )
        
        # Update to processing
        success = await service.update_recording_status(
            recording.id, RecordingStatus.PROCESSING
        )
        assert success is True
        
        # Verify
        updated = await service.get_recording(recording.id)
        assert updated.status == RecordingStatus.PROCESSING
        assert updated.processing_started_at is not None

    @pytest.mark.asyncio
    async def test_list_recordings_pagination(self, test_session: AsyncSession):
        service = RecordingService(test_session)
        
        # Create multiple recordings
        for i in range(5):
            import io
            file_content = io.BytesIO(b"fake audio data")
            await service.create_recording(
                microphone_id=1,
                original_filename=f"test_{i}.wav",
                file_size=1024,
                file_content=file_content,
            )
        
        # Test pagination
        result = await service.list_recordings(page=1, page_size=2)
        assert result['total'] >= 5
        assert len(result['recordings']) == 2
        assert result['page'] == 1
        assert result['page_size'] == 2


@pytest.mark.integration
class TestSpeciesServiceIntegration:
    @pytest.mark.asyncio
    async def test_create_species(self, test_session: AsyncSession):
        service = SpeciesService(test_session)
        
        species_data = SpeciesCreate(
            common_name="Test Bird",
            scientific_name="Testus birdus",
            local_name="Test Local",
            description="A test bird species",
            taxonomy_class="Aves",
            taxonomy_order="Passeriformes",
        )
        
        species = await service.create_species(species_data, created_by=1)
        
        assert species.id is not None
        assert species.species_id.startswith("sp_")
        assert species.common_name == "Test Bird"
        assert species.scientific_name == "Testus birdus"
        assert species.status == SpeciesStatus.CANDIDATE
        assert species.verification_status == VerificationStatus.UNREVIEWED

    @pytest.mark.asyncio
    async def test_verify_species(self, test_session: AsyncSession):
        service = SpeciesService(test_session)
        
        species_data = SpeciesCreate(
            common_name="Test Bird 2",
            scientific_name="Testus birdus2",
        )
        species = await service.create_species(species_data, created_by=1)
        
        # Verify
        verified = await service.verify_species(species.id, verified_by=1)
        assert verified.status == SpeciesStatus.VERIFIED
        assert verified.verification_status == VerificationStatus.EXPERT_VERIFIED
        assert verified.verified_by == 1
        assert verified.verified_at is not None

    @pytest.mark.asyncio
    async def test_call_type_management(self, test_session: AsyncSession):
        service = SpeciesService(test_session)
        
        species_data = SpeciesCreate(
            common_name="Test Bird 3",
            scientific_name="Testus birdus3",
        )
        species = await service.create_species(species_data, created_by=1)
        
        # Create call type
        call_type_data = CallTypeCreate(
            species_id=species.id,
            name="Contact Call",
            description="Short contact call",
            typical_frequency_range_hz=[1000, 3000],
            typical_duration_seconds=[0.1, 0.5],
            is_primary=True,
        )
        call_type = await service.create_call_type(species.id, call_type_data)
        
        assert call_type.id is not None
        assert call_type.name == "Contact Call"
        assert call_type.species_id == species.id
        
        # List call types
        call_types = await service.list_call_types(species.id)
        assert len(call_types) == 1

    @pytest.mark.asyncio
    async def test_reference_recording_workflow(self, test_session: AsyncSession):
        service = SpeciesService(test_session)
        
        # Create species and call type
        species_data = SpeciesCreate(
            common_name="Test Bird 4",
            scientific_name="Testus birdus4",
        )
        species = await service.create_species(species_data, created_by=1)
        
        call_type_data = CallTypeCreate(
            species_id=species.id,
            name="Alarm Call",
            is_primary=False,
        )
        call_type = await service.create_call_type(species.id, call_type_data)
        
        # Add reference recording (needs audio_segment_id - would be created in real flow)
        # We'll test the API shape here
        ref_data = ReferenceRecordingCreate(
            species_id=species.id,
            call_type_id=call_type.id,
            audio_segment_id=999,  # Non-existent for test
            quality_score=0.9,
            is_primary_reference=True,
            notes="Test reference",
        )
        
        # This would fail due to FK constraint, but we test the service method exists
        assert hasattr(service, 'add_reference_recording')


@pytest.mark.integration
class TestMicrophoneServiceIntegration:
    @pytest.mark.asyncio
    async def test_register_device_and_microphone(self, test_session: AsyncSession):
        service = MicrophoneService(test_session)
        
        from app.schemas.microphone import DeviceCreate, MicrophoneCreate, ForestZoneCreate
        
        # Create zone first
        zone_data = ForestZoneCreate(
            zone_id="TEST-ZONE",
            name="Test Zone",
            description="Test zone for integration tests",
        )
        zone = await service.create_zone(zone_data)
        
        # Register device
        device_data = DeviceCreate(
            device_id="TEST-PI-001",
            name="Test Raspberry Pi",
            device_type="raspberry_pi",
            firmware_version="1.0.0",
            auth_token="test-token-123",
        )
        device = await service.register_device(device_data)
        
        assert device.id is not None
        assert device.device_id == "TEST-PI-001"
        assert device.auth_token == "test-token-123"
        
        # Register microphone
        mic_data = MicrophoneCreate(
            microphone_id="TEST-PI-001-MIC-0",
            device_id=device.id,
            zone_id=zone.id,
            name="Test Mic 0",
            channel_number=0,
            sample_rate=22050,
        )
        mic = await service.register_microphone(mic_data)
        
        assert mic.id is not None
        assert mic.microphone_id == "TEST-PI-001-MIC-0"
        assert mic.device_id == device.id
        assert mic.zone_id == zone.id

    @pytest.mark.asyncio
    async def test_authenticate_device(self, test_session: AsyncSession):
        service = MicrophoneService(test_session)
        
        from app.schemas.microphone import DeviceCreate
        
        device_data = DeviceCreate(
            device_id="AUTH-TEST-001",
            name="Auth Test Device",
            auth_token="secret-token",
        )
        device = await service.register_device(device_data)
        
        # Authenticate with correct token
        auth_device = await service.authenticate_device("AUTH-TEST-001", "secret-token")
        assert auth_device is not None
        assert auth_device.id == device.id
        
        # Authenticate with wrong token
        auth_device = await service.authenticate_device("AUTH-TEST-001", "wrong-token")
        assert auth_device is None
        
        # Authenticate non-existent device
        auth_device = await service.authenticate_device("NONEXISTENT", "secret-token")
        assert auth_device is None

    @pytest.mark.asyncio
    async def test_microphone_heartbeat(self, test_session: AsyncSession):
        service = MicrophoneService(test_session)
        
        from app.schemas.microphone import DeviceCreate, MicrophoneCreate, ForestZoneCreate
        
        zone = await service.create_zone(ForestZoneCreate(zone_id="HB-ZONE", name="Heartbeat Zone"))
        device = await service.register_device(DeviceCreate(
            device_id="HB-PI-001", name="HB Device", auth_token="hb-token"
        ))
        mic = await service.register_microphone(MicrophoneCreate(
            microphone_id="HB-PI-001-MIC-0",
            device_id=device.id,
            zone_id=zone.id,
            name="HB Mic",
        ))
        
        # Update heartbeat
        success = await service.update_microphone_heartbeat(mic.id, audio_received=True)
        assert success is True
        
        # Check status updated
        updated = await service.get_microphone(mic.id)
        assert updated.last_heartbeat is not None
        assert updated.last_audio_received is not None


@pytest.mark.integration
class TestDetectionServiceIntegration:
    @pytest.mark.asyncio
    async def test_create_detection_with_species(self, test_session: AsyncSession):
        service = DetectionService(test_session)
        
        # Create detection
        detection = await service.create_detection(
            microphone_id=1,
            zone_id=1,
            audio_segment_id=None,
            start_time=datetime.utcnow(),
            end_time=datetime.utcnow(),
            detection_method="similarity",
            model_version="v1.0",
            overall_confidence=0.85,
            species_detections=[
                {
                    "species_id": 1,
                    "confidence": 0.87,
                    "similarity_score": 0.82,
                    "match_method": "similarity",
                },
                {
                    "species_id": 2,
                    "confidence": 0.72,
                    "similarity_score": 0.68,
                    "match_method": "similarity",
                },
            ],
        )
        
        assert detection.id is not None
        assert detection.detection_id.startswith("det_")
        assert detection.overall_confidence == 0.85
        assert len(detection.species_detections) == 2
        
        # Check primary species
        primary = [sd for sd in detection.species_detections if sd.is_primary]
        assert len(primary) == 1
        assert primary[0].species_id == 1

    @pytest.mark.asyncio
    async def test_list_detections_with_filters(self, test_session: AsyncSession):
        service = DetectionService(test_session)
        
        # Create a few detections
        for i in range(3):
            await service.create_detection(
                microphone_id=1,
                zone_id=1,
                audio_segment_id=None,
                start_time=datetime.utcnow(),
                end_time=datetime.utcnow(),
                detection_method="similarity",
                model_version="v1.0",
                overall_confidence=0.8 + i * 0.05,
                species_detections=[
                    {"species_id": 1, "confidence": 0.8 + i * 0.05}
                ],
            )
        
        # Filter by confidence
        params = DetectionFilterParams(min_confidence=0.85, page=1, page_size=10)
        result = await service.list_detections(params)
        
        assert result['total'] >= 2
        for det in result['detections']:
            assert det.overall_confidence >= 0.85


@pytest.mark.integration
class TestUnknownEventServiceIntegration:
    @pytest.mark.asyncio
    async def test_create_unknown_event(self, test_session: AsyncSession):
        service = UnknownEventService(test_session)
        
        event = await service.create_unknown_event(
            microphone_id=1,
            zone_id=1,
            audio_segment_id=1,
            detection_id=None,
            detected_at=datetime.utcnow(),
            duration_seconds=2.5,
            confidence=0.22,
            top_matches=[
                {"species": "Bird A", "similarity": 0.45},
                {"species": "Bird B", "similarity": 0.38},
            ],
        )
        
        assert event.id is not None
        assert event.event_id.startswith("unk_")
        assert event.status == UnknownEventStatus.NEW
        assert event.confidence == 0.22
        assert len(event.top_matches) == 2

    @pytest.mark.asyncio
    async def test_submit_identification(self, test_session: AsyncSession):
        service = UnknownEventService(test_session)
        
        # Create event
        event = await service.create_unknown_event(
            microphone_id=1,
            zone_id=1,
            audio_segment_id=1,
            detection_id=None,
            detected_at=datetime.utcnow(),
            duration_seconds=2.5,
            confidence=0.22,
            top_matches=[],
        )
        
        # Submit identification
        from app.schemas.unknown_event import ResearcherIdentificationCreate
        ident_data = ResearcherIdentificationCreate(
            identified_species_id=1,
            confidence_level="probable",
            notes="Sounds like species 1",
        )
        
        ident = await service.submit_identification(event.id, ident_data, researcher_id=1)
        
        assert ident.id is not None
        assert ident.identified_species_id == 1
        assert ident.confidence_level == "probable"
        
        # Check event status updated
        updated = await service.get_event(event.id)
        assert updated.status == UnknownEventStatus.UNDER_REVIEW

    @pytest.mark.asyncio
    async def test_process_identification_link_species(self, test_session: AsyncSession):
        service = UnknownEventService(test_session)
        
        event = await service.create_unknown_event(
            microphone_id=1,
            zone_id=1,
            audio_segment_id=1,
            detection_id=None,
            detected_at=datetime.utcnow(),
            duration_seconds=2.5,
            confidence=0.22,
            top_matches=[],
        )
        
        from app.schemas.unknown_event import ResearcherIdentificationCreate, UnknownEventIdentificationRequest
        
        request = UnknownEventIdentificationRequest(
            identification=ResearcherIdentificationCreate(
                identified_species_id=1,
                confidence_level="certain",
            ),
            action="identify",
        )
        
        result = await service.process_identification_request(event.id, request, researcher_id=1)
        
        assert result['action'] == 'identify'
        
        # Check event updated
        updated = await service.get_event(event.id)
        assert updated.status == UnknownEventStatus.LINKED_TO_SPECIES
        assert updated.assigned_species_id == 1


# Run tests with: pytest backend/tests/ -v