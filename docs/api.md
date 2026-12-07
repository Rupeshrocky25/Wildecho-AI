# WildEcho AI - API Reference

## Base URL

```
http://localhost:8000/api/v1
```

## Authentication

Most endpoints require authentication via JWT token in Authorization header:

```
Authorization: Bearer <access_token>
```

Device endpoints use pre-shared token in registration message.

## Common Response Format

### Success
```json
{
  "data": {},
  "meta": {}
}
```

### Error
```json
{
  "detail": "Error description",
  "code": "ERROR_CODE",
  "status": 400
}
```

### Pagination
```json
{
  "items": [],
  "total": 100,
  "page": 1,
  "page_size": 50
}
```

---

## Recordings

### Upload Recording
```
POST /recordings/upload
Content-Type: multipart/form-data

microphone_id: integer (required)
file: audio file (required)
metadata: JSON string (optional)
```

**Response**: `RecordingResponse`

### List Recordings
```
GET /recordings?microphone_id=1&status=completed&page=1&page_size=50
```

### Get Recording
```
GET /recordings/{id}
```

### Get Recording Audio File
```
GET /recordings/{id}/audio
```

### Get Processing Jobs
```
GET /recordings/{id}/jobs
```

### Get Job Status
```
GET /recordings/jobs/{job_id}/status
```

**Response**: `ProcessingJobStatusResponse`

### Cancel Job
```
POST /recordings/jobs/{job_id}/cancel
```

### Delete Recording
```
DELETE /recordings/{id}?delete_file=true
```

### Get Statistics
```
GET /recordings/stats/summary
```

---

## Species

### Create Species
```
POST /species?created_by=1
Content-Type: application/json

{
  "common_name": "Indian Peafowl",
  "scientific_name": "Pavo cristatus",
  "local_name": "Mor",
  "description": "Large colorful pheasant",
  "taxonomy_class": "Aves",
  "taxonomy_order": "Galliformes",
  "taxonomy_family": "Phasianidae",
  "taxonomy_genus": "Pavo",
  "conservation_status": "LC",
  "geographic_range": "Indian subcontinent"
}
```

### List Species
```
GET /species?status=candidate&verification_status=unreviewed&search=peafowl&page=1&page_size=50
```

### Get Species
```
GET /species/{id}
```

### Update Species
```
PATCH /species/{id}
Content-Type: application/json

{
  "description": "Updated description",
  "status": "verified"
}
```

### Verify Species
```
POST /species/{id}/verify?verified_by=1
```

### Reject Species
```
POST /species/{id}/reject
```

### Get Library Statistics
```
GET /species/stats/library
```

### Aliases

#### Add Alias
```
POST /species/{species_id}/aliases
Content-Type: application/json

{
  "alias": "Peacock",
  "alias_type": "common",
  "language": "en",
  "is_primary": false
}
```

#### Remove Alias
```
DELETE /species/aliases/{alias_id}
```

### Call Types

#### List Call Types
```
GET /species/{species_id}/call-types
```

#### Create Call Type
```
POST /species/{species_id}/call-types
Content-Type: application/json

{
  "name": "Contact Call",
  "description": "Short contact call",
  "typical_frequency_range_hz": [500, 2000],
  "typical_duration_seconds": [0.1, 0.5],
  "is_primary": true
}
```

#### Get Call Type
```
GET /species/call-types/{id}
```

#### Update Call Type
```
PATCH /species/call-types/{id}
Content-Type: application/json

{
  "description": "Updated description"
}
```

### Reference Recordings

#### List References
```
GET /species/references?species_id=1&call_type_id=2
```

#### Add Reference
```
POST /species/references?added_by=1
Content-Type: application/json

{
  "species_id": 1,
  "call_type_id": 2,
  "audio_segment_id": 10,
  "source_recording_id": 5,
  "quality_score": 0.95,
  "snr_db": 25.0,
  "is_primary_reference": false,
  "notes": "Clear recording from Zone A"
}
```

#### Get Reference
```
GET /species/references/{id}
```

#### Approve Reference
```
POST /species/references/{id}/approve?approved_by=1
```

---

## Detections

### List Detections
```
GET /detections?species_id=1&microphone_id=2&zone_id=1&start_time=2024-01-15T00:00:00Z&end_time=2024-01-16T00:00:00Z&min_confidence=0.7&status=confirmed&page=1&page_size=50
```

### Get Recent Detections
```
GET /detections/recent?limit=50&hours=24
```

### Get Detection
```
GET /detections/{id}
```

### Get Detections by Microphone
```
GET /detections/microphone/{microphone_id}?limit=100
```

### Get Detections by Zone
```
GET /detections/zone/{zone_id}?limit=100
```

### Update Detection Status
```
PATCH /detections/{id}/status?status=confirmed&reviewer_id=1&notes=Verified by expert
```

### Get Statistics
```
GET /detections/stats/summary?hours=24&zone_id=1
```

---

## Unknown Events

### List Unknown Events
```
GET /unknown-events?status=new&microphone_id=1&zone_id=1&start_date=2024-01-15&page=1&page_size=50
```

