from __future__ import annotations

import hashlib
import json
import logging
import random
from typing import Iterable, Optional

from sqlalchemy import select

from app.core import db as db_core
from app.models import UserNpcMemoryRecord, UserNpcRelationshipRecord
from app.core.config import get_settings
from app.schemas.recommendation import (
    AttachmentStyleSnapshot,
    CoreNeedSnapshot,
    DefenseMechanismSnapshot,
    EmotionalGapSnapshot,
    RecommendationDecision,
    RecommendationResult,
    RecommendedApproachSnapshot,
    RelationshipPatternSnapshot,
    SurfaceBehaviorSnapshot,
    UserProfileInference,
    VulnerabilityPointsSnapshot,
)
from app.services import analytics_repository
from app.services.llm_adapter import llm_adapter
from app.services.npc_definition_repository import list_npc_definitions
from app.services.prompt_loader import load_prompt
from app.services.recommendation_cache_service import get_cached_json, set_cached_json


logger = logging.getLogger(__name__)
DEFAULT_USER_ID = "guest-local"
PROFILE_PROMPT = load_prompt("recommendation/user_profile_inference.txt", fallback="你是用户画像推断 agent，输出 JSON。")
MATCH_PROMPT = load_prompt("recommendation/match_or_generate.txt", fallback="你是 NPC 匹配 agent，输出 JSON。")


async def infer_user_profile(*, force_refresh: bool = False) -> UserProfileInference:
    payload = await _build_user_signal_payload()
    cache_key = _cache_key("recommendation:user_profile", payload)
    if not force_refresh:
        cached = await get_cached_json(cache_key)
        if cached:
            return _parse_user_profile(cached)

    result = await _infer_user_profile_once(payload)
    await set_cached_json(cache_key, result.model_dump(mode="json"))
    return result


async def recommend_npc_candidate(
    *,
    strategy_override: Optional[str] = None,
    exclude_npc_ids: Iterable[str] = (),
    force_refresh: bool = False,
) -> RecommendationResult:
    user_profile = await infer_user_profile(force_refresh=force_refresh)
    strategy = strategy_override or _choose_strategy(await _build_user_signal_payload())
    candidate_pool = await _candidate_payloads(exclude_npc_ids)
    payload = {
        "strategy": strategy,
        "exclude_npc_ids": list(exclude_npc_ids),
        "user_profile": user_profile.model_dump(mode="json"),
        "candidates": candidate_pool,
    }
    cache_key = _cache_key(f"recommendation:decision:{strategy}", payload)
    if not force_refresh:
        cached = await get_cached_json(cache_key)
        if cached:
            return RecommendationResult(
                strategy=strategy,
                source="cache",
                user_profile=user_profile,
                decision=_parse_recommendation_decision(cached.get("decision", cached)),
            )

    decision_payload = await _infer_recommendation_once(payload)
    await set_cached_json(cache_key, {"decision": decision_payload.model_dump(mode="json")})
    return RecommendationResult(
        strategy=strategy,
        source="llm",
        user_profile=user_profile,
        decision=decision_payload,
    )


async def _build_user_signal_payload() -> dict:
    memory_summaries: list[str] = []
    user_facts: list[str] = []
    recent_memories: list[str] = []
    ta_perceptions: list[str] = []
    try:
        factory = db_core.get_session_factory()
        async with factory() as session:
            unlocked_relations = (
                await session.scalars(
                    select(UserNpcRelationshipRecord).where(
                        UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                        UserNpcRelationshipRecord.relationship_stage_code != "locked",
                    )
                )
            ).all()
            for relation in unlocked_relations:
                memory = await session.scalar(
                    select(UserNpcMemoryRecord).where(
                        UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
                        UserNpcMemoryRecord.npc_id == relation.npc_id,
                    )
                )
                if memory is None:
                    continue
                if memory.memory_summary:
                    memory_summaries.append(memory.memory_summary)
                user_facts.extend([str(item) for item in (memory.memory_entries_json or []) if str(item).strip()])
                recent_memories.extend([str(item) for item in (memory.memory_entries_json or []) if str(item).strip()])
                if memory.ta_perception:
                    ta_perceptions.append(memory.ta_perception)
    except Exception:
        logger.exception("[RECOMMENDATION] [ERROR] action=load_memory_signals | user_id=%s", DEFAULT_USER_ID)

    analytics_events: list[dict] = []
    try:
        analytics_events = await analytics_repository.list_recent_analytics_events(user_id=DEFAULT_USER_ID, limit=20)
    except Exception:
        logger.exception("[RECOMMENDATION] [ERROR] action=load_analytics | user_id=%s", DEFAULT_USER_ID)

    return {
        "memory_summaries": memory_summaries[:8],
        "user_facts": user_facts[:12],
        "recent_memories": recent_memories[:12],
        "ta_perceptions": ta_perceptions[:8],
        "analytics_events": analytics_events[:20],
    }


