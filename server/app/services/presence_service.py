from __future__ import annotations

from datetime import datetime, timedelta
from typing import Mapping, Optional


def derive_presence_snapshot(
    *,
    state: Mapping[str, float],
    unread_count: int,
    has_pending_proactive: bool,
    last_interaction_fit: str,
    recent_npc_message_at: Optional[datetime],
) -> dict[str, str]:
    online_status = _derive_online_status(
        state=state,
        unread_count=unread_count,
        has_pending_proactive=has_pending_proactive,
        last_interaction_fit=last_interaction_fit,
        recent_npc_message_at=recent_npc_message_at,
    )
    mood = _derive_mood(state=state, last_interaction_fit=last_interaction_fit, online_status=online_status)
    return {"online_status": online_status, "mood": mood}


def _derive_online_status(
    *,
    state: Mapping[str, float],
    unread_count: int,
    has_pending_proactive: bool,
    last_interaction_fit: str,
    recent_npc_message_at: Optional[datetime],
) -> str:
    availability = state["availability"]
    cortisol = state["cortisol"]
    trust = state["trust"]
    dopamine = state["dopamine"]
    fear_of_loss = state["fear_of_loss"]

    if unread_count > 0 and recent_npc_message_at and datetime.now() - recent_npc_message_at <= timedelta(minutes=6):
        return "刚刚找你"

    if has_pending_proactive and (availability >= 0.42 or fear_of_loss >= 0.22):
        return "等你回"

    if last_interaction_fit == "TRIGGER" or cortisol >= 0.62:
        return "神隐"

    if availability <= 0.2 or (cortisol >= 0.48 and trust <= 0.28):
        return "忙碌"

    if availability <= 0.32 or trust <= 0.24:
        return "潜水"

    if dopamine >= 0.58 or (availability >= 0.54 and last_interaction_fit == "GOOD"):
        return "在线"

    return "离开中"


def _derive_mood(*, state: Mapping[str, float], last_interaction_fit: str, online_status: str) -> str:
    dopamine = state["dopamine"]
    cortisol = state["cortisol"]
    serotonin = state["serotonin"]
    oxytocin = state["oxytocin"]
    fear_of_loss = state["fear_of_loss"]

    if online_status == "刚刚找你":
        return "📨"
    if last_interaction_fit == "GOOD" and dopamine >= 0.58:
        return "🔥"
    if cortisol >= 0.6:
        return "🫥"
    if fear_of_loss >= 0.3:
        return "👀"
    if oxytocin >= 0.42:
        return "🫶"
    if serotonin >= 0.55:
        return "🎧"
    return "☁️"
