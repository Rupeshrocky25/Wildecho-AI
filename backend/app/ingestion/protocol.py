import json
import base64
from datetime import datetime
from typing import Dict, Any, Optional, Literal
from pydantic import BaseModel, Field
from enum import Enum


class MessageType(str, Enum):
    # Device lifecycle
    REGISTER = "register"
    REGISTER_ACK = "register_ack"
    HEARTBEAT = "heartbeat"
    HEARTBEAT_ACK = "heartbeat_ack"
    DISCONNECT = "disconnect"

    # Audio streaming
    AUDIO_CHUNK = "audio_chunk"
    AUDIO_CHUNK_ACK = "audio_chunk_ack"
    STREAM_START = "stream_start"
    STREAM_END = "stream_end"

    # Control
    CONFIG_UPDATE = "config_update"
    COMMAND = "command"
    COMMAND_RESPONSE = "command_response"

    # Errors
    ERROR = "error"


class AudioFormat(str, Enum):
    PCM16 = "pcm16"
    PCM24 = "pcm24"
    PCM32 = "pcm32"
    FLOAT32 = "float32"
    OPUS = "opus"
    FLAC = "flac"


class RegisterMessage(BaseModel):
    type: Literal[MessageType.REGISTER] = MessageType.REGISTER
    device_id: str
    auth_token: str
    microphones: list["MicrophoneConfig"]
    firmware_version: Optional[str] = None
    hardware_info: Optional[Dict[str, Any]] = None


class MicrophoneConfig(BaseModel):
    microphone_id: str
    channel_number: int
    sample_rate: int = 22050
    channel_count: int = 1
    audio_format: AudioFormat = AudioFormat.PCM16
    gain_db: float = 0.0
    location_metadata: Optional[Dict[str, Any]] = None


class RegisterAckMessage(BaseModel):
    type: Literal[MessageType.REGISTER_ACK] = MessageType.REGISTER_ACK
    success: bool
    message: Optional[str] = None
    server_time: datetime
    assigned_microphones: Optional[list["AssignedMicrophone"]] = None


class AssignedMicrophone(BaseModel):
    microphone_id: str
    internal_id: int
    zone_id: int
    zone_name: str


class HeartbeatMessage(BaseModel):
    type: Literal[MessageType.HEARTBEAT] = MessageType.HEARTBEAT
    device_id: str
    timestamp: datetime
    status: Dict[str, Any] = Field(default_factory=dict)


class HeartbeatAckMessage(BaseModel):
    type: Literal[MessageType.HEARTBEAT_ACK] = MessageType.HEARTBEAT_ACK
    server_time: datetime
    config_update: Optional[Dict[str, Any]] = None


class StreamStartMessage(BaseModel):
    type: Literal[MessageType.STREAM_START] = MessageType.STREAM_START
    microphone_id: str
    sequence: int
    timestamp: datetime
    sample_rate: int
    channel_count: int
    audio_format: AudioFormat
    duration_seconds: Optional[float] = None


class AudioChunkMessage(BaseModel):
    type: Literal[MessageType.AUDIO_CHUNK] = MessageType.AUDIO_CHUNK
    microphone_id: str
    sequence: int
    timestamp: datetime
    sample_rate: int
    channel_count: int
    audio_format: AudioFormat
    data: str  # Base64 encoded audio data
    is_final: bool = False


class AudioChunkAckMessage(BaseModel):
    type: Literal[MessageType.AUDIO_CHUNK_ACK] = MessageType.AUDIO_CHUNK_ACK
    sequence: int
    received_at: datetime


class StreamEndMessage(BaseModel):
    type: Literal[MessageType.STREAM_END] = MessageType.STREAM_END
    microphone_id: str
    last_sequence: int
    timestamp: datetime
    reason: Optional[str] = None


class ErrorMessage(BaseModel):
    type: Literal[MessageType.ERROR] = MessageType.ERROR
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None


class CommandMessage(BaseModel):
    type: Literal[MessageType.COMMAND] = MessageType.COMMAND
    command: str
    params: Dict[str, Any] = Field(default_factory=dict)
    request_id: str


class CommandResponseMessage(BaseModel):
    type: Literal[MessageType.COMMAND_RESPONSE] = MessageType.COMMAND_RESPONSE
    request_id: str
    success: bool
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


# Union type for all messages
AnyMessage = (
    RegisterMessage | RegisterAckMessage |
    HeartbeatMessage | HeartbeatAckMessage |
    StreamStartMessage | AudioChunkMessage | AudioChunkAckMessage | StreamEndMessage |
    ErrorMessage | CommandMessage | CommandResponseMessage
)


