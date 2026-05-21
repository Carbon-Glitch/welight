from __future__ import annotations

import asyncio
import logging
import math
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from app.core import db as db_core
from app.models import NpcDefinitionRecord, NpcFeedPostRecord, TopicAnchorRecord, UserNpcRelationshipRecord
from app.schemas.chat import VisibleSignalSnapshot
from app.schemas.social_memory import (
    ContextCuratorResult,
    SocialEvent,
    SocialEventExtractResult,
    SocialEventKind,
    TopicAnchor,
)
from app.services import social_memory_repository
from app.services.channel_post_mapper import USER_AUTHOR_NPC_ID, build_visible_signal_summary, is_user_post
DEFAULT_USER_ID = "guest-local"
from app.services.llm_adapter import llm_adapter
from app.services.prompt_loader import load_prompt
from app.services.structured_output import build_json_schema_response_format
from app.services.time_context import format_time_context
from app.services.user_profile_service import get_or_create_user_profile

logger = logging.getLogger(__name__)

SOCIAL_EVENT_EXTRACTOR_PROMPT = load_prompt(
    "social/social_event_extractor.txt",
    fallback="你是社交事件提取器，只输出 JSON。",
)
CONTEXT_CURATOR_PROMPT = load_prompt(
    "social/context_curator.txt",
    fallback="你是 Context Curator，只输出 JSON。",
)
SOCIAL_EVENT_RESPONSE_FORMAT = build_json_schema_response_format(
    SocialEventExtractResult,
    name="social_event_extract",
    require_all_properties=True,
)
CONTEXT_CURATOR_RESPONSE_FORMAT = build_json_schema_response_format(
    ContextCuratorResult,
    name="context_curator",
    require_all_properties=True,
)


def _heuristic_extract(*, post_content: str, is_user: bool, location_hint: str = "") -> SocialEventExtractResult:
    content = (post_content or "").strip()
    topics: list[str] = []
    if location_hint:
        topics.append(location_hint)
    if "海" in content or "旅行" in content or "散步" in content:
        topics.append("出行近况")
    if "累" in content or "烦" in content or "开心" in content:
        topics.append("情绪分享")
    if not topics and content:
        topics.append("日常动态")
    emotions: list[str] = []
    for word, label in (("开心", "松弛"), ("累", "疲惫"), ("烦", "低落"), ("想", "期待回应")):
        if word in content:
            emotions.append(label)
    title = (content[:12] + "…") if len(content) > 12 else (content or "一条新动态")
    hooks = []
    if content:
        hooks.append(f"可以顺着「{content[:20]}」聊近况")
    if is_user:
        hooks.append("轻问对方今天心情，不要像监控")
    return SocialEventExtractResult(
        summary=content[:80] if content else "发了一条动态",
        title=title,
        topics=topics[:4],
        emotions=emotions[:3],
        entities=[location_hint] if location_hint else [],
        relationship_signal="对方愿意让你看到这条动态" if is_user else "这是 TA 的近况更新",
        conversation_hooks=hooks[:4] or ["自然问问近况"],
        hook_lines=hooks[:3],
        safe_openers=["这条动态挺有画面感的", "刚看到你发的那条"],
        unresolved_questions=["可能期待有人注意到这条动态"] if is_user else [],
    )


async def extract_event_from_post(
    record: NpcFeedPostRecord,
    *,
    target_npc_id: str,
    npc_name: str = "",
) -> SocialEventExtractResult:
    payload = dict(record.payload_json or {})
    location_hint = str(payload.get("location_hint", "")).strip()
    user_post = is_user_post(record)
    llm_payload = {
        "post": {
            "content": (record.content or "").strip(),
            "location_hint": location_hint,
            "is_user_post": user_post,
            "author_label": "用户" if user_post else (npc_name or record.author_npc_id),
        },
        "perspective_npc_id": target_npc_id,
    }
    result = await llm_adapter.agenerate_structured_json(
        task_name="social_event_extract",
        system_prompt=SOCIAL_EVENT_EXTRACTOR_PROMPT,
        user_payload=llm_payload,
        max_output_tokens=480,
        temperature=0.4,
        response_format=SOCIAL_EVENT_RESPONSE_FORMAT,
    )
    if isinstance(result, dict):
        try:
            return SocialEventExtractResult.model_validate(result)
        except Exception:
            logger.warning(
                "[SOCIAL] [WARN] action=extract_validate_failed | post_id=%s | npc_id=%s",
                record.id,
                target_npc_id,
            )
    return _heuristic_extract(
        post_content=record.content or "",
        is_user=user_post,
        location_hint=location_hint,
    )


