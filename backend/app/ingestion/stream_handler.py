import asyncio
import logging
import base64
import struct
from datetime import datetime
from typing import Dict, Any, Optional, Callable, Awaitable
from fastapi import WebSocket, WebSocketDisconnect

from app.ingestion.protocol import (
    MessageType, parse_message,
    RegisterMessage, HeartbeatMessage,
    StreamStartMessage, AudioChunkMessage, StreamEndMessage,
    RegisterAckMessage, HeartbeatAckMessage, AudioChunkAckMessage, ErrorMessage,
    AudioFormat,
)
from app.services.microphone_service import MicrophoneService
from app.services.analysis_service import AnalysisService
from app.websocket.manager import ws_manager
from app.database.base import async_session_maker
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

logger = structlog.get_logger(__name__)


class StreamHandler:
    """Handle incoming microphone streams."""

    def __init__(self):
        self.active_streams: Dict[str, Dict[str, Any]] = {}
        self.audio_buffers: Dict[str, bytearray] = {}
        self.buffer_lock = asyncio.Lock()

    async def handle_connection(self, websocket: WebSocket, connection_id: str):
        """Main connection handler."""
        try:
            async for message in websocket.iter_text():
                await self.process_message(websocket, connection_id, message)
        except WebSocketDisconnect:
            logger.info("stream_disconnected", connection_id=connection_id)
            await self.cleanup_connection(connection_id)
        except Exception as e:
            logger.error("stream_error", connection_id=connection_id, error=str(e))
            await self.cleanup_connection(connection_id)

    async def process_message(self, websocket: WebSocket, connection_id: str, message: str):
        """Process incoming message."""
        parsed = parse_message(message)
        if not parsed:
            await self.send_error(websocket, "INVALID_MESSAGE", "Failed to parse message")
            return

        msg_type = parsed.type

        if msg_type == MessageType.REGISTER:
            await self.handle_register(websocket, connection_id, parsed)
        elif msg_type == MessageType.HEARTBEAT:
            await self.handle_heartbeat(websocket, connection_id, parsed)
        elif msg_type == MessageType.STREAM_START:
            await self.handle_stream_start(websocket, connection_id, parsed)
        elif msg_type == MessageType.AUDIO_CHUNK:
            await self.handle_audio_chunk(websocket, connection_id, parsed)
        elif msg_type == MessageType.STREAM_END:
            await self.handle_stream_end(websocket, connection_id, parsed)
        else:
            await self.send_error(websocket, "UNKNOWN_MESSAGE_TYPE", f"Unknown message type: {msg_type}")

    async def handle_register(
        self, websocket: WebSocket, connection_id: str, msg: RegisterMessage
    ):
        """Handle device registration."""
        async with async_session_maker() as session:
            mic_service = MicrophoneService(session)

            # Authenticate device
            device = await mic_service.authenticate_device(msg.device_id, msg.auth_token)
            if not device:
                await self.send_error(websocket, "AUTH_FAILED", "Invalid device credentials")
                return

            # Update device heartbeat
            await mic_service.update_device_heartbeat(device.id)

            # Register/verify microphones
            assigned = []
            for mic_config in msg.microphones:
                # Check if microphone exists
                mic = await mic_service.get_microphone_by_uuid(mic_config.microphone_id)
                if not mic:
                    # Create new microphone registration
                    from app.schemas.microphone import MicrophoneCreate
                    mic_data = MicrophoneCreate(
                        microphone_id=mic_config.microphone_id,
                        device_id=device.id,
                        zone_id=1,  # Default zone - would be configured
                        name=mic_config.microphone_id,
                        channel_number=mic_config.channel_number,
                        sample_rate=mic_config.sample_rate,
                        channel_count=mic_config.channel_count,
                        audio_format=mic_config.audio_format.value,
                        gain_db=mic_config.gain_db,
                        location_metadata=mic_config.location_metadata or {},
                    )
                    mic = await mic_service.register_microphone(mic_data)

                # Update microphone status
                await mic_service.update_microphone_status(
                    mic.id,
                    connection_status="online",
                    stream_status="active",
                )
                await mic_service.update_microphone_heartbeat(mic.id)

                assigned.append({
                    "microphone_id": mic.microphone_id,
                    "internal_id": mic.id,
                    "zone_id": mic.zone_id,
                    "zone_name": mic.zone.name if mic.zone else "Unknown",
                })

            # Send acknowledgment
            ack = RegisterAckMessage(
                success=True,
                message="Device registered successfully",
                server_time=datetime.utcnow(),
                assigned_microphones=assigned,
            )
            await websocket.send_json(ack.model_dump(mode="json"))

            # Store connection info
            self.active_streams[connection_id] = {
                "device_id": device.id,
                "microphones": {m["microphone_id"]: m["internal_id"] for m in assigned},
                "registered_at": datetime.utcnow(),
            }

            # Broadcast microphone status
            for m in assigned:
                await ws_manager.broadcast("microphones", {
                    "type": "microphone_status",
                    "payload": {
                        "microphone_id": m["microphone_id"],
                        "connection_status": "online",
                        "stream_status": "active",
                    },
                    "timestamp": datetime.utcnow().isoformat(),
                })

    async def handle_heartbeat(
        self, websocket: WebSocket, connection_id: str, msg: HeartbeatMessage
    ):
        """Handle device heartbeat."""
        if connection_id not in self.active_streams:
            await self.send_error(websocket, "NOT_REGISTERED", "Device not registered")
            return

        stream_info = self.active_streams[connection_id]
        async with async_session_maker() as session:
            mic_service = MicrophoneService(session)

            # Update device heartbeat
            await mic_service.update_device_heartbeat(stream_info["device_id"])

            # Update microphone heartbeats
            for mic_id, internal_id in stream_info["microphones"].items():
                await mic_service.update_microphone_heartbeat(internal_id)

        # Send acknowledgment
        ack = HeartbeatAckMessage(
            server_time=datetime.utcnow(),
            config_update=None,
        )
        await websocket.send_json(ack.model_dump(mode="json"))

    async def handle_stream_start(
        self, websocket: WebSocket, connection_id: str, msg: StreamStartMessage
    ):
        """Handle stream start."""
        if connection_id not in self.active_streams:
            await self.send_error(websocket, "NOT_REGISTERED", "Device not registered")
            return

        stream_info = self.active_streams[connection_id]
        internal_mic_id = stream_info["microphones"].get(msg.microphone_id)
        if not internal_mic_id:
            await self.send_error(websocket, "UNKNOWN_MICROPHONE", "Microphone not registered")
            return

        # Initialize audio buffer
        buffer_key = f"{connection_id}:{msg.microphone_id}"
        self.audio_buffers[buffer_key] = bytearray()

        logger.info("stream_started", connection_id=connection_id, microphone_id=msg.microphone_id)

    async def handle_audio_chunk(
        self, websocket: WebSocket, connection_id: str, msg: AudioChunkMessage
    ):
        """Handle incoming audio chunk."""
        if connection_id not in self.active_streams:
            await self.send_error(websocket, "NOT_REGISTERED", "Device not registered")
            return

        stream_info = self.active_streams[connection_id]
        internal_mic_id = stream_info["microphones"].get(msg.microphone_id)
        if not internal_mic_id:
            await self.send_error(websocket, "UNKNOWN_MICROPHONE", "Microphone not registered")
            return

        # Decode audio data
        try:
            audio_data = base64.b64decode(msg.data)
        except Exception as e:
            await self.send_error(websocket, "INVALID_AUDIO_DATA", f"Failed to decode audio: {e}")
            return

        # Buffer audio data
        buffer_key = f"{connection_id}:{msg.microphone_id}"
        async with self.buffer_lock:
            if buffer_key in self.audio_buffers:
                self.audio_buffers[buffer_key].extend(audio_data)

        # Update microphone last audio received
        async with async_session_maker() as session:
            mic_service = MicrophoneService(session)
            await mic_service.update_microphone_heartbeat(internal_mic_id, audio_received=True)

        # Process buffered audio when we have enough
        await self.process_buffered_audio(connection_id, msg.microphone_id, internal_mic_id, msg)

        # Send acknowledgment
        ack = AudioChunkAckMessage(
            sequence=msg.sequence,
            received_at=datetime.utcnow(),
        )
        await websocket.send_json(ack.model_dump(mode="json"))

    async def process_buffered_audio(
        self,
        connection_id: str,
        microphone_id: str,
        internal_mic_id: int,
        msg: AudioChunkMessage,
    ):
        """Process buffered audio when we have enough data."""
        buffer_key = f"{connection_id}:{microphone_id}"
        async with self.buffer_lock:
            buffer = self.audio_buffers.get(buffer_key, bytearray())

        # Process when we have at least 2 seconds of audio
        samples_needed = msg.sample_rate * 2 * 2  # 2 seconds * 2 bytes per sample (PCM16)
        if len(buffer) >= samples_needed:
            # Extract chunk to process
            chunk_size = min(len(buffer), samples_needed)
            audio_chunk = bytes(buffer[:chunk_size])
            # Remove processed data from buffer
            async with self.buffer_lock:
                if buffer_key in self.audio_buffers:
                    self.audio_buffers[buffer_key] = self.audio_buffers[buffer_key][chunk_size:]

            # Process audio chunk
            await self.analyze_audio_chunk(
                connection_id, microphone_id, internal_mic_id,
                audio_chunk, msg.sample_rate, msg.channel_count, msg.timestamp
            )

    async def analyze_audio_chunk(
        self,
        connection_id: str,
        microphone_id: str,
        internal_mic_id: int,
        audio_data: bytes,
        sample_rate: int,
        channel_count: int,
        timestamp: datetime,
    ):
        """Analyze audio chunk for detections."""
        try:
            async with async_session_maker() as session:
                analysis_service = AnalysisService(session)

                # Convert bytes to numpy array
                import numpy as np
                if channel_count == 1:
                    audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                else:
                    audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                    audio_array = audio_array.reshape(-1, channel_count).mean(axis=1)

                # Run analysis
                detections = await analysis_service.process_live_audio(
                    internal_mic_id, audio_data, timestamp, 0
                )

                # Broadcast detections
                for detection in detections:
                    await ws_manager.broadcast("detections", {
                        "type": "detection",
                        "payload": detection,
                        "timestamp": datetime.utcnow().isoformat(),
                    })

        except Exception as e:
            logger.error("audio_analysis_error", connection_id=connection_id, error=str(e))

    async def handle_stream_end(
        self, websocket: WebSocket, connection_id: str, msg: StreamEndMessage
    ):
        """Handle stream end."""
        if connection_id not in self.active_streams:
            return

        stream_info = self.active_streams[connection_id]
        internal_mic_id = stream_info["microphones"].get(msg.microphone_id)
        if internal_mic_id:
            async with async_session_maker() as session:
                mic_service = MicrophoneService(session)
                await mic_service.update_microphone_status(
                    internal_mic_id,
                    stream_status="inactive",
                )

        # Clean up buffer
        buffer_key = f"{connection_id}:{msg.microphone_id}"
        async with self.buffer_lock:
            if buffer_key in self.audio_buffers:
                del self.audio_buffers[buffer_key]

        logger.info("stream_ended", connection_id=connection_id, microphone_id=msg.microphone_id)

    async def cleanup_connection(self, connection_id: str):
        """Clean up connection resources."""
        if connection_id in self.active_streams:
            stream_info = self.active_streams[connection_id]

            # Mark microphones as offline
            async with async_session_maker() as session:
                mic_service = MicrophoneService(session)
                for mic_id, internal_id in stream_info["microphones"].items():
                    await mic_service.mark_microphone_offline(internal_id)

                    # Broadcast status
                    await ws_manager.broadcast("microphones", {
                        "type": "microphone_status",
                        "payload": {
                            "microphone_id": mic_id,
                            "connection_status": "offline",
                            "stream_status": "inactive",
                        },
                        "timestamp": datetime.utcnow().isoformat(),
                    })

            # Clean up buffers
            async with self.buffer_lock:
                keys_to_remove = [k for k in self.audio_buffers.keys() if k.startswith(connection_id)]
                for key in keys_to_remove:
                    del self.audio_buffers[key]

            del self.active_streams[connection_id]

    async def send_error(self, websocket: WebSocket, code: str, message: str):
        """Send error message to client."""
        error = ErrorMessage(code=code, message=message)
        await websocket.send_json(error.model_dump(mode="json"))