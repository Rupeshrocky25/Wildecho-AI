import logging
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import get_session
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)

router = APIRouter()


@router.websocket("/connect")
async def websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
    client_type: Optional[str] = Query("dashboard"),
):
    """WebSocket endpoint for real-time updates."""
    import uuid
    connection_id = f"{client_type}_{uuid.uuid4().hex[:8]}"

    client_info = {
        "client_type": client_type,
        "token": token,
    }

    await ws_manager.connect(websocket, connection_id, client_info)

    try:
        # Send welcome message
        await ws_manager.send_personal_message(connection_id, {
            "type": "welcome",
            "connection_id": connection_id,
            "timestamp": datetime.utcnow().isoformat(),
        })

        # Keep connection alive and handle messages
        while True:
            data = await websocket.receive_json()
            await handle_websocket_message(connection_id, data)

    except WebSocketDisconnect:
        ws_manager.disconnect(connection_id)
    except Exception as e:
        logger.error("websocket_error", connection_id=connection_id, error=str(e))
        ws_manager.disconnect(connection_id)


async def handle_websocket_message(connection_id: str, data: dict):
    """Handle incoming WebSocket messages."""
    msg_type = data.get("type")

    if msg_type == "subscribe":
        channels = data.get("channels", [])
        await ws_manager.subscribe(connection_id, channels)
        await ws_manager.send_personal_message(connection_id, {
            "type": "subscribed",
            "channels": channels,
        })

    elif msg_type == "unsubscribe":
        channels = data.get("channels", [])
        await ws_manager.unsubscribe(connection_id, channels)
        await ws_manager.send_personal_message(connection_id, {
            "type": "unsubscribed",
            "channels": channels,
        })

    elif msg_type == "ping":
        await ws_manager.send_personal_message(connection_id, {
            "type": "pong",
            "timestamp": datetime.utcnow().isoformat(),
        })

    else:
        logger.warning("unknown_websocket_message", connection_id=connection_id, type=msg_type)


# Helper functions for broadcasting events
async def broadcast_detection(detection_data: dict):
    """Broadcast a new detection to subscribed clients."""
    await ws_manager.broadcast("detections", {
        "type": "detection",
        "payload": detection_data,
        "timestamp": datetime.utcnow().isoformat(),
    })


async def broadcast_microphone_status(mic_data: dict):
    """Broadcast microphone status change."""
    await ws_manager.broadcast("microphones", {
        "type": "microphone_status",
        "payload": mic_data,
        "timestamp": datetime.utcnow().isoformat(),
    })


async def broadcast_processing_progress(job_data: dict):
    """Broadcast processing job progress."""
    await ws_manager.broadcast("processing", {
        "type": "processing_progress",
        "payload": job_data,
        "timestamp": datetime.utcnow().isoformat(),
    })


async def broadcast_unknown_event(event_data: dict):
    """Broadcast new unknown event."""
    await ws_manager.broadcast("unknown_events", {
        "type": "unknown_event",
        "payload": event_data,
        "timestamp": datetime.utcnow().isoformat(),
    })


async def broadcast_system_health(health_data: dict):
    """Broadcast system health update."""
    await ws_manager.broadcast("system", {
        "type": "system_health",
        "payload": health_data,
        "timestamp": datetime.utcnow().isoformat(),
    })


