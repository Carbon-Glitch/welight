from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Coroutine
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.core import db as db_core
from app.core.config import get_settings
from app.core.queue import enqueue_job
from app.models import ConversationMessage, NpcDefinitionRecord, NpcFeedPostRecord, ScheduledNpcActionRecord, UserNpcRelationshipRecord
from sqlalchemy import func, select
from app.schemas.channel import ChannelComment, ChannelGreetResponse, ChannelPostResponse, ChannelReaction
from app.schemas.moments import MomentCandidateEvent, MomentEventForgeResult, MomentEventPrep, MomentTaskContent
from app.services import channel_feed_repository
from app.services.analytics_service import track_event
from app.services.character_runtime import DEFAULT_USER_ID, build_session, get_contact, list_channel_posts as list_runtime_channel_posts, unlock_contact
from app.services.channel_post_mapper import greet_allowed, is_user_post, resolve_author_display, resolve_greet_fields
from app.services.errors import ConflictError, NotFoundError
from app.services.user_profile_service import get_or_create_user_profile
from app.services.image_pipeline_service import generate_and_store_images_batch
from app.services.llm_adapter import llm_adapter
from app.services.prompt_loader import load_prompt
from app.services.moment_memory_service import append_moment_post_memory_with_session
from app.services.structured_output import build_json_schema_response_format
from app.services.time_context import format_time_context


logger = logging.getLogger(__name__)
_active_feed_maintenance_tasks: set[asyncio.Task[Any]] = set()
MOMENT_DAILY_TOTAL_CAP = 8
MOMENT_SOURCE_DAILY_CAPS = {
    "strategist_tool": 3,
    "close_contact": 2,
    "world_event": 1,
    "discovery_npc": 3,
    "ambient_city": 2,
    "chat_milestone": 2,
}
MOMENT_DAILY_AUTO_SOURCES = ("close_contact", "world_event", "discovery_npc", "ambient_city")
MOMENT_NPC_COOLDOWN_HOURS = 8
FEED_POST_PROMPT = load_prompt("channel/feed_post_agent.txt", fallback="你是动态文案 agent，输出 JSON。")

MOMENTS_EVENT_FORGE_PROMPT = load_prompt(
    "channel/moments_event_forge_agent.txt",
    fallback="你是朋友圈事件锻造器，负责生成候选生活事件，输出 JSON。"
)
MOMENTS_EVENT_FORGE_FORMAT = build_json_schema_response_format(
    MomentEventForgeResult, name="moments_event_forge", require_all_properties=True
)

MOMENTS_EVENT_PREP_PROMPT = load_prompt(
    "channel/moments_event_prep_agent.txt",
    fallback="你是朋友圈事件决策 Curator，输出 JSON。"
)
MOMENTS_TASK_PROMPT = load_prompt(
    "channel/moments_task_agent.txt",
    fallback="你是朋友圈内容规划师 Writer，输出 JSON。"
)
MOMENTS_EVENT_RESPONSE_FORMAT = build_json_schema_response_format(MomentEventPrep, name="moments_event", require_all_properties=True)
MOMENTS_CONTENT_RESPONSE_FORMAT = build_json_schema_response_format(MomentTaskContent, name="moments_content", require_all_properties=True)


async def list_channel_feed() -> list[ChannelPostResponse]:
    _spawn_feed_maintenance(user_id=DEFAULT_USER_ID)
    persisted = await channel_feed_repository.list_published_feed_posts(user_id=DEFAULT_USER_ID, limit=50)
    merged: dict[str, ChannelPostResponse] = {}
    for post in persisted:
        merged[post.id] = await _feed_post_record_to_response(post)
    if len(merged) < 12:
        runtime_posts = await list_runtime_channel_posts()
        for post in runtime_posts:
            if len(merged) >= 50:
                break
            merged.setdefault(post.id, post)
    return sorted(merged.values(), key=lambda item: item.created_at or "", reverse=True)


def _spawn_feed_maintenance(*, user_id: str) -> None:
    if any(not task.done() for task in _active_feed_maintenance_tasks):
        return
    _spawn_background_task(_refresh_channel_feed(user_id=user_id), task_name="channel_feed_maintenance")


def _spawn_background_task(coro: Coroutine[Any, Any, Any], *, task_name: str) -> None:
    task = asyncio.create_task(coro)
    _active_feed_maintenance_tasks.add(task)

    def _consume_result(done: asyncio.Task[Any]) -> None:
        _active_feed_maintenance_tasks.discard(done)
        try:
            done.result()
        except asyncio.CancelledError:
            logger.debug("[MOMENTS] [DEBUG] background_cancelled | task=%s", task_name)
        except Exception:
            logger.exception("[MOMENTS] [ERROR] background_failed | task=%s", task_name)

    task.add_done_callback(_consume_result)


async def _refresh_channel_feed(*, user_id: str) -> None:
    await ensure_daily_moment_candidates(user_id=user_id)
    await publish_due_moment_tasks(user_id=user_id)
    await channel_feed_repository.publish_due_feed_items(user_id=user_id)


async def ensure_daily_moment_candidates(*, user_id: str = DEFAULT_USER_ID, now: datetime | None = None) -> list[str]:
    current = now or datetime.now(timezone.utc)
    if await _daily_moment_candidates_already_seeded(user_id=user_id, now=current):
        return []
    return await queue_daily_feed_batch(user_id=user_id, now=current)


async def greet_from_published_feed(post_id: str) -> ChannelGreetResponse:
    record = await channel_feed_repository.get_published_feed_post(post_id)
    if record is None:
        raise NotFoundError("Channel post not found.")
    if not greet_allowed(record):
        raise ConflictError("用户动态不支持打招呼")
    target_id = record.unlock_npc_id or record.npc_id
    contact, unlocked_now, starter_message = await unlock_contact(target_id)
    await track_event(
        event_type="feed_greet",
        npc_id=target_id,
        session_id=target_id,
        payload={"post_id": post_id, "source": record.source, "unlocked_now": unlocked_now},
    )
    return ChannelGreetResponse(
        post=await feed_post_record_to_response(record),
        contact=contact,
        unlocked_now=unlocked_now,
        redirect_to=f"/chat/{target_id}",
        welcome_message=starter_message,
    )


async def react_to_published_feed(post_id: str, emoji: str) -> ChannelPostResponse:
    record = await channel_feed_repository.add_reaction_to_published_feed_post(post_id, emoji)
    if record is None:
        raise NotFoundError("Channel post not found.")
    await track_event(
        event_type="channel_reaction",
        npc_id=record.npc_id,
        session_id=record.unlock_npc_id or record.npc_id,
        payload={"post_id": post_id, "emoji": emoji, "source": record.source},
    )
    return await feed_post_record_to_response(record)