### Get Unknown Event
```
GET /unknown-events/{id}
```

### Submit Identification
```
POST /unknown-events/{event_id}/identify?researcher_id=1
Content-Type: application/json

{
  "identified_species_id": 5,
  "identified_call_type_id": 3,
  "new_species_proposed": false,
  "confidence_level": "probable",
  "notes": "Matches reference recording from Zone B",
  "supporting_evidence": [
    {"type": "reference_match", "reference_id": 12, "similarity": 0.89}
  ]
}
```

### Process Identification (with action)
```
POST /unknown-events/{event_id}/process?researcher_id=1
Content-Type: application/json

{
  "identification": {
    "identified_species_id": 5,
    "confidence_level": "probable",
    "notes": "Confirmed match"
  },
  "action": "identify"
}
```

**Actions**: `identify`, `create_species`, `create_call_type`, `mark_non_target`, `reject`, `archive`

### Get Statistics
```
GET /unknown-events/stats/summary
```

### Get Pending Count
```
GET /unknown-events/pending/count
```

---

## Microphones

### Register Microphone
```
POST /microphones
Content-Type: application/json

{
  "microphone_id": "PI-001-MIC-0",
  "device_id": 1,
  "zone_id": 1,
  "name": "PI-001-MIC-0",
  "channel_number": 0,
  "sample_rate": 22050,
  "channel_count": 1,
  "audio_format": "pcm16",
  "gain_db": 0.0,
  "location_metadata": {
    "height_m": 2.5,
    "orientation_deg": 0
  }
}
```

### List Microphones
```
GET /microphones?zone_id=1&device_id=1&enabled_only=true
```

### Get Microphone
```
GET /microphones/{id}
```

### Get Microphone by UUID
```
GET /microphones/uuid/{microphone_uuid}
```

### Get Microphone Status (for live dashboard)
```
GET /microphones/{id}/status
```

### Update Microphone
```
PATCH /microphones/{id}
Content-Type: application/json

{
  "name": "Updated Name",
  "gain_db": 5.0,
  "is_enabled": true
}
```

### Microphone Heartbeat
```
POST /microphones/{id}/heartbeat?audio_received=false
```

### Get Statistics
```
GET /microphones/stats/summary
```

### Devices

#### Register Device
```
POST /microphones/devices
Content-Type: application/json

{
  "device_id": "PI-001",
  "name": "Raspberry Pi 4 - Zone A",
  "device_type": "raspberry_pi",
  "firmware_version": "1.0.0",
  "auth_token": "secure-token",
  "hardware_info": {
    "model": "Raspberry Pi 4 Model B",
    "audio_hat": "ReSpeaker 4-Mic Array"
  }
}
```

#### Get Device
```
GET /microphones/devices/{id}
```

#### Get Device by UUID
```
GET /microphones/devices/uuid/{device_uuid}
```

### Zones

#### Create Zone
```
POST /microphones/zones
Content-Type: application/json

{
  "zone_id": "ZONE-A",
  "name": "Forest Zone A",
  "description": "Primary monitoring zone",
  "latitude": 12.9716,
  "longitude": 77.5946,
  "elevation_meters": 920,
  "habitat_type": "deciduous_forest"
}
```

#### List Zones
```
GET /microphones/zones?active_only=true
```

#### Get Zone
```
GET /microphones/zones/{id}
```

#### Get Zone by UUID
```
GET /microphones/zones/uuid/{zone_uuid}
```

---

## Analysis

### Get Recording Segments
```
GET /analysis/recordings/{recording_id}/segments
```

### Get Audio Segment
```
GET /analysis/segments/{id}
```

### Get Segment Audio
```
GET /analysis/segments/{id}/audio
```

### Get Segment Spectrogram Data
```
GET /analysis/segments/{id}/spectrogram
```

### Get Segment Waveform Data
```
GET /analysis/segments/{id}/waveform
```

### Analyze Segment
```
POST /analysis/segments/{id}/analyze
```

### Get Recording Patterns
```
GET /analysis/recordings/{recording_id}/patterns
```

### Get Pattern
```
GET /analysis/patterns/{id}
```

### Find Similar Sounds
```
GET /analysis/segments/{segment_id}/similar?k=10&threshold=0.7
```

---

## Library

### Get Library Statistics
```
GET /library/stats
```

### Approve Pattern
```
POST /library/patterns/{pattern_id}/approve?species_id=1&call_type_id=2&verified_by=1&notes=Confirmed&create_reference=true
```

### Reject Pattern
```
POST /library/patterns/{pattern_id}/reject?reason=Not a valid pattern
```

### Archive Pattern
```
POST /library/patterns/{pattern_id}/archive
```

### Link Pattern to Species
```
POST /library/patterns/{pattern_id}/link?species_id=1&call_type_id=2
```

### Search Similar
```
GET /library/segments/{segment_id}/similar?k=10&threshold=0.7
```

### List Patterns
```
GET /library/patterns?status=discovered
```

---

## Models

### List Model Versions
```
GET /models?status=active&model_name=birdnet
```

### Get Production Model
```
GET /models/production
```