async def _infer_user_profile_once(signal_payload: dict) -> UserProfileInference:
    samples = max(1, int(get_settings().recommendation_self_consistency_samples))
    results: list[UserProfileInference] = []
    for _ in range(samples):
        payload = await llm_adapter.agenerate_structured_json(
            task_name="recommendation_user_profile",
            system_prompt=PROFILE_PROMPT,
            user_payload=signal_payload,
            max_output_tokens=get_settings().minimax_summary_max_output_tokens,
            temperature=0.7,
        )
        if isinstance(payload, dict):
            results.append(_parse_user_profile(payload))
    if results:
        return results[0]
    return _fallback_user_profile(signal_payload)


async def _infer_recommendation_once(payload: dict) -> RecommendationDecision:
    result = await llm_adapter.agenerate_structured_json(
        task_name="recommendation_match",
        system_prompt=MATCH_PROMPT,
        user_payload=payload,
        max_output_tokens=get_settings().minimax_summary_max_output_tokens,
        temperature=0.8,
    )
    if isinstance(result, dict):
        decision = _parse_recommendation_decision(result)
        if decision.recommendation_type == "existing" and decision.npc_id:
            return decision
        if decision.recommendation_type == "new" and decision.new_npc:
            return decision
    return _fallback_recommendation(payload)


# ---- 可配置策略阈值（建议后续迁入 Settings 做 A/B 测试） ----
_FATIGUE_THRESHOLD = 3
_PRECISION_BASE_RATIO = 0.8
_PRECISION_FATIGUED_RATIO = 0.92


def _choose_strategy(signal_payload: dict) -> str:
    """根据用户近期行为疲劳度选择推荐策略。"""
    events = signal_payload.get("analytics_events", [])
    fatigue = sum(
        1 for event in events
        if str(event.get("event_type", "")) in {"shake_skip", "recommendation_reject", "channel_quick_swipe"}
    )
    precision_ratio = _PRECISION_BASE_RATIO if fatigue < _FATIGUE_THRESHOLD else _PRECISION_FATIGUED_RATIO
    return "precision" if random.random() < precision_ratio else "surprise"


async def _candidate_payloads(exclude_npc_ids: Iterable[str]) -> list[dict]:
    exclude = set(exclude_npc_ids)
    definitions = await list_npc_definitions()
    factory = db_core.get_session_factory()
    async with factory() as session:
        relations = (
            await session.scalars(
                select(UserNpcRelationshipRecord).where(UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID)
            )
        ).all()
    unlocked_ids = {relation.npc_id for relation in relations if relation.relationship_stage_code != "locked"}
    candidates = []
    for definition in definitions:
        npc_id = str(definition.get("id", "")).strip()
        if not npc_id or npc_id in exclude:
            continue
        topic_profile = dict(definition.get("topic_profile_json") or {})
        candidates.append(
            {
                "id": npc_id,
                "name": str(definition.get("name", "")),
                "role": str(definition.get("occupation", "")),
                "channel_style": str(definition.get("social_presence", "")),
                "preferred_style": str(definition.get("interaction_style", "")),
                "likes": [str(item) for item in topic_profile.get("likes", [])[:4]],
                "hobbies": [str(item) for item in topic_profile.get("expertise", [])[:3]],
                "dislikes": [str(item) for item in topic_profile.get("dislikes", [])[:3]],
                "allergies": [str(item) for item in topic_profile.get("hard_boundaries", [])[:3]],
                "response_hint": _definition_response_hint(definition),
                "is_unlocked": npc_id in unlocked_ids,
            }
        )
    return candidates