async def schedule_moment_task(
    *,
    npc_id: str,
    source: str = "strategist_tool",
    trigger_event: str,
    posting_goal: str = "",
    content_background: dict[str, Any] | None = None,
    publish_window_minutes: list[int] | tuple[int, int] | None = None,
    priority: float = 0.5,
    cooldown_key: str = "",
    optional_background: list[str] | None = None,
    user_id: str = DEFAULT_USER_ID,
    scheduled_for: datetime | None = None,
) -> str:
    await get_contact(npc_id, allow_locked=True)
    current = datetime.now(timezone.utc)
    target_time = scheduled_for or _random_scheduled_time(current, publish_window_minutes)
    allowed, reason = await _moment_task_schedule_allowed(
        user_id=user_id,
        npc_id=npc_id,
        source=source,
        cooldown_key=cooldown_key,
        now=current,
    )
    if not allowed:
        logger.info(
            "[MOMENTS] [INFO] action=schedule_skip | npc_id=%s | source=%s | reason=%s",
            npc_id,
            source,
            reason,
        )
        return ""
    payload = {
        "task_kind": "moment_task",
        "trigger_event": trigger_event,
        "posting_goal": posting_goal,
        "content_background": dict(content_background or {}),
        "publish_window_minutes": list(publish_window_minutes or []),
        "priority": float(priority),
        "cooldown_key": cooldown_key,
        "optional_background": list(optional_background or []),
    }
    queue_id = await channel_feed_repository.enqueue_moment_task(
        user_id=user_id,
        npc_id=npc_id,
        source=source,
        payload=payload,
        scheduled_for=target_time,
    )
    logger.info(
        "[MOMENTS] [INFO] action=schedule_task | npc_id=%s | source=%s | scheduled_for=%s | queue_id=%s | priority=%.2f",
        npc_id,
        source,
        target_time.isoformat(),
        queue_id,
        float(priority),
    )
    await _enqueue_moment_publish_job(user_id=user_id, scheduled_for=target_time, task_id=queue_id)
    return queue_id


async def _enqueue_moment_publish_job(*, user_id: str, scheduled_for: datetime, task_id: str) -> None:
    delay_seconds = max(0.0, (scheduled_for - datetime.now(timezone.utc)).total_seconds())
    try:
        await enqueue_job(
            "publish_scheduled_feed_actions_job",
            _job_id=f"moments:publish:{task_id}",
            _defer_by=timedelta(seconds=delay_seconds),
            user_id=user_id,
        )
    except Exception as exc:
        if get_settings().infra_required:
            raise
        logger.warning(
            "[MOMENTS] [WARN] action=enqueue_publish_failed | task_id=%s | user_id=%s | error=%s",
            task_id,
            user_id,
            exc,
        )


async def _moment_task_schedule_allowed(
    *,
    user_id: str,
    npc_id: str,
    source: str,
    cooldown_key: str,
    now: datetime,
) -> tuple[bool, str]:
    day_start = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    cooldown_start = now - timedelta(hours=MOMENT_NPC_COOLDOWN_HOURS)
    factory = db_core.get_session_factory()
    async with factory() as session:
        total_count = await session.scalar(
            select(func.count())
            .select_from(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == user_id,
                ScheduledNpcActionRecord.action_type == "moment_task",
                ScheduledNpcActionRecord.status.in_(["queued", "delivered"]),
                ScheduledNpcActionRecord.scheduled_for >= day_start,
            )
        )
        if int(total_count or 0) >= MOMENT_DAILY_TOTAL_CAP:
            return False, "daily_total_cap"

        source_cap = MOMENT_SOURCE_DAILY_CAPS.get(source)
        if source_cap is not None:
            source_count = await session.scalar(
                select(func.count())
                .select_from(ScheduledNpcActionRecord)
                .where(
                    ScheduledNpcActionRecord.user_id == user_id,
                    ScheduledNpcActionRecord.action_type == "moment_task",
                    ScheduledNpcActionRecord.status.in_(["queued", "delivered"]),
                    ScheduledNpcActionRecord.scheduled_for >= day_start,
                    ScheduledNpcActionRecord.payload_json["source"].as_string() == source,
                )
            )
            if int(source_count or 0) >= source_cap:
                return False, f"source_cap:{source}"

        recent_npc_count = await session.scalar(
            select(func.count())
            .select_from(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == user_id,
                ScheduledNpcActionRecord.npc_id == npc_id,
                ScheduledNpcActionRecord.action_type == "moment_task",
                ScheduledNpcActionRecord.status.in_(["queued", "delivered"]),
                ScheduledNpcActionRecord.scheduled_for >= cooldown_start,
            )
        )
        if int(recent_npc_count or 0) > 0:
            return False, "npc_cooldown"

        normalized_cooldown_key = cooldown_key.strip()
        if normalized_cooldown_key:
            key_count = await session.scalar(
                select(func.count())
                .select_from(ScheduledNpcActionRecord)
                .where(
                    ScheduledNpcActionRecord.user_id == user_id,
                    ScheduledNpcActionRecord.npc_id == npc_id,
                    ScheduledNpcActionRecord.action_type == "moment_task",
                    ScheduledNpcActionRecord.status.in_(["queued", "delivered"]),
                    ScheduledNpcActionRecord.scheduled_for >= day_start,
                    ScheduledNpcActionRecord.payload_json["cooldown_key"].as_string() == normalized_cooldown_key,
                )
            )
            if int(key_count or 0) > 0:
                return False, f"cooldown_key:{normalized_cooldown_key}"
    return True, ""


async def publish_due_moment_tasks(*, user_id: str = DEFAULT_USER_ID, now: datetime | None = None) -> list[str]:
    current = now or datetime.now(timezone.utc)
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.scalars(
            select(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == user_id,
                ScheduledNpcActionRecord.action_type == "moment_task",
                ScheduledNpcActionRecord.status == "queued",
                ScheduledNpcActionRecord.scheduled_for <= current,
            )
            .order_by(ScheduledNpcActionRecord.scheduled_for.asc(), ScheduledNpcActionRecord.id.asc())
        )
        tasks = result.all()

    published_ids: list[str] = []
    for task in tasks:
        try:
            post_id = await _publish_moment_task(task, published_at=current)
            if post_id:
                published_ids.append(post_id)
        except Exception as exc:
            logger.warning("[MOMENTS] [WARN] action=publish_task_failed | task_id=%s | npc_id=%s | error=%s", task.id, task.npc_id, exc)
    return published_ids


