from __future__ import annotations

import logging

from app.schemas.analytics import AnalyticsEventResponse
from app.services import analytics_repository
from app.services.discovery_tracking_repository import update_recommendation_feedback


logger = logging.getLogger(__name__)
DEFAULT_USER_ID = "guest-local"


async def track_event(*, event_type: str, npc_id: str, session_id: str, payload: dict) -> AnalyticsEventResponse:
    try:
        event_id = await analytics_repository.record_analytics_event(
            user_id=DEFAULT_USER_ID,
            event_type=event_type,
            npc_id=npc_id,
            session_id=session_id,
            payload=payload,
        )
        await _apply_feedback_if_needed(event_type=event_type, npc_id=npc_id, payload=payload)
        logger.info(
            "[ANALYTICS] [INFO] user_id=%s | event_type=%s | npc_id=%s | session_id=%s | accepted=%s",
            DEFAULT_USER_ID,
            event_type,
            npc_id or "-",
            session_id or "-",
            True,
        )
        return AnalyticsEventResponse(accepted=True, event_id=event_id)
    except Exception:
        logger.exception(
            "[ANALYTICS] [ERROR] user_id=%s | event_type=%s | npc_id=%s | session_id=%s",
            DEFAULT_USER_ID,
            event_type,
            npc_id or "-",
            session_id or "-",
        )
        return AnalyticsEventResponse(accepted=False, event_id="")


async def _apply_feedback_if_needed(*, event_type: str, npc_id: str, payload: dict) -> None:
    feedback_status = _feedback_status_for_event(event_type)
    if not feedback_status:
        return
    recommendation_log_id = str(payload.get("recommendation_log_id", "")).strip()
    await update_recommendation_feedback(
        log_id=recommendation_log_id,
        user_id=DEFAULT_USER_ID,
        npc_id=npc_id,
        feedback_status=feedback_status,
    )


def _feedback_status_for_event(event_type: str) -> str:
    positive = {
        "recommendation_accept",
        "shake_greet",
        "npc_unlock",
        "conversation_engaged",
        "channel_dwell_long",
    }
    negative = {
        "recommendation_reject",
        "shake_skip",
        "channel_quick_swipe",
    }
    if event_type in positive:
        return "positive"
    if event_type in negative:
        return "negative"
    return ""