def encode_audio(data: bytes) -> str:
    """Encode audio data as base64."""
    return base64.b64encode(data).decode("ascii")


def decode_audio(data: str) -> bytes:
    """Decode base64 audio data."""
    return base64.b64decode(data)


def create_audio_chunk_message(
    microphone_id: str,
    sequence: int,
    timestamp: datetime,
    sample_rate: int,
    channel_count: int,
    audio_format: AudioFormat,
    audio_data: bytes,
    is_final: bool = False,
) -> AudioChunkMessage:
    """Create an audio chunk message."""
    return AudioChunkMessage(
        microphone_id=microphone_id,
        sequence=sequence,
        timestamp=timestamp,
        sample_rate=sample_rate,
        channel_count=channel_count,
        audio_format=audio_format,
        data=encode_audio(audio_data),
        is_final=is_final,
    )


def parse_message(data: str) -> Optional[AnyMessage]:
    """Parse a JSON message string into a message model."""
    try:
        msg_dict = json.loads(data)
        msg_type = msg_dict.get("type")

        type_map = {
            MessageType.REGISTER: RegisterMessage,
            MessageType.HEARTBEAT: HeartbeatMessage,
            MessageType.STREAM_START: StreamStartMessage,
            MessageType.AUDIO_CHUNK: AudioChunkMessage,
            MessageType.STREAM_END: StreamEndMessage,
            MessageType.COMMAND: CommandMessage,
        }

        if msg_type in type_map:
            return type_map[msg_type](**msg_dict)
    except Exception as e:
        logging.getLogger(__name__).error(f"Failed to parse message: {e}")

    return None


# Example usage for hardware team
EXAMPLE_DEVICE_CONFIG = {
    "device_id": "PI-001",
    "auth_token": "your-auth-token-here",
    "firmware_version": "1.0.0",
    "hardware_info": {
        "model": "Raspberry Pi 4 Model B",
        "audio_hat": "ReSpeaker 4-Mic Array",
        "os": "Raspberry Pi OS Lite",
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
                "orientation_deg": 0,
            }
        },
        {
            "microphone_id": "PI-001-MIC-1",
            "channel_number": 1,
            "sample_rate": 22050,
            "channel_count": 1,
            "audio_format": "pcm16",
            "gain_db": 0.0,
            "location_metadata": {
                "zone": "ZONE-A",
                "height_m": 2.5,
                "orientation_deg": 90,
            }
        },
    ],
}

EXAMPLE_PYTHON_CLIENT = '''
import asyncio
import websockets
import json
import base64
import sounddevice as sd
import numpy as np
from datetime import datetime

DEVICE_ID = "PI-001"
AUTH_TOKEN = "your-auth-token-here"
WS_URL = "ws://your-server:8000/api/v1/ws/connect"

async def send_audio():
    async with websockets.connect(WS_URL) as ws:
        # Register device
        register_msg = {
            "type": "register",
            "device_id": DEVICE_ID,
            "auth_token": AUTH_TOKEN,
            "microphones": [
                {
                    "microphone_id": "PI-001-MIC-0",
                    "channel_number": 0,
                    "sample_rate": 22050,
                    "channel_count": 1,
                    "audio_format": "pcm16",
                    "gain_db": 0.0,
                }
            ],
        }
        await ws.send(json.dumps(register_msg))
        response = await ws.recv()
        print(f"Register response: {response}")

        # Start streaming
        mic_id = "PI-001-MIC-0"
        sequence = 0

        def audio_callback(indata, frames, time, status):
            nonlocal sequence
            if status:
                print(f"Audio status: {status}")

            # Convert to PCM16
            audio_data = (indata * 32767).astype(np.int16).tobytes()

            msg = {
                "type": "audio_chunk",
                "microphone_id": mic_id,
                "sequence": sequence,
                "timestamp": datetime.utcnow().isoformat(),
                "sample_rate": 22050,
                "channel_count": 1,
                "audio_format": "pcm16",
                "data": base64.b64encode(audio_data).decode("ascii"),
            }
            asyncio.create_task(ws.send(json.dumps(msg)))
            sequence += 1

        # Start audio stream
        with sd.InputStream(
            callback=audio_callback,
            channels=1,
            samplerate=22050,
            blocksize=1024,
            dtype=np.float32,
        ):
            # Keep running
            while True:
                await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(send_audio())
'''