async def queue_feed_post(
    *,
    npc_id: str,
    source: str,
    scheduled_for: datetime,
    narrative_state: dict,
    summary: str,
    suspense_hint: str = "",
    unlock_npc_id: str = "",
    contextual_trigger: str = "",
) -> str:
    contact = await get_contact(npc_id, allow_locked=True)
    session = await build_session(npc_id, mark_read=False, allow_locked=True)
    settings = get_settings()

    content_background = {
        "scene": summary,
        "subtext": suspense_hint,
        "narrative_state": narrative_state,
    }
    event_payload = {
        "npc": _npc_payload_for_moments(contact),
        "moment_task": {
            "source": source,
            "trigger_event": contextual_trigger or summary,
            "posting_goal": suspense_hint or "从当前叙事状态中生成一条自然朋友圈",
            "content_background": content_background,
            "optional_background": [],
            "time_of_day": _infer_time_of_day(scheduled_for),
        },
        "recent_post_summary": summary,
        "relationship_memory": {
            "summary": session.memory.summary,
            "ta_perception": session.memory.ta_perception,
            "entries": list(session.memory.memory_entries[-4:]),
        },
        "relationship": {
            "stage": session.relationship.stage_label,
            "summary": session.relationship.summary or "尚未建立深厚联系",
            "ta_perception": session.memory.ta_perception or "初次接触，保持礼貌性社交距离",
        },
    }

    # Phase 1: Event Forge (候选事件锻造)
    started_at = datetime.now(timezone.utc)
    forge_result = await llm_adapter.agenerate_structured_json(
        task_name="moments_event_forge",
        system_prompt=MOMENTS_EVENT_FORGE_PROMPT,
        user_payload=event_payload,
        max_output_tokens=700,
        temperature=0.75,
        response_format=MOMENTS_EVENT_FORGE_FORMAT,
        response_model=MomentEventForgeResult,
        thinking="disabled",
    )
    forge_latency_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
    logger.info("[MOMENTS] [INFO] phase=event_forge | npc_id=%s | latency_ms=%s | candidate_count=%s", 
                npc_id, forge_latency_ms, len(forge_result.get("candidate_events", [])) if forge_result else 0)

    # Phase 2: Moment Curator (筛选决策)
    curator_payload = {
        "candidate_events": forge_result.get("candidate_events", []) if forge_result else [],
        "npc": event_payload["npc"],
        "moment_task": event_payload["moment_task"],
        "relationship": event_payload["relationship"],
    }
    started_at = datetime.now(timezone.utc)
    event_result = await llm_adapter.agenerate_structured_json(
        task_name="moments_event",
        system_prompt=MOMENTS_EVENT_PREP_PROMPT,
        user_payload=curator_payload,
        max_output_tokens=600,
        temperature=0.7,
        response_format=MOMENTS_EVENT_RESPONSE_FORMAT,
        response_model=MomentEventPrep,
        thinking="disabled",
    )
    if not event_result:
        logger.warning("[MOMENTS] [WARN] phase=event_curator_failed_using_fallback | npc_id=%s", npc_id)
        event_result = _fallback_event_result(event_payload["moment_task"])
        candidates = forge_result.get("candidate_events", []) if forge_result else []
        if candidates:
            event_result["event_summary"] = candidates[0].get("event_summary", event_result["event_summary"])
            event_result["observable_details"] = candidates[0].get("observable_details", event_result.get("observable_details", []))

    event_latency_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
    logger.info(
        "[MOMENTS] [INFO] phase=event | npc_id=%s | latency_ms=%s | selected_id=%s | event_type=%s | image_count=%s",
        npc_id,
        event_latency_ms,
        event_result.get("selected_event_id", "fallback"),
        event_result.get("event_type", "unknown"),
        event_result.get("image_count", 0),
    )

    # Phase 3: Moment Writer (最终文案与图片 brief)
    content_payload = {
        "npc": _npc_payload_for_moments(contact),
        "event_intent": event_result,
        "image_generation_requirements": {
            "image_count_range": "0-6",
            "image_types": ["scene", "person", "object", "mixed"],
            "avatar_reference_field": "use_npc_avatar_reference",
            "prompt_field": "prompt_core",
        },
    }

    started_at = datetime.now(timezone.utc)
    content_result = await llm_adapter.agenerate_structured_json(
        task_name="moments_content",
        system_prompt=MOMENTS_TASK_PROMPT,
        user_payload=content_payload,
        max_output_tokens=900,
        temperature=0.75,
        response_format=MOMENTS_CONTENT_RESPONSE_FORMAT,
        response_model=MomentTaskContent,
        thinking="disabled",
    ) or _fallback_content_result(event_result)
    content_latency_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
    images_config = _normalize_image_configs(content_result, fallback_count=_safe_int(event_result.get("suggested_image_count"), 1))
    logger.info(
        "[MOMENTS] [INFO] phase=content | npc_id=%s | latency_ms=%s | text_len=%s | images=%s",
        npc_id,
        content_latency_ms,
        len(str(content_result.get("moment_copy", content_result.get("text", "")))),
        len(images_config),
    )

    image_urls: list[str] = []
    image_prompts: list[str] = []
    if not settings.moments_image_generation_enabled:
        images_config = []

    if images_config:
        img_started_at = datetime.now(timezone.utc)
        try:
            images_data = await generate_and_store_images_batch(
                images=images_config,
                key_prefix=f"moments/{npc_id}",
                npc_avatar_url=str((contact.asset_profile or {}).get("avatar_url", "")) if any(bool(img.get("use_avatar_reference")) for img in images_config) else None,
                degradation_enabled=settings.moments_visual_degradation_enabled,
            )
            image_urls = [img["image_url"] for img in images_data if img.get("image_url")]
            image_prompts = [img["image_prompt"] for img in images_data if img.get("image_prompt")]
            failed_images = [img for img in images_data if img.get("error") or not img.get("image_url")]
            img_latency_ms = int((datetime.now(timezone.utc) - img_started_at).total_seconds() * 1000)
            logger.info(
                "[MOMENTS] [INFO] phase=images | npc_id=%s | latency_ms=%s | generated=%s | requested=%s",
                npc_id,
                img_latency_ms,
                len(image_urls),
                len(images_config),
            )
            if failed_images:
                logger.warning(
                    "[MOMENTS] [WARN] phase=images_partial_failed | npc_id=%s | generated=%s | requested=%s | errors=%s",
                    npc_id,
                    len(image_urls),
                    len(images_config),
                    [str(img.get("error", "missing image_url"))[:160] for img in failed_images],
                )
        except Exception as exc:
            logger.warning("[MOMENTS] [WARN] phase=images_failed | npc_id=%s | error=%s", npc_id, exc)
            raise

    text = str(content_result.get("moment_copy", content_result.get("text", ""))).strip()
    if not text:
        text = _fallback_feed_text(contact.name, summary, suspense_hint)

    normalized = {
        "text": text,
        "image_urls": image_urls,
        "image_prompts": image_prompts,
        "emotion_tag": str(event_result.get("emotional_tone", getattr(contact, "mood", ""))).strip() or getattr(contact, "mood", ""),
        "visibility": str(event_result.get("intended_audience", "public")).strip() or "public",
        "teaser": str(content_result.get("teaser", "")).strip() or _generate_teaser(text),
        "content_type": "image" if image_urls else "text",
        "location_hint": str(content_result.get("location_hint", "")).strip(),
        "event_summary": str(event_result.get("event_summary", "")).strip(),
        "asset_tone": str((contact.asset_profile or {}).get("image_tone", "gentle")),
        "reactions": [],
    }
    queue_id = await channel_feed_repository.enqueue_feed_item(
        user_id=DEFAULT_USER_ID,
        npc_id=npc_id,
        source=source,
        visibility=normalized["visibility"],
        unlock_npc_id=unlock_npc_id,
        payload=normalized,
        scheduled_for=scheduled_for,
    )
    logger.info(
        "[MOMENTS] [INFO] action=queue | npc_id=%s | source=%s | scheduled_for=%s | queue_id=%s | images=%s",
        npc_id,
        source,
        scheduled_for.isoformat(),
        queue_id,
        len(image_urls),
    )
    return queue_id