def _intimacy_weight(relation: UserNpcRelationshipRecord | None) -> float:
    if relation is None:
        return 0.2
    affinity = float(relation.affinity or 0)
    trust = float(relation.trust or 0)
    return min(1.0, (affinity + trust) / 200.0)


def _freshness_score(published_at: datetime | None, *, now: datetime | None = None) -> float:
    current = now or datetime.now(timezone.utc)
    if published_at is None:
        return 0.5
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    hours = max(0.0, (current - published_at).total_seconds() / 3600.0)
    return max(0.05, math.exp(-hours / 72.0))


def _anchor_to_event(
    *,
    extract: SocialEventExtractResult,
    record: NpcFeedPostRecord,
    target_npc_id: str,
    kind: SocialEventKind,
    actor_id: str,
) -> tuple[SocialEvent, TopicAnchor]:
    event_id = uuid4().hex
    anchor_id = f"{record.id}:{target_npc_id}"
    intimacy = 0.5
    freshness = _freshness_score(record.published_at)
    event = SocialEvent(
        id=event_id,
        kind=kind,
        actor_id=actor_id,
        target_npc_id=target_npc_id,
        source_id=record.id,
        summary=extract.summary,
        topics=list(extract.topics),
        emotions=list(extract.emotions),
        entities=list(extract.entities),
        relationship_signal=extract.relationship_signal,
        conversation_hooks=list(extract.conversation_hooks),
        created_at=datetime.now(timezone.utc),
    )
    anchor = TopicAnchor(
        anchor_id=anchor_id,
        source_post_id=record.id,
        owner_id=actor_id,
        visible_to_npc_id=target_npc_id,
        title=extract.title or extract.summary[:20],
        hook_lines=list(extract.hook_lines),
        safe_openers=list(extract.safe_openers),
        unresolved_questions=list(extract.unresolved_questions),
        freshness_score=freshness,
        intimacy_weight=intimacy,
        topics=list(extract.topics),
        emotions=list(extract.emotions),
    )
    return event, anchor


async def ingest_feed_post_for_npc(
    session,
    record: NpcFeedPostRecord,
    *,
    target_npc_id: str,
    relation: UserNpcRelationshipRecord | None = None,
    npc_name: str = "",
) -> TopicAnchor:
    user_post = is_user_post(record)
    kind = SocialEventKind.user_moment if user_post else SocialEventKind.npc_moment
    actor_id = USER_AUTHOR_NPC_ID if user_post else (record.author_npc_id or record.npc_id)
    extract = await extract_event_from_post(record, target_npc_id=target_npc_id, npc_name=npc_name)
    event, anchor = _anchor_to_event(
        extract=extract,
        record=record,
        target_npc_id=target_npc_id,
        kind=kind,
        actor_id=actor_id,
    )
    anchor.intimacy_weight = _intimacy_weight(relation)
    anchor.freshness_score = _freshness_score(record.published_at)
    await social_memory_repository.insert_social_event(session, user_id=DEFAULT_USER_ID, event=event)
    await social_memory_repository.upsert_topic_anchor(session, user_id=DEFAULT_USER_ID, anchor=anchor)
    logger.info(
        "[SOCIAL] [INFO] action=ingest_post | post_id=%s | npc_id=%s | anchor_id=%s",
        record.id,
        target_npc_id,
        anchor.anchor_id,
    )
    return anchor


async def schedule_post_ingest(post_id: str) -> None:
    """异步：为相关 NPC 生成 TopicAnchor。"""
    try:
        await _ingest_post_for_relevant_npcs(post_id)
    except Exception as exc:
        logger.warning("[SOCIAL] [WARN] action=schedule_post_ingest_failed | post_id=%s | error=%s", post_id, exc)


