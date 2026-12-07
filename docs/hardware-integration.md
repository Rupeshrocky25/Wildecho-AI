# WildEcho AI - Hardware Integration Guide

## Overview

This document describes the protocol for integrating Raspberry Pi-based audio recording devices with the WildEcho AI platform.

## Architecture

```
Raspberry Pi Devices          Network          WildEcho AI Server
┌─────────────────┐          WebSocket         ┌─────────────────┐
│  Microphone 0   │ ◄────────────────────────► │  Ingestion Svc  │
│  Microphone 1   │      Audio Stream          │  (WebSocket)    │
│  Microphone 2   │                            │                 │
│  Microphone 3   │                            │  Audio Proc.    │
└─────────────────┘                            │  Recognition    │
       │                                       │  Database       │
       ▼                                       └─────────────────┘
  Audio Capture
```

## Connection Protocol

### WebSocket Endpoint

```
ws://your-server:8000/api/v1/ws/connect?token=<auth_token>&client_type=device
```

### Message Format

All messages are JSON with a `type` field.

## Message Types

### 1. Device Registration

**Device → Server**

```json
{
  "type": "register",
  "device_id": "PI-001",
  "auth_token": "your-device-auth-token",
  "firmware_version": "1.0.0",
  "hardware_info": {
    "model": "Raspberry Pi 4 Model B",
    "audio_hat": "ReSpeaker 4-Mic Array",
    "os": "Raspberry Pi OS Lite"
  },
  "microphones": [
    {
      "microphone_id": "PI-001-MIC-0",
      "channel_number": 0,
      "sample_rate": 22050,
      "channel_count": 1,
      "audio_format": "pcm16",
      "gain_db": 0.0,
      "location_metadata": {
        "zone": "ZONE-A",
        "height_m": 2.5,
        "orientation_deg": 0
      }
    }
  ]
}
```

**Server → Device (Success)**

```json
{
  "type": "register_ack",
  "success": true,
  "message": "Device registered successfully",
  "server_time": "2024-01-15T10:30:00Z",
  "assigned_microphones": [
    {
      "microphone_id": "PI-001-MIC-0",
      "internal_id": 1,
      "zone_id": 1,
      "zone_name": "Forest Zone A"
    }
  ]
}
```

**Server → Device (Failure)**

```json
{
  "type": "register_ack",
  "success": false,
  "message": "Invalid device credentials",
  "server_time": "2024-01-15T10:30:00Z"
}
```

### 2. Heartbeat

**Device → Server** (every 30 seconds)

```json
{
  "type": "heartbeat",
  "device_id": "PI-001",
  "timestamp": "2024-01-15T10:30:00Z",
  "status": {
    "cpu_temp": 45.2,
    "memory_usage_mb": 512,
    "disk_usage_percent": 45,
    "wifi_signal_dbm": -55
  }
}
```

**Server → Device**

```json
{
  "type": "heartbeat_ack",
  "server_time": "2024-01-15T10:30:00Z",
  "config_update": null
}
```

### 3. Audio Stream Start

**Device → Server**

```json
{
  "type": "stream_start",
  "microphone_id": "PI-001-MIC-0",
  "sequence": 0,
  "timestamp": "2024-01-15T10:30:00.000Z",
  "sample_rate": 22050,
  "channel_count": 1,
  "audio_format": "pcm16",
  "duration_seconds": null
}
```

### 4. Audio Chunk

**Device → Server** (continuous stream)

```json
{
  "type": "audio_chunk",
  "microphone_id": "PI-001-MIC-0",
  "sequence": 1,
  "timestamp": "2024-01-15T10:30:00.100Z",
  "sample_rate": 22050,
  "channel_count": 1,
  "audio_format": "pcm16",
  "data": "<base64_encoded_pcm16_data>",
  "is_final": false
}
```

**Server → Device** (acknowledgment)