async def queue_daily_feed_batch(*, user_id: str = DEFAULT_USER_ID, now: datetime | None = None) -> list[str]:
    current = now or datetime.now(timezone.utc)
    queue_ids: list[str] = []
    slots = _natural_daily_slots(current, count=8)
    close_contacts = await _top_recent_contacts(limit=2)
    for index, contact in enumerate(close_contacts):
        if index > 0 and random.random() > 0.75:
            continue
        session = await build_session(contact.id, mark_read=False)
        queue_id = await schedule_moment_task(
            npc_id=contact.id,
            source="close_contact",
            trigger_event="最近和用户频繁聊天，适合发一条自然日常动态维持熟人存在感。",
            posting_goal="保持 NPC 的生活存在感，让用户觉得 TA 的生活仍在继续。",
            content_background={
                "scene": "当天的生活切片",
                "subtext": "和用户关系保持轻微暗线，但不点名",
                "evidence": list(session.memory.memory_entries[-3:]),
                "avoid": ["每日营业感", "点名用户", "过度暧昧"],
            },
            optional_background=["高频聊天 NPC 日常动态"],
            scheduled_for=_daily_slot(slots, len(queue_ids)),
            priority=0.65,
            cooldown_key="close_contact_daily",
        )
        if queue_id:
            queue_ids.append(queue_id)

    unlocked_contacts = await _list_unlocked_contacts()
    world_candidates = [contact for contact in unlocked_contacts if contact.id not in {item.id for item in close_contacts}]
    if world_candidates and random.random() < 0.6:
        contact = random.choice(world_candidates)
        queue_id = await schedule_moment_task(
            npc_id=contact.id,
            source="world_event",
            trigger_event=_daily_world_event_trigger(current),
            posting_goal="用真实时间和城市生活侧影增加朋友圈的当下感，但不写成新闻评论。",
            content_background={
                "scene": "当天真实时间感带来的生活侧影",
                "subtext": "NPC 有自己的日程和外部世界，不只围着用户转",
                "avoid": ["新闻播报", "宏大叙事", "政治评论", "点名用户"],
            },
            optional_background=["现实时间侧影", current.astimezone().strftime("%Y-%m-%d %A")],
            scheduled_for=_daily_slot(slots, len(queue_ids)),
            priority=0.5,
            cooldown_key="world_event_daily",
        )
        if queue_id:
            queue_ids.append(queue_id)

    discovery_contacts = await _locked_discovery_contacts(limit=3)
    for offset, contact in enumerate(discovery_contacts):
        queue_id = await schedule_moment_task(
            npc_id=contact.id,
            source="discovery_npc",
            trigger_event="未加好友 NPC 需要在广场展示一条高价值生活动态，方便用户自然加好友。",
            posting_goal="展示 NPC 的生活质感、审美和可互动钩子。",
            content_background={
                "scene": "一条能体现人设魅力的普通生活片段",
                "subtext": "让用户产生想认识 TA 的动机",
                "avoid": ["广告感", "过度自我介绍", "直接求加好友"],
            },
            optional_background=["发现页预生成 NPC"],
            scheduled_for=_daily_slot(slots, len(queue_ids)),
            priority=0.45,
            cooldown_key="discovery_daily",
        )
        if queue_id:
            queue_ids.append(queue_id)

    ambient_candidates = [contact for contact in unlocked_contacts if contact.id not in {item.id for item in close_contacts}]
    for _ in range(random.randint(0, 2)):
        if not ambient_candidates:
            break
        contact = random.choice(ambient_candidates)
        ambient_candidates = [item for item in ambient_candidates if item.id != contact.id]
        queue_id = await schedule_moment_task(
            npc_id=contact.id,
            source="ambient_city",
            trigger_event="城市里发生了一个普通随机生活事件，适合低频补充氛围。",
            posting_goal="补充城市真实感，不抢关系事件展示位。",
            content_background={
                "scene": "天气、通勤、展览、便利店、加班或小成就中的一个生活片段",
                "subtext": "让 NPC 看起来有自己的生活",
                "avoid": ["强剧情", "硬贴用户", "刷屏"],
            },
            optional_background=["随机城市氛围"],
            scheduled_for=_daily_slot(slots, len(queue_ids)),
            priority=0.25,
            cooldown_key="ambient_city",
        )
        if queue_id:
            queue_ids.append(queue_id)
    return queue_ids


async def _publish_moment_task(task: ScheduledNpcActionRecord, *, published_at: datetime) -> str:
    normalized = await _generate_moment_payload(
        npc_id=task.npc_id,
        source=str((task.payload_json or {}).get("source", task.action_type)),
        scheduled_for=task.scheduled_for,
        task_payload=dict(task.payload_json or {}),
    )
    post_id = uuid4().hex
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(select(ScheduledNpcActionRecord).where(ScheduledNpcActionRecord.id == task.id))
        if record is None or record.status != "queued":
            return ""
        session.add(
            NpcFeedPostRecord(
                id=post_id,
                user_id=record.user_id,
                npc_id=record.npc_id,
                author_npc_id=record.npc_id,
                source=str(normalized.get("source", "")),
                visibility=str(normalized.get("visibility", "public")),
                emotion=str(normalized.get("emotion_tag", "")),
                content=str(normalized.get("text", "")),
                content_type=str(normalized.get("content_type", "text")),
                teaser=str(normalized.get("teaser", "")),
                asset_emoji=str(normalized.get("asset_emoji", "")),
                asset_label=str(normalized.get("asset_label", "")),
                asset_tone=str(normalized.get("asset_tone", "")),
                image_url=str(normalized.get("image_url", "")),
                image_prompt=str(normalized.get("image_prompt", "")),
                unlock_npc_id=str(normalized.get("unlock_npc_id", "")),
                reactions_json=[],
                payload_json=normalized,
                published_at=published_at,
            )
        )
        await append_moment_post_memory_with_session(
            session,
            user_id=record.user_id,
            npc_id=record.npc_id,
            moment_id=post_id,
            published_at=published_at,
            content=str(normalized.get("text", "")),
            payload=normalized,
        )
        record.status = "delivered"
        record.delivered_at = published_at
        await session.commit()

    moment_task = normalized.get("moment_task") if isinstance(normalized.get("moment_task"), dict) else {}
    content_bg = moment_task.get("content_background") if isinstance(moment_task.get("content_background"), dict) else {}
    if str(normalized.get("source", "")).strip() == "chat_milestone" or content_bg.get("source") == "chat_milestone":
        from app.services.social_trace_service import record_chat_to_moment_trace

        await record_chat_to_moment_trace(
            npc_id=task.npc_id,
            moment_task_id=task.id,
            post_id=post_id,
            content_background=content_bg,
        )
    from app.services.social_memory_service import spawn_post_ingest
    from app.services.moment_chat_initiative_service import spawn_npc_post_chat_initiative

    spawn_post_ingest(post_id)
    spawn_npc_post_chat_initiative(post_id)
    return post_id


