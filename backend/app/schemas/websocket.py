from datetime import datetime
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field


class WSMessage(BaseModel):
    type: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: Dict[str, Any] = Field(default_factory=dict)


class WSDetectionMessage(BaseModel):
    type: Literal["detection"] = "detection"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: Dict[str, Any]


class WSMicrophoneStatusMessage(BaseModel):
    type: Literal["microphone_status"] = "microphone_status"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: Dict[str, Any]


class WSProcessingProgressMessage(BaseModel):
    type: Literal["processing_progress"] = "processing_progress"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: Dict[str, Any]


class WSUnknownEventMessage(BaseModel):
    type: Literal["unknown_event"] = "unknown_event"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: Dict[str, Any]


class WSSystemHealthMessage(BaseModel):
    type: Literal["system_health"] = "system_health"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: Dict[str, Any]


class WSAuthMessage(BaseModel):
    type: Literal["auth"] = "auth"
    token: str


class WSAuthResponse(BaseModel):
    type: Literal["auth_response"] = "auth_response"
    success: bool
    message: Optional[str] = None


class WSSubscribeMessage(BaseModel):
    type: Literal["subscribe"] = "subscribe"
    channels: List[str]


class WSUnsubscribeMessage(BaseModel):
    type: Literal["unsubscribe"] = "unsubscribe"
    channels: List[str]


class WSPingMessage(BaseModel):
    type: Literal["ping"] = "ping"


class WSPongMessage(BaseModel):
    type: Literal["pong"] = "pong"