```json
{
  "type": "audio_chunk_ack",
  "sequence": 1,
  "received_at": "2024-01-15T10:30:00.101Z"
}
```

### 5. Audio Stream End

**Device → Server**

```json
{
  "type": "stream_end",
  "microphone_id": "PI-001-MIC-0",
  "last_sequence": 1500,
  "timestamp": "2024-01-15T10:35:00.000Z",
  "reason": "scheduled_restart"
}
```

### 6. Error Messages

**Server → Device**

```json
{
  "type": "error",
  "code": "INVALID_AUDIO_DATA",
  "message": "Failed to decode audio: invalid base64",
  "details": {}
}
```

## Audio Format Requirements

| Parameter | Value |
|-----------|-------|
| Sample Rate | 22050 Hz (recommended) |
| Channels | 1 (mono per microphone) |
| Format | PCM 16-bit signed integer |
| Encoding | Base64 in JSON |
| Chunk Size | ~1024 samples (~46ms) |
| Max Message Size | 10 MB |

## Python Client Example

See `backend/app/ingestion/protocol.py` for the complete `EXAMPLE_PYTHON_CLIENT` code.

Key requirements:
- Use `sounddevice` or `pyaudio` for audio capture
- Convert to PCM16: `(audio * 32767).astype(np.int16).tobytes()`
- Base64 encode: `base64.b64encode(pcm_data).decode('ascii')`
- Send chunks at regular intervals (matching blocksize/sample_rate)

## Device Configuration

### Required Settings

1. **Device ID**: Unique identifier (e.g., `PI-001`)
2. **Auth Token**: Pre-shared secret from server admin
3. **Microphone IDs**: Unique per microphone (e.g., `PI-001-MIC-0`)

### Optional Settings

- `gain_db`: Microphone gain adjustment
- `location_metadata`: Zone, height, orientation for localization

## Network Requirements

- Stable WiFi/Ethernet connection
- WebSocket connectivity to server (port 8000)
- Ability to handle reconnection (exponential backoff)
- Minimum 1 Mbps upload per microphone stream

## Troubleshooting

### Connection Refused
- Check server IP and port
- Verify firewall allows WebSocket traffic
- Ensure server is running: `docker-compose ps`

### Authentication Failed
- Verify `device_id` and `auth_token` match server registry
- Check device is registered in WildEcho admin panel

### Audio Not Processing
- Verify sample rate matches configuration (22050 Hz)
- Check base64 encoding is correct
- Ensure chunk size is reasonable (< 10MB)

### Microphone Shows Offline
- Heartbeat interval must be ≤ 30 seconds
- Check network latency
- Verify device sends heartbeats even when not streaming

## Server-Side Device Registration

```bash
# Register device via API
curl -X POST http://localhost:8000/api/v1/microphones/devices \
  -H "Content-Type: application/json" \
  -d '{
    "device_id": "PI-001",
    "name": "Raspberry Pi 4 - Zone A",
    "device_type": "raspberry_pi",
    "firmware_version": "1.0.0",
    "auth_token": "secure-random-token-here"
  }'

# Register microphones
curl -X POST http://localhost:8000/api/v1/microphones \
  -H "Content-Type: application/json" \
  -d '{
    "microphone_id": "PI-001-MIC-0",
    "device_id": 1,
    "zone_id": 1,
    "name": "PI-001-MIC-0",
    "channel_number": 0,
    "sample_rate": 22050,
    "channel_count": 1,
    "audio_format": "pcm16"
  }'
```

## Monitoring

Check device status:
```bash
# List all microphones
curl http://localhost:8000/api/v1/microphones

# Get specific microphone status
curl http://localhost:8000/api/v1/microphones/1/status

# View real-time detections
curl http://localhost:8000/api/v1/detections/recent
```

## Security Considerations

1. Use strong auth tokens (32+ random characters)
2. Rotate tokens periodically
3. Use TLS/WSS in production
4. Restrict network access to WebSocket port
5. Validate all incoming audio data