async def _generate_moment_payload(
    *,
    npc_id: str,
    source: str,
    scheduled_for: datetime,
    task_payload: dict[str, Any],
) -> dict[str, Any]:
    contact = await get_contact(npc_id, allow_locked=True)
    session = await build_session(npc_id, mark_read=False, allow_locked=True)
    settings = get_settings()
    event_payload = {
        "npc": _npc_payload_for_moments(contact),
        "moment_task": {
            "trigger_event": str(task_payload.get("trigger_event", "")),
            "posting_goal": str(task_payload.get("posting_goal", "")),
            "content_background": dict(task_payload.get("content_background", {})) if isinstance(task_payload.get("content_background"), dict) else {},
            "optional_background": list(task_payload.get("optional_background", [])) if isinstance(task_payload.get("optional_background"), list) else [],
            "time_of_day": _infer_time_of_day(scheduled_for),
        },
        "recent_post_summary": _recent_post_summary_from_memory(session.memory.memory_entries),
        "relationship_memory": {
            "summary": session.memory.summary,
            "ta_perception": session.memory.ta_perception,
            "entries": list(session.memory.memory_entries[-4:]),
        },
        "relationship": {
            "stage": session.relationship.stage_label,
            "summary": session.relationship.summary or "尚未建立深厚联系",
            "ta_perception": session.memory.ta_perception or "初次接触，保持礼貌性社交距离",
        },
    }
    # Phase 1: Event Forge (候选事件锻造)
    started_at = datetime.now(timezone.utc)
    forge_result = await llm_adapter.agenerate_structured_json(
        task_name="moments_event_forge",
        system_prompt=MOMENTS_EVENT_FORGE_PROMPT,
        user_payload=event_payload,
        max_output_tokens=700,
        temperature=0.75,
        response_format=MOMENTS_EVENT_FORGE_FORMAT,
        response_model=MomentEventForgeResult,
        thinking="disabled",
    )
    forge_latency_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
    logger.info(
        "[MOMENTS] [INFO] phase=event_forge | npc_id=%s | latency_ms=%s | candidate_count=%s", 
        npc_id,
        forge_latency_ms,
        len(forge_result.get("candidate_events", [])) if forge_result else 0
    )

    # Phase 2: Moment Curator (筛选决策)
    curator_payload = {
        "candidate_events": forge_result.get("candidate_events", []) if forge_result else [],
        "npc": event_payload["npc"],
        "moment_task": event_payload["moment_task"],
        "relationship": event_payload["relationship"],
    }
    started_at = datetime.now(timezone.utc)
    event_result = await llm_adapter.agenerate_structured_json(
        task_name="moments_event_prep",
        system_prompt=MOMENTS_EVENT_PREP_PROMPT,
        user_payload=curator_payload,
        max_output_tokens=600,
        temperature=0.7,
        response_format=MOMENTS_EVENT_RESPONSE_FORMAT,
        response_model=MomentEventPrep,
        thinking="disabled",
    )
    if not event_result:
        logger.warning("[MOMENTS] [WARN] phase=event_curator_failed_using_fallback | npc_id=%s", npc_id)
        event_result = _fallback_event_result(event_payload["moment_task"])
        candidates = forge_result.get("candidate_events", []) if forge_result else []
        if candidates:
            event_result["event_summary"] = candidates[0].get("event_summary", event_result["event_summary"])
            event_result["observable_details"] = candidates[0].get("observable_details", event_result.get("observable_details", []))

    event_latency_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
    logger.info(
        "[MOMENTS] [INFO] phase=event_intent | npc_id=%s | latency_ms=%s | selected_id=%s | event_type=%s | image_count=%s",
        npc_id,
        event_latency_ms,
        event_result.get("selected_event_id", "fallback"),
        event_result.get("event_type", "unknown"),
        event_result.get("image_count", 0),
    )

    content_payload = {
        "npc": _npc_payload_for_moments(contact),
        "event_intent": event_result,
        "image_generation_requirements": {
            "image_count_range": "0-6",
            "image_types": ["scene", "person", "object", "mixed"],
            "avatar_reference_field": "use_npc_avatar_reference",
            "prompt_field": "prompt_core",
        },
    }
    started_at = datetime.now(timezone.utc)
    content_result = await llm_adapter.agenerate_structured_json(
        task_name="moments_task_content",
        system_prompt=MOMENTS_TASK_PROMPT,
        user_payload=content_payload,
        max_output_tokens=900,
        temperature=0.75,
        response_format=MOMENTS_CONTENT_RESPONSE_FORMAT,
        response_model=MomentTaskContent,
        thinking="disabled",
    ) or _fallback_content_result(event_result)
    content_latency_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
    images_config = _normalize_image_configs(content_result, fallback_count=_safe_int(event_result.get("suggested_image_count"), 1))
    logger.info(
        "[MOMENTS] [INFO] phase=content_json | npc_id=%s | latency_ms=%s | text_len=%s | images=%s",
        npc_id,
        content_latency_ms,
        len(str(content_result.get("moment_copy", content_result.get("text", "")))),
        len(images_config),
    )

    image_urls: list[str] = []
    image_prompts: list[str] = []
    if images_config and settings.moments_image_generation_enabled:
        try:
            images_data = await generate_and_store_images_batch(
                images=images_config,
                key_prefix=f"moments/{npc_id}",
                npc_avatar_url=str((contact.asset_profile or {}).get("avatar_url", "")) if any(bool(img.get("use_avatar_reference")) for img in images_config) else None,
                degradation_enabled=settings.moments_visual_degradation_enabled,
            )
            image_urls = [img["image_url"] for img in images_data if img.get("image_url")]
            image_prompts = [img["image_prompt"] for img in images_data if img.get("image_prompt")]
            failed_images = [img for img in images_data if img.get("error") or not img.get("image_url")]
            if failed_images:
                logger.warning(
                    "[MOMENTS] [WARN] phase=images_partial_failed | npc_id=%s | generated=%s | requested=%s | errors=%s",
                    npc_id,
                    len(image_urls),
                    len(images_config),
                    [str(img.get("error", "missing image_url"))[:160] for img in failed_images],
                )
        except Exception as exc:
            logger.warning("[MOMENTS] [WARN] phase=images_failed | npc_id=%s | error=%s", npc_id, exc)
            raise

    text = str(content_result.get("moment_copy", content_result.get("text", ""))).strip()
    if not text:
        text = _fallback_feed_text(contact.name, str(event_result.get("event_summary", "")), str(task_payload.get("posting_goal", "")))
    image_url = image_urls[0] if image_urls else ""
    image_prompt = image_prompts[0] if image_prompts else ""
    return {
        "source": source,
        "text": text,
        "image_urls": image_urls,
        "image_url": image_url,
        "image_prompts": image_prompts,
        "image_prompt": image_prompt,
        "emotion_tag": str(event_result.get("emotional_tone", "")),
        "visibility": str(event_result.get("intended_audience", "public")) or "public",
        "teaser": str(content_result.get("teaser", "")).strip() or _generate_teaser(text),
        "content_type": "image" if image_urls else "text",
        "location_hint": str(content_result.get("location_hint", "")).strip(),
        "event_summary": str(event_result.get("event_summary", "")),
        "hidden_subtext": str(_nested_get(event_result, ["npc_publish_intent", "hidden_subtext"])),
        "relationship_signal": str(_nested_get(event_result, ["npc_publish_intent", "relationship_signal"])),
        "chat_hint": str(content_result.get("interaction_hook", "")),
        "asset_tone": str((contact.asset_profile or {}).get("image_tone", "gentle")),
        "reactions": [],
        "moment_task": task_payload,
        "event_intent": event_result,
        "content_json": content_result,
        "notify_chat_hint": _should_notify_chat_hint(task_payload),
    }


