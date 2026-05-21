from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import select

from app.core import db as db_core
from app.models import UserNpcMemoryRecord, UserNpcRelationshipRecord
from app.schemas.shake import ShakeGreetResponse, ShakeMatchResponse
from app.services.analytics_service import track_event
from app.services.character_runtime import unlock_contact
from app.services.discovery_tracking_service import mark_shake_greeted, record_shake_decision
from app.services.errors import ConflictError
from app.services.npc_definition_repository import list_npc_definitions
from app.services.npc_definition_service import create_runtime_npc_from_recommendation
from app.services.npc_service import get_npc_detail
from app.services.recommendation_service import recommend_npc_candidate


logger = logging.getLogger(__name__)

DEFAULT_USER_ID = "guest-local"
DAILY_SHAKE_LIMIT = 5


@dataclass
class ShakeState:
    day_key: str
    used_attempts: int = 0
    current_match_id: str = ""
    current_log_id: str = ""
    recent_npc_ids: list[str] = field(default_factory=list)


_SHAKE_STATE_BY_USER: dict[str, ShakeState] = {}


async def match_shake_npc() -> ShakeMatchResponse:
    state = _get_state(DEFAULT_USER_ID)
    _ensure_attempt_available(state)
    profile, strategy, match_reason, surprise_element, user_profile, source = await _select_match(
        exclude_ids=set(_recent_exclusions(state)),
    )
    _consume_attempt(state, profile.id)
    state.current_log_id = await record_shake_decision(
        npc_id=profile.id,
        strategy=strategy,
        source=source,
        user_profile=user_profile,
        decision={"match_reason": match_reason, "surprise_element": surprise_element},
        action="match",
    )
    logger.info(
        "[SHAKE] [INFO] user_id=%s | action=match | npc_id=%s | strategy=%s | used_attempts=%s | remaining_attempts=%s",
        DEFAULT_USER_ID,
        profile.id,
        strategy,
        state.used_attempts,
        _remaining_attempts(state),
    )
    await track_event(
        event_type="shake_match",
        npc_id=profile.id,
        session_id=profile.id,
        payload={"strategy": strategy, "recommendation_log_id": state.current_log_id},
    )
    return _build_match_response(
        profile=profile,
        strategy=strategy,
        match_reason=match_reason,
        surprise_element=surprise_element,
        state=state,
    )


async def skip_shake_npc(previous_npc_id: str) -> ShakeMatchResponse:
    state = _get_state(DEFAULT_USER_ID)
    _ensure_attempt_available(state)
    exclude_ids = set(_recent_exclusions(state))
    if previous_npc_id:
        exclude_ids.add(previous_npc_id)
    profile, strategy, match_reason, surprise_element, user_profile, source = await _select_match(exclude_ids=exclude_ids)
    _consume_attempt(state, profile.id)
    state.current_log_id = await record_shake_decision(
        npc_id=profile.id,
        strategy=strategy,
        source=source,
        user_profile=user_profile,
        decision={"match_reason": match_reason, "surprise_element": surprise_element, "previous_npc_id": previous_npc_id},
        action="skip",
    )
    logger.info(
        "[SHAKE] [INFO] user_id=%s | action=skip | previous_npc_id=%s | npc_id=%s | strategy=%s | used_attempts=%s | remaining_attempts=%s",
        DEFAULT_USER_ID,
        previous_npc_id,
        profile.id,
        strategy,
        state.used_attempts,
        _remaining_attempts(state),
    )
    await track_event(
        event_type="shake_skip",
        npc_id=profile.id,
        session_id=profile.id,
        payload={"previous_npc_id": previous_npc_id, "strategy": strategy, "recommendation_log_id": state.current_log_id},
    )
    return _build_match_response(
        profile=profile,
        strategy=strategy,
        match_reason=match_reason,
        surprise_element=surprise_element,
        state=state,
    )


async def greet_shake_npc(npc_id: str) -> ShakeGreetResponse:
    state = _get_state(DEFAULT_USER_ID)
    if state.current_match_id and state.current_match_id != npc_id and npc_id not in state.recent_npc_ids:
        raise ConflictError("Shake candidate has expired.")

    contact_summary, unlocked_now, starter_message = await unlock_contact(npc_id)

    recommendation_log_id = state.current_log_id
    state.current_match_id = ""
    await mark_shake_greeted(recommendation_log_id)
    state.current_log_id = ""
    logger.info(
        "[SHAKE] [INFO] user_id=%s | action=greet | npc_id=%s | unlocked_now=%s",
        DEFAULT_USER_ID,
        npc_id,
        unlocked_now,
    )
    await track_event(
        event_type="shake_greet",
        npc_id=npc_id,
        session_id=npc_id,
        payload={"recommendation_log_id": recommendation_log_id, "unlocked_now": unlocked_now},
    )
    return ShakeGreetResponse(
        contact=contact_summary,
        unlocked_now=unlocked_now,
        redirect_to=f"/chat/{npc_id}",
        welcome_message=starter_message,
    )


