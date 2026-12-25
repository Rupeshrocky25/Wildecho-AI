import asyncio
import structlog
from typing import Dict, Set, List, Optional
from datetime import datetime
from fastapi import WebSocket, WebSocketDisconnect
import json

logger = structlog.get_logger(__name__)


class WebSocketManager:
    """Manage WebSocket connections for real-time updates."""

    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.subscriptions: Dict[str, Set[str]] = {}  # channel -> set of connection_ids
        self.connection_info: Dict[str, Dict] = {}  # connection_id -> info

    async def connect(self, websocket: WebSocket, connection_id: str, client_info: Optional[Dict] = None):
        """Accept a new WebSocket connection."""
        await websocket.accept()
        self.active_connections[connection_id] = websocket
        self.connection_info[connection_id] = {
            "connected_at": datetime.utcnow(),
            "client_info": client_info or {},
            "subscriptions": set(),
        }
        logger.info("websocket_connected", connection_id=connection_id, total=len(self.active_connections))

    def disconnect(self, connection_id: str):
        """Remove a WebSocket connection."""
        if connection_id in self.active_connections:
            del self.active_connections[connection_id]
        if connection_id in self.connection_info:
            # Remove from all subscriptions
            for channel in self.connection_info[connection_id].get("subscriptions", set()):
                if channel in self.subscriptions:
                    self.subscriptions[channel].discard(connection_id)
            del self.connection_info[connection_id]
        logger.info("websocket_disconnected", connection_id=connection_id, total=len(self.active_connections))

    async def subscribe(self, connection_id: str, channels: List[str]):
        """Subscribe a connection to channels."""
        if connection_id not in self.connection_info:
            return

        for channel in channels:
            if channel not in self.subscriptions:
                self.subscriptions[channel] = set()
            self.subscriptions[channel].add(connection_id)
            self.connection_info[connection_id]["subscriptions"].add(channel)

        logger.info("websocket_subscribed", connection_id=connection_id, channels=channels)

    async def unsubscribe(self, connection_id: str, channels: List[str]):
        """Unsubscribe a connection from channels."""
        if connection_id not in self.connection_info:
            return

        for channel in channels:
            if channel in self.subscriptions:
                self.subscriptions[channel].discard(connection_id)
            self.connection_info[connection_id]["subscriptions"].discard(channel)

        logger.info("websocket_unsubscribed", connection_id=connection_id, channels=channels)

    async def send_personal_message(self, connection_id: str, message: dict):
        """Send a message to a specific connection."""
        if connection_id in self.active_connections:
            try:
                await self.active_connections[connection_id].send_json(message)
            except Exception as e:
                logger.error("websocket_send_error", connection_id=connection_id, error=str(e))
                self.disconnect(connection_id)

    async def broadcast(self, channel: str, message: dict):
        """Broadcast a message to all connections subscribed to a channel."""
        if channel not in self.subscriptions:
            return

        dead_connections = []
        for connection_id in self.subscriptions[channel]:
            if connection_id in self.active_connections:
                try:
                    await self.active_connections[connection_id].send_json(message)
                except Exception as e:
                    logger.error("websocket_broadcast_error", connection_id=connection_id, error=str(e))
                    dead_connections.append(connection_id)

        # Clean up dead connections
        for conn_id in dead_connections:
            self.disconnect(conn_id)

    async def broadcast_to_all(self, message: dict):
        """Broadcast a message to all connected clients."""
        dead_connections = []
        for connection_id, websocket in self.active_connections.items():
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error("websocket_broadcast_all_error", connection_id=connection_id, error=str(e))
                dead_connections.append(connection_id)

        for conn_id in dead_connections:
            self.disconnect(conn_id)

    def get_connection_count(self) -> int:
        """Get total number of active connections."""
        return len(self.active_connections)

    def get_channel_subscribers(self, channel: str) -> int:
        """Get number of subscribers for a channel."""
        return len(self.subscriptions.get(channel, set()))


# Global instance
ws_manager = WebSocketManager()