### Get Model Version
```
GET /models/{version_id}
```

### Deploy Model
```
POST /models/{version_id}/deploy
```

### Rollback Model
```
POST /models/{version_id}/rollback
```

### Get Model Evaluations
```
GET /models/{version_id}/evaluations
```

### Get Statistics
```
GET /models/stats/summary
```

### Datasets

#### Create Dataset
```
POST /models/datasets?created_by=1
Content-Type: application/json

{
  "name": "Indian Birds v1",
  "version": "1.0",
  "description": "Training dataset for Indian bird species",
  "species_list": ["Pavo cristatus", "Eudynamys scolopaceus"],
  "call_types_list": ["contact_call", "alarm_call"],
  "train_split": 0.7,
  "val_split": 0.15,
  "test_split": 0.15,
  "split_strategy": "recording_level",
  "source_recordings": [1, 2, 3],
  "source_reference_recordings": [10, 11, 12]
}
```

#### List Datasets
```
GET /models/datasets?active_only=false
```

#### Get Dataset
```
GET /models/datasets/{id}
```

#### Approve Dataset
```
POST /models/datasets/{id}/approve?approved_by=1
```

### Training Jobs

#### Create Training Job
```
POST /models/training-jobs?created_by=1
Content-Type: application/json

{
  "dataset_id": 1,
  "model_name": "birdnet",
  "model_type": "classifier",
  "base_model_version_id": 5,
  "total_epochs": 50,
  "learning_rate": 0.001,
  "batch_size": 32,
  "optimizer": "adam",
  "loss_function": "cross_entropy",
  "training_config": {
    "augmentation": true,
    "mixup": 0.2
  }
}
```

#### List Training Jobs
```
GET /models/training-jobs?status=training
```

#### Get Training Job
```
GET /models/training-jobs/{id}
```

---

## WebSocket

### Connect
```
GET /ws/connect?token=<jwt_token>&client_type=dashboard
```

### Message Types

#### Client → Server

**Subscribe**
```json
{
  "type": "subscribe",
  "channels": ["detections", "microphones", "processing", "unknown_events", "system"]
}
```

**Unsubscribe**
```json
{
  "type": "unsubscribe",
  "channels": ["detections"]
}
```

**Ping**
```json
{
  "type": "ping"
}
```

#### Server → Client

**Welcome**
```json
{
  "type": "welcome",
  "connection_id": "dashboard_abc123",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Detection**
```json
{
  "type": "detection",
  "payload": {
    "detection_id": "det_20240115103000_1",
    "microphone_id": "PI-001-MIC-0",
    "zone_id": "ZONE-A",
    "species": [
      {
        "species_id": 1,
        "common_name": "Indian Peafowl",
        "scientific_name": "Pavo cristatus",
        "confidence": 0.87,
        "call_type": "contact_call"
      }
    ],
    "start_time": "2024-01-15T10:30:00Z",
    "duration_seconds": 2.5
  },
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Microphone Status**
```json
{
  "type": "microphone_status",
  "payload": {
    "microphone_id": "PI-001-MIC-0",
    "connection_status": "online",
    "stream_status": "active",
    "last_heartbeat": "2024-01-15T10:30:00Z"
  },
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Processing Progress**
```json
{
  "type": "processing_progress",
  "payload": {
    "job_id": "job_abc123",
    "status": "running",
    "current_stage": "feature_extraction",
    "progress_percent": 45.0,
    "stage_progress_percent": 60.0
  },
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Unknown Event**
```json
{
  "type": "unknown_event",
  "payload": {
    "event_id": "unk_20240115103000_1",
    "microphone_id": "PI-001-MIC-0",
    "zone_id": "ZONE-A",
    "confidence": 0.22,
    "top_matches": [
      {"species": "Indian Peafowl", "similarity": 0.45}
    ],
    "detected_at": "2024-01-15T10:30:00Z"
  },
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**System Health**
```json
{
  "type": "system_health",
  "payload": {
    "active_microphones": 4,
    "processing_queue_depth": 2,
    "storage_used_gb": 15.2,
    "cpu_percent": 35,
    "memory_percent": 60
  },
  "timestamp": "2024-01-15T10:30:00Z"
}
```

**Pong**
```json
{
  "type": "pong",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

---

## Error Codes

| Code | HTTP Status | Description |
|------|-------------|-------------|
| `VALIDATION_ERROR` | 422 | Request validation failed |
| `NOT_FOUND` | 404 | Resource not found |
| `UNAUTHORIZED` | 401 | Invalid or missing authentication |
| `FORBIDDEN` | 403 | Insufficient permissions |
| `CONFLICT` | 409 | Resource conflict (duplicate) |
| `PAYLOAD_TOO_LARGE` | 413 | Upload exceeds size limit |
| `INTERNAL_ERROR` | 500 | Server error |

---

## Rate Limits

- API: 1000 requests/minute per IP
- WebSocket: 100 messages/second per connection
- Upload: 2 GB per file, 10 GB/hour per user

---

## Webhooks (Planned)

Future versions will support webhook notifications for:
- New detections
- Unknown events
- Processing completion
- Microphone status changes