async def _select_match(*, exclude_ids: set[str]) -> tuple:
    available = [definition for definition in await list_npc_definitions() if definition.get("id") not in exclude_ids]
    if not available:
        available = await list_npc_definitions()
    result = await recommend_npc_candidate(exclude_npc_ids=exclude_ids)
    if result.decision.recommendation_type == "new" and result.decision.new_npc:
        created = await create_runtime_npc_from_recommendation(result.decision.new_npc)
        result.decision.npc_id = created.id
        result.decision.recommendation_type = "existing"
        profile = await get_npc_detail(created.id)
        signal_corpus = await _build_user_signal_corpus()
        return (
            profile,
            result.strategy,
            result.decision.match_reason or _match_reason(definition_from_profile(profile), signal_corpus),
            result.decision.surprise_element,
            result.user_profile.model_dump(mode="json"),
            result.source,
        )

    chosen = next((item for item in available if item.get("id") == result.decision.npc_id), None)
    if chosen is not None:
        profile = await get_npc_detail(str(chosen["id"]))
        signal_corpus = await _build_user_signal_corpus()
        return (
            profile,
            result.strategy,
            result.decision.match_reason or _match_reason(chosen, signal_corpus),
            result.decision.surprise_element,
            result.user_profile.model_dump(mode="json"),
            result.source,
        )

    strategy = "precision" if random.random() < 0.8 else "surprise"
    candidate = random.choice(available)
    profile = await get_npc_detail(str(candidate["id"]))
    surprise = "" if strategy == "precision" else f"{profile.name} 不是最直觉的一位，但这种反差感更容易带来意料之外的互动张力。"
    signal_corpus = await _build_user_signal_corpus()
    return (
        profile,
        strategy,
        _match_reason(candidate, signal_corpus),
        surprise,
        result.user_profile.model_dump(mode="json"),
        "fallback",
    )


def _build_match_response(
    *,
    profile,
    strategy: str,
    match_reason: str,
    surprise_element: str,
    state: ShakeState,
) -> ShakeMatchResponse:
    return ShakeMatchResponse(
        profile=profile,
        strategy=strategy,
        match_reason=match_reason,
        surprise_element=surprise_element,
        used_attempts=state.used_attempts,
        remaining_attempts=_remaining_attempts(state),
        daily_limit=DAILY_SHAKE_LIMIT,
        reset_at="次日 00:00",
    )


async def _build_user_signal_corpus() -> str:
    factory = db_core.get_session_factory()
    async with factory() as session:
        relations = (
            await session.scalars(
                select(UserNpcRelationshipRecord).where(
                    UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                    UserNpcRelationshipRecord.relationship_stage_code != "locked",
                )
            )
        ).all()
        parts: list[str] = []
        for relation in relations:
            memory = await session.scalar(
                select(UserNpcMemoryRecord).where(
                    UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
                    UserNpcMemoryRecord.npc_id == relation.npc_id,
                )
            )
            if not memory:
                continue
            if memory.memory_summary:
                parts.append(memory.memory_summary)
            parts.extend([str(item) for item in (memory.memory_entries_json or []) if str(item).strip()])
        return " ".join(part for part in parts if part).strip()


def _match_score(definition: dict[str, Any], signal_corpus: str) -> float:
    """基于 NPC topic_profile 与用户信号的词汇重叠度打分。

    不做关键词→语义的硬编码推断，仅计算数据层面的交集。
    """
    if not signal_corpus:
        return 0.0
    score = 0.0
    topic_profile = dict(definition.get("topic_profile_json") or {})
    for keyword in list(topic_profile.get("likes", [])) + list(topic_profile.get("expertise", [])):
        if keyword and keyword in signal_corpus:
            score += 2.0
    for keyword in list(topic_profile.get("dislikes", [])) + list(topic_profile.get("hard_boundaries", [])) + list(topic_profile.get("blind_spots", [])):
        if keyword and keyword in signal_corpus:
            score -= 0.8
    return score


def _match_reason(definition: dict[str, Any], signal_corpus: str) -> str:
    """生成匹配理由，优先使用 NPC 预设数据，不做关键词猜测。"""
    # 优先：NPC 定义中有预设的 response_hint
    preset_hint = str(definition.get("response_hint", "")).strip()
    if preset_hint:
        return preset_hint
    # 次优先：topic_profile 有交集时，说明交集来源
    topic_profile = dict(definition.get("topic_profile_json") or {})
    if signal_corpus:
        for keyword in list(topic_profile.get("likes", [])) + list(topic_profile.get("expertise", [])):
            if keyword and keyword in signal_corpus:
                name = str(definition.get("name", ""))
                return f"{name} 在“{keyword}”相关话题上更可能和你接上。"
    # 通用 fallback
    name = str(definition.get("name", ""))
    return f"{name} 和你的节奏可能会碰撞出意料之外的互动张力。"


def definition_from_profile(profile) -> dict[str, Any]:
    return {
        "id": profile.id,
        "name": profile.name,
        "occupation": profile.role,
        "social_presence": getattr(profile, "social_presence", ""),
        "topic_profile_json": getattr(profile, "topic_profile", {}) or {},
        "response_hint": getattr(profile, "response_hint", ""),
    }


def _ensure_attempt_available(state: ShakeState) -> None:
    if state.used_attempts >= DAILY_SHAKE_LIMIT:
        raise ConflictError("今日摇一摇次数已用尽。")


def _consume_attempt(state: ShakeState, npc_id: str) -> None:
    state.used_attempts += 1
    state.current_match_id = npc_id
    state.recent_npc_ids.append(npc_id)
    if len(state.recent_npc_ids) > 5:
        state.recent_npc_ids = state.recent_npc_ids[-5:]


def _recent_exclusions(state: ShakeState) -> list[str]:
    recent = list(state.recent_npc_ids[-3:])
    if state.current_match_id:
        recent.append(state.current_match_id)
    return recent


def _remaining_attempts(state: ShakeState) -> int:
    return max(0, DAILY_SHAKE_LIMIT - state.used_attempts)


def _get_state(user_id: str) -> ShakeState:
    day_key = datetime.now().strftime("%Y-%m-%d")
    state = _SHAKE_STATE_BY_USER.get(user_id)
    if state is None or state.day_key != day_key:
        state = ShakeState(day_key=day_key)
        _SHAKE_STATE_BY_USER[user_id] = state
    return state