def _should_notify_chat_hint(task_payload: dict[str, Any]) -> bool:
    content_bg = task_payload.get("content_background") if isinstance(task_payload.get("content_background"), dict) else {}
    return content_bg.get("source") == "chat_milestone"


async def _list_unlocked_contacts() -> list[Any]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.scalars(
            select(NpcDefinitionRecord)
            .where(NpcDefinitionRecord.is_active.is_(True))
            .order_by(NpcDefinitionRecord.name.asc(), NpcDefinitionRecord.id.asc())
        )
        definitions = result.all()
        contacts: list[Any] = []
        for definition in definitions:
            relation = await session.scalar(
                select(UserNpcRelationshipRecord).where(
                    UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                    UserNpcRelationshipRecord.npc_id == definition.id,
                )
            )
            if relation is None or relation.relationship_stage_code == "locked":
                continue
            contacts.append(await get_contact(definition.id))
        return contacts


async def _top_recent_contacts(*, limit: int) -> list[Any]:
    factory = db_core.get_session_factory()
    since = datetime.now(timezone.utc) - timedelta(days=7)
    async with factory() as session:
        rows = (
            await session.execute(
                select(ConversationMessage.npc_id, func.count(ConversationMessage.id))
                .where(ConversationMessage.user_id == DEFAULT_USER_ID, ConversationMessage.created_at >= since)
                .group_by(ConversationMessage.npc_id)
                .order_by(func.count(ConversationMessage.id).desc(), ConversationMessage.npc_id.asc())
                .limit(limit)
            )
        ).all()
        contacts: list[Any] = []
        seen: set[str] = set()
        for npc_id, _ in rows:
            npc_id = str(npc_id)
            if not npc_id or npc_id in seen:
                continue
            relation = await session.scalar(
                select(UserNpcRelationshipRecord).where(
                    UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                    UserNpcRelationshipRecord.npc_id == npc_id,
                )
            )
            if relation is None or relation.relationship_stage_code == "locked":
                continue
            contacts.append(await get_contact(npc_id))
            seen.add(npc_id)
        if len(contacts) < limit:
            for contact in await _list_unlocked_contacts():
                if contact.id in seen:
                    continue
                contacts.append(contact)
                seen.add(contact.id)
                if len(contacts) >= limit:
                    break
        return contacts[:limit]


async def _locked_discovery_contacts(*, limit: int) -> list[Any]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.scalars(
            select(NpcDefinitionRecord)
            .join(
                UserNpcRelationshipRecord,
                (UserNpcRelationshipRecord.npc_id == NpcDefinitionRecord.id)
                & (UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID),
            )
            .where(
                NpcDefinitionRecord.is_active.is_(True),
                UserNpcRelationshipRecord.relationship_stage_code == "locked",
            )
            .order_by(NpcDefinitionRecord.id.asc())
            .limit(limit)
        )
        definitions = result.all()
    return [await get_contact(definition.id, allow_locked=True) for definition in definitions]


async def feed_post_record_to_response(
    record: NpcFeedPostRecord,
    *,
    user_nickname: str | None = None,
) -> ChannelPostResponse:
    if user_nickname is None:
        profile = await get_or_create_user_profile(DEFAULT_USER_ID)
        user_nickname = str(profile.get("nickname", "") or "")

    author: NpcDefinitionRecord | None = None
    target_relation: UserNpcRelationshipRecord | None = None
    if not is_user_post(record):
        factory = db_core.get_session_factory()
        async with factory() as session:
            author = await session.scalar(
                select(NpcDefinitionRecord).where(
                    NpcDefinitionRecord.id == (record.author_npc_id or record.npc_id)
                )
            )
            if record.unlock_npc_id:
                target_relation = await session.scalar(
                    select(UserNpcRelationshipRecord).where(
                        UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                        UserNpcRelationshipRecord.npc_id == record.unlock_npc_id,
                    )
                )

    author_name, author_avatar_url = resolve_author_display(
        record, author=author, user_nickname=user_nickname or ""
    )
    unlock_npc_id, is_contact_unlocked, greet_label = resolve_greet_fields(record, target_relation)

    payload = record.payload_json or {}
    image_urls = list(payload.get("image_urls", [])) if isinstance(payload.get("image_urls"), list) else []
    if not image_urls and record.image_url:
        image_urls = [record.image_url]

    reactions = [
        ChannelReaction(emoji=str(item.get("emoji", "")), count=int(item.get("count", 0)))
        for item in (record.reactions_json or [])
        if str(item.get("emoji", "")).strip()
    ]

    comments = []
    comments_raw = payload.get("comments", []) if isinstance(payload.get("comments"), list) else []
    for c in comments_raw:
        if isinstance(c, dict):
            comments.append(
                ChannelComment(
                    id=str(c.get("id", "")),
                    author=str(c.get("author", "")),
                    author_npc_id=str(c.get("author_npc_id", "")),
                    avatar_url=str(c.get("avatar_url", "")),
                    content=str(c.get("content", "")),
                    created_at=str(c.get("created_at", "")),
                    is_reply=bool(c.get("is_reply", False)),
                    reply_to_author=str(c.get("reply_to_author", "")),
                )
            )

    time_label = _format_time_label(record.published_at)
    return ChannelPostResponse(
        id=record.id,
        author=author_name,
        author_npc_id=record.author_npc_id or record.npc_id,
        author_avatar_url=author_avatar_url,
        emotion=record.emotion,
        time=time_label,
        created_at=record.published_at.isoformat() if record.published_at else "",
        time_context=format_time_context(record.published_at, display_time=time_label),
        content=record.content,
        content_type=record.content_type,
        asset_emoji=record.asset_emoji,
        asset_label=record.asset_label,
        asset_tone=record.asset_tone,
        image_url=record.image_url,
        image_urls=image_urls,
        image_prompt=record.image_prompt,
        location_hint=str(payload.get("location_hint", "")),
        event_summary=str(payload.get("event_summary", "")),
        teaser=record.teaser,
        reactions=reactions,
        comments=comments,
        unlock_npc_id=unlock_npc_id,
        is_contact_unlocked=is_contact_unlocked,
        greet_label=greet_label,
    )


async def _feed_post_record_to_response(record: NpcFeedPostRecord) -> ChannelPostResponse:
    return await feed_post_record_to_response(record)



def _next_daily_slots(now: datetime) -> list[datetime]:
    slots = []
    for hour in (8, 12, 22):
        candidate = now.astimezone(timezone.utc).replace(hour=hour, minute=0, second=0, microsecond=0)
        if candidate <= now.astimezone(timezone.utc):
            candidate += timedelta(days=1)
        slots.append(candidate)
    return slots