def _fallback_user_profile(signal_payload: dict) -> UserProfileInference:
    """LLM 推断失败时的低置信度通用画像。

    不假装有结论，明确标注为 “待观察”。
    """
    user_facts = [str(item) for item in signal_payload.get("user_facts", [])]
    summaries = [str(item) for item in signal_payload.get("memory_summaries", [])]
    return UserProfileInference(
        surface_behavior=SurfaceBehaviorSnapshot(
            pattern="用户表达模式尚未积累足够数据，无法给出可靠判断。",
            evidence=summaries[0] if summaries else "",
        ),
        attachment_style=AttachmentStyleSnapshot(type="待观察", confidence="低"),
        core_needs=[CoreNeedSnapshot(
            need="需要更多互动数据才能推断核心需求",
            depth="未知",
            evidence=user_facts[0] if user_facts else "",
        )],
        emotional_gap=EmotionalGapSnapshot(
            gap="暂无足够信息判断情感缺口",
            filler="等待更多对话数据",
            urgency="低",
        ),
        relationship_pattern=RelationshipPatternSnapshot(
            preferred="待观察",
            avoided="待观察",
        ),
        defense_mechanisms=DefenseMechanismSnapshot(
            primary="待观察",
            triggers="待观察",
            workaround="保持自然互动，不假设",
        ),
        vulnerability_points=VulnerabilityPointsSnapshot(
            sensitivities=[],
            landmines=[],
        ),
        recommended_approach=RecommendedApproachSnapshot(
            precision_match="根据用户近期互动记录随机推荐",
            surprise_opportunity="尝试与用户历史偏好不同的角色",
        ),
    )


def _fallback_recommendation(payload: dict) -> RecommendationDecision:
    candidates = payload.get("candidates", [])
    strategy = str(payload.get("strategy", "precision"))
    profile = payload.get("user_profile", {})
    precision_hint = str(((profile or {}).get("recommended_approach") or {}).get("precision_match", ""))
    surprise_hint = str(((profile or {}).get("recommended_approach") or {}).get("surprise_opportunity", ""))

    chosen = candidates[0] if candidates else {}
    if strategy == "precision":
        for item in candidates:
            role = str(item.get("role", ""))
            channel_style = str(item.get("channel_style", ""))
            if ("工作" in precision_hint and any(word in role for word in ("前辈", "公司", "运营", "策划"))) or (
                any(word in precision_hint for word in ("观察", "细节")) and any(word in channel_style for word in ("细节", "观察", "克制"))
            ):
                chosen = item
                break
    else:
        for item in candidates:
            if not item.get("is_unlocked"):
                chosen = item
                break

    return RecommendationDecision(
        recommendation_type="existing",
        npc_id=str(chosen.get("id", "")),
        match_reason=str(chosen.get("response_hint", "")) or "这个角色当前更容易和你的状态接上。",
        surprise_element=surprise_hint if strategy == "surprise" else "",
    )


def _parse_user_profile(payload: dict) -> UserProfileInference:
    return UserProfileInference(
        surface_behavior=SurfaceBehaviorSnapshot(**dict(payload.get("surface_behavior") or {})),
        attachment_style=AttachmentStyleSnapshot(**dict(payload.get("attachment_style") or {})),
        core_needs=[CoreNeedSnapshot(**dict(item)) for item in payload.get("core_needs", []) if isinstance(item, dict)],
        emotional_gap=EmotionalGapSnapshot(**dict(payload.get("emotional_gap") or {})),
        relationship_pattern=RelationshipPatternSnapshot(**dict(payload.get("relationship_pattern") or {})),
        defense_mechanisms=DefenseMechanismSnapshot(**dict(payload.get("defense_mechanisms") or {})),
        vulnerability_points=VulnerabilityPointsSnapshot(**dict(payload.get("vulnerability_points") or {})),
        recommended_approach=RecommendedApproachSnapshot(**dict(payload.get("recommended_approach") or {})),
    )


def _parse_recommendation_decision(payload: dict) -> RecommendationDecision:
    return RecommendationDecision(
        recommendation_type=str(payload.get("recommendation_type", "existing") or "existing"),
        npc_id=str(payload.get("npc_id", "")).strip(),
        match_reason=str(payload.get("match_reason", "")).strip(),
        surprise_element=str(payload.get("surprise_element", "")).strip(),
        new_npc=payload.get("new_npc") if isinstance(payload.get("new_npc"), dict) else None,
    )


def _cache_key(prefix: str, payload: dict) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return f"egosandbox:{prefix}:{digest}"



def _definition_response_hint(definition: dict) -> str:
    """从 NPC 定义数据读取互动提示，不做关键词嗅探。"""
    # 优先从 NPC 定义中读取预设的 response_hint
    preset_hint = str(definition.get("response_hint", "")).strip()
    if preset_hint:
        return preset_hint
    # 次优先：从 interaction_style 生成
    interaction_style = str(definition.get("interaction_style", "")).strip()
    if interaction_style:
        return f"尝试用 {interaction_style} 的方式切入，更容易接上 TA 的节奏。"
    # 通用 fallback
    name = str(definition.get("name", "")).strip()
    return f"从 {name or 'TA'} 此刻在意的事和边界感切进去。"
