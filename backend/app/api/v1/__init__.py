from fastapi import APIRouter

from app.api.v1 import recordings, species, detections, unknown_events, microphones, analysis, library, models, websocket, auth

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(recordings.router, prefix="/recordings", tags=["recordings"])
api_router.include_router(species.router, prefix="/species", tags=["species"])
api_router.include_router(detections.router, prefix="/detections", tags=["detections"])
api_router.include_router(unknown_events.router, prefix="/unknown-events", tags=["unknown-events"])
api_router.include_router(microphones.router, prefix="/microphones", tags=["microphones"])
api_router.include_router(analysis.router, prefix="/analysis", tags=["analysis"])
api_router.include_router(library.router, prefix="/library", tags=["library"])
api_router.include_router(models.router, prefix="/models", tags=["models"])
api_router.include_router(websocket.router, prefix="/ws", tags=["websocket"])