def _natural_daily_slots(now: datetime, *, count: int) -> list[datetime]:
    current = now.astimezone(timezone.utc)
    windows = [(7, 9), (11, 13), (17, 19), (21, 23), (20, 22), (12, 13)]
    slots: list[datetime] = []
    for index in range(count):
        start_hour, end_hour = windows[index % len(windows)]
        candidate = current.replace(
            hour=random.randint(start_hour, end_hour),
            minute=random.randint(0, 59),
            second=0,
            microsecond=0,
        )
        if candidate <= current:
            candidate += timedelta(days=1)
        slots.append(candidate)
    return sorted(slots)


def _daily_slot(slots: list[datetime], index: int) -> datetime:
    if not slots:
        return datetime.now(timezone.utc) + timedelta(hours=1)
    return slots[min(index, len(slots) - 1)]


async def _daily_moment_candidates_already_seeded(*, user_id: str, now: datetime) -> bool:
    current = now.astimezone(timezone.utc)
    day_start = current.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1)
    factory = db_core.get_session_factory()
    async with factory() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == user_id,
                ScheduledNpcActionRecord.action_type.in_(["moment_task", "feed_post"]),
                ScheduledNpcActionRecord.created_at >= day_start,
                ScheduledNpcActionRecord.created_at < day_end,
                ScheduledNpcActionRecord.payload_json["source"].as_string().in_(MOMENT_DAILY_AUTO_SOURCES),
            )
        )
    return int(count or 0) > 0


def _daily_world_event_trigger(now: datetime) -> str:
    local_time = now.astimezone()
    weekday = local_time.strftime("%A")
    date_label = local_time.strftime("%Y-%m-%d")
    if weekday in {"Saturday", "Sunday"}:
        return f"{date_label} 是周末，适合让 NPC 发一条不围着用户转的生活侧影。"
    return f"{date_label} 是普通工作日，适合让 NPC 用通勤、天气、加班或街边细节增加真实世界感。"


def _infer_time_of_day(scheduled_for: datetime) -> str:
    hour = scheduled_for.astimezone().hour
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 14:
        return "noon"
    if 14 <= hour < 18:
        return "afternoon"
    if 18 <= hour < 22:
        return "evening"
    return "night"


def _format_time_label(published_at: datetime | None) -> str:
    if published_at is None:
        return "刚刚"
    return published_at.astimezone().strftime("%m-%d %H:%M")


def _fallback_feed_text(contact_name: str, summary: str, suspense_hint: str) -> str:
    if suspense_hint:
        return f"{suspense_hint}。"
    if summary:
        compact = summary[:40].rstrip("。")
        return f"{contact_name} 记录了一件小事：{compact}。"
    return f"{contact_name} 发了一条新的生活记录。"


def _generate_teaser(text: str) -> str:
    if not text:
        return ""
    compact = text[:50].strip()
    if len(compact) >= 50:
        compact = compact[:50] + "…"
    return compact


def _npc_payload_for_moments(contact: Any) -> dict[str, Any]:
    raw_asset_profile = getattr(contact, "asset_profile", {})
    raw_core_tags = getattr(contact, "core_tag_profile", {})
    raw_topic_profile = getattr(contact, "topic_profile", {})
    asset_profile = raw_asset_profile if isinstance(raw_asset_profile, dict) else {}
    core_tags = raw_core_tags if isinstance(raw_core_tags, dict) else {}
    topic_profile = raw_topic_profile if isinstance(raw_topic_profile, dict) else {}
    generative_core = asset_profile.get("generative_display_core")
    if not isinstance(generative_core, dict):
        generative_core = {}
    return {
        "name": contact.name,
        "gender": getattr(contact, "gender", ""),
        "age": getattr(contact, "age", 0),
        "role": contact.role,
        "role_label": getattr(contact, "role_label", ""),
        "public_identity": getattr(contact, "public_identity", ""),
        "background_summary": _compact_text(getattr(contact, "background_story", ""), 180),
        "social_presence": getattr(contact, "social_presence", ""),
        "channel_style": getattr(contact, "social_presence", ""),
        "visual_impression": getattr(contact, "visual_impression", ""),
        "interaction_style": getattr(contact, "interaction_style", ""),
        "caring_style": getattr(contact, "caring_style", ""),
        "core_tags": {
            "display_tags": _safe_string_list(core_tags.get("display_tags"), limit=6),
            "identity_tags": _safe_string_list(core_tags.get("identity_tags"), limit=6),
            "personality_tags": _safe_string_list(core_tags.get("personality_tags"), limit=6),
            "voice_tags": _safe_string_list(core_tags.get("voice_tags"), limit=6),
        },
        "topic_profile": {
            "likes": _safe_string_list(topic_profile.get("likes"), limit=6),
            "expertise": _safe_string_list(topic_profile.get("expertise"), limit=6),
            "soft_boundaries": _safe_string_list(topic_profile.get("soft_boundaries"), limit=4),
        },
        "asset_profile": {
            "image_tone": asset_profile.get("image_tone", "gentle"),
            "avatar_prompt": asset_profile.get("avatar_prompt", ""),
            "avatar_url": asset_profile.get("avatar_url", ""),
        },
        "generative_display_core": generative_core,
        "plotline_recommendations": list(getattr(contact, "plotline_recommendations", []) or [])[:5],
    }


def _recent_post_summary_from_memory(entries: list[str]) -> str:
    values = [item.strip() for item in entries if item and item.strip()]
    if not values:
        return ""
    return values[-1]


def _fallback_event_result(task_payload: dict[str, Any]) -> dict[str, Any]:
    background = task_payload.get("content_background", {}) if isinstance(task_payload.get("content_background"), dict) else {}
    event_summary = str(task_payload.get("trigger_event", "")).strip() or str(background.get("scene", "")).strip() or "普通生活切片"
    detail = str(background.get("scene", "")).strip() or event_summary
    
    # 动态匹配图片数量 (0-6)
    text_to_search = f"{task_payload.get('trigger_event', '')} {task_payload.get('posting_goal', '')} {background.get('scene', '')}".lower()
    
    count = 1
    for word, val in [("6张", 6), ("5张", 5), ("4张", 4), ("3张", 3), ("2张", 2),
                      ("six", 6), ("five", 5), ("four", 4), ("three", 3), ("two", 2),
                      ("多图", 3), ("multi", 3)]:
        if word in text_to_search:
            count = val
            break
    else:
        # 如果没有显式指定，使用概率随机 1-4 张
        count = random.choices([1, 2, 3, 4], weights=[30, 40, 20, 10])[0]
        
    roles = []
    for i in range(count):
        if i == 0:
            roles.append("self_portrait" if any(w in text_to_search for w in ("npc", "上镜", "自拍", "人像", "肖像")) else "scene_establishing")
        elif i == 1:
            roles.append("detail_closeup")
        elif i == 2:
            roles.append("object")
        else:
            roles.append("scene_establishing")
            
    return {
        "event_type": "daily_life",
        "event_summary": _compact_text(event_summary, 20),
        "why_this_happened": str(task_payload.get("posting_goal", "")).strip() or "任务背景提供了一个可公开记录的生活切面",
        "why_postable": "这件事可以作为普通生活记录公开呈现",
        "posting_motivation": str(task_payload.get("posting_goal", "")) or "单纯记录",
        "emotional_tone": "平静",
        "intended_audience": "public",
        "content_mode": "record",
        "observable_details": [detail] if detail else [],
        "self_presence_level": "selfie" if "self_portrait" in roles else "none",
        "image_display_strategy": "多图生活记录" if count > 1 else "普通生活记录",
        "image_count": count,
        "image_narrative_roles": roles,
        "suggested_image_count": count,
        "suggested_publish_style": "普通生活记录",
        "npc_publish_intent": {
            "surface_reason": "记录一件普通生活小事",
            "display_goal": "展示 NPC 的生活仍在自然发生",
            "audience_signal": "public",
            "hidden_subtext": str(background.get("subtext", "")),
            "relationship_signal": "",
        },
    }