async def _ingest_post_for_relevant_npcs(post_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(
                NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                NpcFeedPostRecord.id == post_id,
            )
        )
        if record is None:
            return

        if is_user_post(record):
            relations = (
                await session.scalars(
                    select(UserNpcRelationshipRecord)
                    .where(
                        UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                        UserNpcRelationshipRecord.relationship_stage_code != "locked",
                    )
                    .order_by(
                        UserNpcRelationshipRecord.affinity.desc(),
                        UserNpcRelationshipRecord.trust.desc(),
                    )
                    .limit(5)
                )
            ).all()
            npc_ids = [rel.npc_id for rel in relations]
        else:
            author_id = str(record.author_npc_id or record.npc_id or "").strip()
            npc_ids = [author_id] if author_id and author_id != USER_AUTHOR_NPC_ID else []

        for npc_id in npc_ids:
            if not npc_id:
                continue
            relation = await session.scalar(
                select(UserNpcRelationshipRecord).where(
                    UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                    UserNpcRelationshipRecord.npc_id == npc_id,
                )
            )
            definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
            await ingest_feed_post_for_npc(
                session,
                record,
                target_npc_id=npc_id,
                relation=relation,
                npc_name=definition.name if definition else npc_id,
            )
        await session.commit()


def score_anchor(
    anchor: TopicAnchor,
    *,
    current_chat_text: str = "",
    relation_relevance: float | None = None,
) -> float:
    recency = anchor.freshness_score
    relation = relation_relevance if relation_relevance is not None else anchor.intimacy_weight
    overlap = 0.0
    if current_chat_text:
        lowered = current_chat_text.lower()
        for topic in anchor.topics:
            if topic and topic.lower() in lowered:
                overlap += 0.25
        for entity in anchor.hook_lines:
            token = entity[:4]
            if token and token in current_chat_text:
                overlap += 0.1
    overlap = min(1.0, overlap)
    unresolved = 0.6 if anchor.unresolved_questions else 0.2
    novelty = 0.5
    return (
        recency * 0.25
        + relation * 0.25
        + overlap * 0.20
        + unresolved * 0.20
        + novelty * 0.10
    )


async def curate_anchors(
    anchors: list[TopicAnchor],
    *,
    npc_id: str,
    focus_post_id: str = "",
    current_chat_text: str = "",
) -> list[TopicAnchor]:
    if not anchors:
        return []
    if focus_post_id:
        focused = [item for item in anchors if item.source_post_id == focus_post_id]
        if focused:
            rest = [item for item in anchors if item.source_post_id != focus_post_id]
            return focused[:1] + rest[:4]

    scored = sorted(
        anchors,
        key=lambda item: score_anchor(item, current_chat_text=current_chat_text),
        reverse=True,
    )
    candidates = scored[:8]
    if len(candidates) <= 3:
        return candidates

    curator_payload = {
        "npc_id": npc_id,
        "focus_post_id": focus_post_id,
        "current_chat_snippet": (current_chat_text or "")[:200],
        "candidates": [
            {
                "anchor_id": item.anchor_id,
                "title": item.title,
                "topics": item.topics,
                "emotions": item.emotions,
                "hooks": item.hook_lines[:2],
            }
            for item in candidates
        ],
    }
    result = await llm_adapter.agenerate_structured_json(
        task_name="social_context_curator",
        system_prompt=CONTEXT_CURATOR_PROMPT,
        user_payload=curator_payload,
        max_output_tokens=200,
        temperature=0.2,
        response_format=CONTEXT_CURATOR_RESPONSE_FORMAT,
    )
    if isinstance(result, dict):
        try:
            curated = ContextCuratorResult.model_validate(result)
            id_set = {item.anchor_id for item in candidates}
            ordered = [item for item in candidates if item.anchor_id in curated.selected_anchor_ids]
            ordered_ids = {item.anchor_id for item in ordered}
            for item in candidates:
                if item.anchor_id not in ordered_ids:
                    ordered.append(item)
            if curated.focus_anchor_id:
                focus = next((item for item in ordered if item.anchor_id == curated.focus_anchor_id), None)
                if focus is not None:
                    ordered = [focus] + [item for item in ordered if item.anchor_id != focus.anchor_id]
            return ordered[:5]
        except Exception:
            pass
    return candidates[:5]


