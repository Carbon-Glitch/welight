from __future__ import annotations

import logging

from app.services import discovery_tracking_repository


logger = logging.getLogger(__name__)
DEFAULT_USER_ID = "guest-local"


async def record_shake_decision(
    *,
    npc_id: str,
    strategy: str,
    source: str,
    user_profile: dict,
    decision: dict,
    action: str,
) -> str:
    try:
        recommendation_log_id = await discovery_tracking_repository.record_recommendation_log(
            user_id=DEFAULT_USER_ID,
            npc_id=npc_id,
            source=source,
            strategy=strategy,
            user_profile=user_profile,
            decision=decision,
        )
        shake_log_id = await discovery_tracking_repository.record_shake_log(
            user_id=DEFAULT_USER_ID,
            npc_id=npc_id,
            action=action,
            strategy=strategy,
            greeted=False,
            payload={"recommendation_log_id": recommendation_log_id, "decision": dict(decision)},
        )
        logger.info(
            "[DISCOVERY] [INFO] user_id=%s | action=%s | npc_id=%s | strategy=%s | recommendation_log_id=%s | shake_log_id=%s",
            DEFAULT_USER_ID,
            action,
            npc_id,
            strategy,
            recommendation_log_id,
            shake_log_id,
        )
        return shake_log_id
    except Exception:
        logger.exception(
            "[DISCOVERY] [ERROR] user_id=%s | action=%s | npc_id=%s | strategy=%s",
            DEFAULT_USER_ID,
            action,
            npc_id,
            strategy,
        )
        return ""


async def mark_shake_greeted(log_id: str) -> None:
    if not log_id:
        return
    try:
        await discovery_tracking_repository.mark_shake_log_greeted(log_id)
    except Exception:
        logger.exception("[DISCOVERY] [ERROR] action=mark_greeted | shake_log_id=%s", log_id)