def _fallback_content_result(event_result: dict[str, Any]) -> dict[str, Any]:
    count = _safe_int(event_result.get("image_count"), 1)
    roles = event_result.get("image_narrative_roles", [])
    role_list = [str(item).strip() for item in roles if str(item).strip()] if isinstance(roles, list) else []
    if not role_list:
        role_list = ["scene_establishing"] * count
    images = []
    for index in range(count):
        role = role_list[index] if index < len(role_list) else role_list[-1]
        images.append(
            {
                "index": index,
                "role": role,
                "narrative_purpose": "补充生活细节",
                "prompt": _default_prompt_for_role(role),
                "use_avatar_reference": role in {"self_portrait", "companion_or_object", "companion"},
                "aspect_ratio": _default_aspect_for_role(role),
                "resolution": "1k",
            }
        )
    return {
        "moment_copy": str(event_result.get("posting_motivation", "")) or str(event_result.get("event_summary", "")),
        "location_hint": "",
        "images": images,
    }


def _normalize_image_configs(content_result: dict[str, Any], *, fallback_count: int = 1) -> list[dict[str, Any]]:
    raw_images = content_result.get("images")
    if raw_images is None or not isinstance(raw_images, list):
        raw_images = _fallback_content_result({"image_count": fallback_count}).get("images", [])
    normalized: list[dict[str, Any]] = []
    for image in raw_images[:6]:
        if not isinstance(image, dict):
            continue
        image_type = _normalize_image_type(str(image.get("image_type", image.get("role", "scene"))))
        prompt = str(image.get("prompt_core", image.get("prompt", ""))).strip()
        if not prompt:
            prompt = _default_prompt_for_role(str(image.get("role", image_type)))
        
        role = _pipeline_role_for_image_type(image_type)
        use_avatar_ref = bool(image.get("use_npc_avatar_reference", image.get("use_avatar_reference", False)))
        # 80/20 Rule: Enforce avatar reference if the photo represents a person
        if image_type == "person" or role in {"self_portrait", "companion"}:
            use_avatar_ref = True

        normalized.append(
            {
                "prompt": prompt,
                "role": role,
                "aspect_ratio": _normalize_aspect_ratio(str(image.get("suggested_aspect_ratio", image.get("aspect_ratio", ""))), image_type),
                "resolution": str(image.get("resolution", "1k")) or "1k",
                "use_avatar_reference": use_avatar_ref,
            }
        )
    if not normalized and content_result.get("images") is None:
        normalized.append(
            {
                "prompt": _default_prompt_for_role("scene_establishing"),
                "role": "scene_establishing",
                "aspect_ratio": "4:3",
                "resolution": "1k",
                "use_avatar_reference": False,
            }
        )
    return normalized


def _normalize_image_type(value: str) -> str:
    normalized = value.strip().lower()
    if normalized in {"scene", "scene_establishing", "landscape"}:
        return "scene"
    if normalized in {"person", "self_portrait", "companion", "companion_or_object"}:
        return "person"
    if normalized in {"object", "detail", "detail_closeup"}:
        return "object"
    if normalized in {"mixed", "mood", "ambient_mood"}:
        return "mixed"
    return "scene"


def _pipeline_role_for_image_type(image_type: str) -> str:
    if image_type == "person":
        return "self_portrait"
    if image_type == "object":
        return "object"
    if image_type == "mixed":
        return "companion"
    return "scene_establishing"


def _normalize_aspect_ratio(value: str, image_type: str) -> str:
    normalized = value.strip()
    if normalized in {"1:1", "3:4", "4:3", "16:9"}:
        return normalized
    if image_type == "person":
        return "3:4"
    if image_type == "object":
        return "1:1"
    if image_type == "mixed":
        return "1:1"
    return "4:3"


def _default_aspect_for_role(role: str) -> str:
    if role in {"self_portrait", "companion"}:
        return "3:4"
    if role in {"object", "detail_closeup"}:
        return "1:1"
    return "4:3"


def _default_prompt_for_role(role: str) -> str:
    mapping = {
        "self_portrait": "A candid smartphone photo of a young adult standing naturally in an everyday scene, unposed, side-lit, with a casual expression and no studio feeling.",
        "companion": "A candid smartphone photo capturing a natural everyday moment with another person nearby, unposed, slightly imperfect framing, relaxed atmosphere.",
        "scene_establishing": "An everyday smartphone photo of a city or home scene, soft ambient light, slightly imperfect framing, natural details, casual snapshot feeling.",
        "detail_closeup": "A close-up everyday smartphone photo of a small detail from daily life, shallow focus, natural texture, casual snapshot feeling.",
        "object": "An everyday object photographed casually on a phone, slightly cluttered background, natural shadows, unposed and ordinary.",
        "mood": "A moody everyday smartphone photo, ambient light, soft focus, slight grain, casual snapshot feeling.",
    }
    return mapping.get(role, mapping["scene_establishing"])


def _safe_int(value: Any, default: int) -> int:
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def _nested_get(payload: dict[str, Any], path: list[str]) -> str:
    current: Any = payload
    for key in path:
        if not isinstance(current, dict):
            return ""
        current = current.get(key, "")
    return str(current).strip()


def _compact_text(value: str, limit: int) -> str:
    text = " ".join(value.strip().split())
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}…"


def _safe_string_list(value: Any, *, limit: int) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:limit]


def _random_scheduled_time(now: datetime, publish_window_minutes: list[int] | tuple[int, int] | None) -> datetime:
    current = now.astimezone(timezone.utc)
    if isinstance(publish_window_minutes, (list, tuple)) and len(publish_window_minutes) >= 2:
        low = max(0, int(publish_window_minutes[0]))
        high = max(low + 1, int(publish_window_minutes[1]))
        return current + timedelta(minutes=random.randint(low, high))
    hour_blocks = [8, 12, 18, 22]
    target_hour = random.choice(hour_blocks)
    candidate = current.replace(hour=target_hour, minute=random.randint(0, 59), second=0, microsecond=0)
    if candidate <= current:
        candidate += timedelta(days=1)
    return candidate