def format_topic_cards_block(
    anchors: list[TopicAnchor],
    *,
    focus_post_id: str = "",
    user_entered_from_post: bool = False,
) -> str:
    if not anchors:
        return "- 暂时没有可聊的朋友圈话题。"
    lines: list[str] = []
    for index, anchor in enumerate(anchors[:5], start=1):
        source = "用户朋友圈" if anchor.owner_id == USER_AUTHOR_NPC_ID else "TA的朋友圈"
        lines.append(f"【话题卡 {index}】")
        lines.append(f"- 来源：{source} | post_id={anchor.source_post_id or '无'}")
        lines.append(f"- 主题：{' / '.join(anchor.topics) or anchor.title}")
        if anchor.emotions:
            lines.append(f"- 情绪：{' / '.join(anchor.emotions)}")
        if anchor.hook_lines:
            lines.append("- 可自然切入：")
            for hook in anchor.hook_lines[:3]:
                lines.append(f"  · {hook}")
        if anchor.safe_openers:
            lines.append("- 开场参考：" + "；".join(anchor.safe_openers[:2]))
        if anchor.unresolved_questions:
            lines.append("- 未完成：" + "；".join(anchor.unresolved_questions[:2]))
        lines.append("- 注意：不要表现成监控用户，不要生硬复述动态原文。")
        lines.append("")
    if user_entered_from_post and focus_post_id:
        lines.append("（用户是从这条朋友圈进入聊天的，优先围绕该动态自然展开，勿解释系统机制。）")
    return "\n".join(lines).strip()


async def build_topic_cards_text(
    session,
    *,
    npc_id: str,
    topic_post_id: str = "",
    current_chat_text: str = "",
) -> str:
    anchors = await social_memory_repository.list_topic_anchors_for_npc(
        session,
        user_id=DEFAULT_USER_ID,
        npc_id=npc_id,
        limit=20,
    )
    if topic_post_id and not any(item.source_post_id == topic_post_id for item in anchors):
        record = await session.scalar(
            select(NpcFeedPostRecord).where(
                NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                NpcFeedPostRecord.id == topic_post_id,
            )
        )
        if record is not None:
            relation = await session.scalar(
                select(UserNpcRelationshipRecord).where(
                    UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                    UserNpcRelationshipRecord.npc_id == npc_id,
                )
            )
            definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
            await ingest_feed_post_for_npc(
                session,
                record,
                target_npc_id=npc_id,
                relation=relation,
                npc_name=definition.name if definition else npc_id,
            )
            anchors = await social_memory_repository.list_topic_anchors_for_npc(
                session,
                user_id=DEFAULT_USER_ID,
                npc_id=npc_id,
                limit=20,
            )

    curated = await curate_anchors(
        anchors,
        npc_id=npc_id,
        focus_post_id=topic_post_id,
        current_chat_text=current_chat_text,
    )
    return format_topic_cards_block(
        curated,
        focus_post_id=topic_post_id,
        user_entered_from_post=bool(topic_post_id),
    )


async def build_visible_signals_with_topics(
    session,
    npc_id: str,
    *,
    topic_post_id: str = "",
    current_chat_text: str = "",
) -> tuple[list[VisibleSignalSnapshot], str]:
    """返回 legacy visible_signals + 结构化话题卡文本。"""
    signals = await build_visible_signals(session)
    topic_cards = await build_topic_cards_text(
        session,
        npc_id=npc_id,
        topic_post_id=topic_post_id,
        current_chat_text=current_chat_text,
    )
    return signals, topic_cards


async def build_visible_signals(session) -> list[VisibleSignalSnapshot]:
    profile = await get_or_create_user_profile(DEFAULT_USER_ID)
    user_nickname = str(profile.get("nickname", "") or "")
    records = (
        await session.scalars(
            select(NpcFeedPostRecord)
            .where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID)
            .order_by(NpcFeedPostRecord.published_at.desc())
            .limit(4)
        )
    ).all()
    signals: list[VisibleSignalSnapshot] = []
    now = datetime.now(timezone.utc)
    for record in records:
        if is_user_post(record):
            source_name = (user_nickname or "").strip() or "我"
        else:
            definition = await session.scalar(
                select(NpcDefinitionRecord).where(
                    NpcDefinitionRecord.id == (record.author_npc_id or record.npc_id)
                )
            )
            source_name = definition.name if definition else record.npc_id
        time_label = format_time_context(record.published_at, now=now)
        signals.append(
            VisibleSignalSnapshot(
                id=record.id,
                source=source_name,
                summary=build_visible_signal_summary(record, user_nickname=user_nickname),
                time_label=time_label,
            )
        )
    return signals


def spawn_post_ingest(post_id: str) -> None:
    asyncio.create_task(schedule_post_ingest(post_id))
