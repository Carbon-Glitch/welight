from __future__ import annotations

from fastapi import APIRouter

from app.schemas.analytics import AnalyticsEventRequest, AnalyticsEventResponse
from app.services.analytics_service import track_event

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.post("/events", response_model=AnalyticsEventResponse)
async def events(payload: AnalyticsEventRequest) -> AnalyticsEventResponse:
    return await track_event(
        event_type=payload.event_type.strip(),
        npc_id=payload.npc_id.strip(),
        session_id=payload.session_id.strip(),
        payload=payload.payload,
    )
