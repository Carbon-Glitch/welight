from __future__ import annotations

import asyncio
import json
import logging
import random
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from app.core import db as db_core
from app.models import NpcDefinitionRecord, NpcFeedPostRecord, UserNpcRelationshipRecord, UserNpcMemoryRecord
from app.schemas.channel import ChannelPostCreateRequest, ChannelPostResponse
from app.services.channel_post_mapper import USER_AUTHOR_NPC_ID, is_user_post
from app.services.character_runtime import DEFAULT_USER_ID
from app.services.feed_media_service import cleanup_feed_images, feed_image_payloads, store_feed_images
from app.services.llm_adapter import llm_adapter
from app.services.prompt_loader import load_prompt
from app.services.user_profile_service import get_or_create_user_profile

logger = logging.getLogger(__name__)

MOMENTS_USER_POST_COMMENT_PROMPT = load_prompt(
    "channel/moments_user_post_comment_agent.txt",
    fallback="你是真实微信用户，评论对方朋友圈，简短自然。",
)


async def pick_unlocked_relationships_for_reaction(*, limit: int = 2) -> list[UserNpcRelationshipRecord]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        records = (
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
                .limit(limit)
            )
        ).all()
    return list(records)


async def create_user_channel_post(payload: ChannelPostCreateRequest) -> ChannelPostResponse:
    content = (payload.content or "").strip()
    image_inputs = [
        {"image_base64": item.image_base64, "image_content_type": item.image_content_type}
        for item in payload.images
    ]
    if not content and not image_inputs:
        raise ValueError("请填写文字或选择至少一张图片。")

    post_id = uuid4().hex
    profile = await get_or_create_user_profile(DEFAULT_USER_ID)
    user_nickname = str(profile.get("nickname", "") or "")

    image_urls: list[str] = []
    if image_inputs:
        image_urls = store_feed_images(post_id, images=feed_image_payloads(image_inputs))

    now = datetime.now(timezone.utc)
    payload_json: dict[str, Any] = {
        "author_type": "user",
        "comments": [],
        "image_urls": image_urls,
        "location_hint": (payload.location_hint or "").strip(),
    }

    record = NpcFeedPostRecord(
        id=post_id,
        user_id=DEFAULT_USER_ID,
        npc_id=USER_AUTHOR_NPC_ID,
        author_npc_id=USER_AUTHOR_NPC_ID,
        source="user_post",
        visibility=(payload.visibility or "public").strip() or "public",
        emotion="",
        content=content,
        content_type="image" if image_urls else "text",
        teaser="",
        asset_emoji="",
        asset_label="",
        asset_tone="",
        image_url=image_urls[0] if image_urls else "",
        image_prompt="",
        unlock_npc_id="",
        reactions_json=[],
        payload_json=payload_json,
        published_at=now,
        created_at=now,
    )

    factory = db_core.get_session_factory()
    try:
        async with factory() as session:
            session.add(record)
            await session.commit()
    except Exception:
        cleanup_feed_images(post_id)
        raise

    asyncio.create_task(_schedule_user_post_npc_reactions(post_id))
    from app.services.social_memory_service import spawn_post_ingest

    spawn_post_ingest(post_id)
    from app.services.moment_chat_initiative_service import spawn_user_post_chat_initiatives

    spawn_user_post_chat_initiatives(post_id)

    from app.services.channel_feed_service import feed_post_record_to_response as map_feed_post

    return await map_feed_post(record, user_nickname=user_nickname)


async def list_user_channel_posts() -> list[ChannelPostResponse]:
    factory = db_core.get_session_factory()
    profile = await get_or_create_user_profile(DEFAULT_USER_ID)
    user_nickname = str(profile.get("nickname", "") or "")

    async with factory() as session:
        records = (
            await session.scalars(
                select(NpcFeedPostRecord)
                .where(
                    NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                    NpcFeedPostRecord.author_npc_id == USER_AUTHOR_NPC_ID,
                )
                .order_by(NpcFeedPostRecord.published_at.desc(), NpcFeedPostRecord.id.desc())
            )
        ).all()

    from app.services.channel_feed_service import feed_post_record_to_response as map_feed_post

    return [await map_feed_post(record, user_nickname=user_nickname) for record in records]


async def _schedule_user_post_npc_reactions(post_id: str) -> None:
    relations = await pick_unlocked_relationships_for_reaction(limit=2)
    if not relations:
        logger.info(
            "[MOMENTS] [INFO] user_post_reaction_skipped | post_id=%s | reason=no_unlocked_contacts | best_effort=true",
            post_id,
        )
        return

    for index, relation in enumerate(relations):
        delay = random.uniform(3, 12) + index * random.uniform(1, 3)
        asyncio.create_task(
            _apply_user_post_npc_reaction(post_id, relation.npc_id, delay_seconds=delay)
        )
    logger.info(
        "[MOMENTS] [INFO] user_post_reaction_scheduled | post_id=%s | npc_count=%s | best_effort=true",
        post_id,
        len(relations),
    )


async def _apply_user_post_npc_reaction(post_id: str, npc_id: str, *, delay_seconds: float) -> None:
    await asyncio.sleep(delay_seconds)
    with_comment = random.random() < 0.5
    if with_comment:
        comment_text = await _generate_npc_comment_on_user_post(post_id, npc_id)
        if comment_text:
            await _append_npc_comment_to_post(post_id, npc_id, comment_text)
    await _increment_post_reaction(post_id, "❤️")


async def _generate_npc_comment_on_user_post(post_id: str, npc_id: str) -> str:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(
                NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                NpcFeedPostRecord.id == post_id,
            )
        )
        if record is None or not is_user_post(record):
            return ""
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == npc_id,
            )
        )
        memory = await session.scalar(
            select(UserNpcMemoryRecord).where(
                UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
                UserNpcMemoryRecord.npc_id == npc_id,
            )
        )
        if definition is None or relation is None:
            return ""

        payload = dict(record.payload_json or {})
        asset_profile = dict(definition.asset_profile_json or {})
        user_message = json.dumps(
            {
                "npc": {
                    "name": definition.name,
                    "role": definition.occupation,
                    "channel_style": str(asset_profile.get("channel_style", "")),
                },
                "post": {
                    "content": record.content,
                    "location_hint": str(payload.get("location_hint", "")),
                    "has_images": bool(payload.get("image_urls") or record.image_url),
                },
                "relationship": {
                    "stage": relation.relationship_stage_label,
                    "summary": relation.relationship_summary or "尚未建立深厚联系",
                    "ta_perception": (memory.ta_perception if memory else "") or "初次接触，保持礼貌性社交距离",
                },
            },
            ensure_ascii=False,
        )
        try:
            result = await llm_adapter.agenerate_reply(
                system_prompt=MOMENTS_USER_POST_COMMENT_PROMPT,
                history=[],
                user_message=user_message,
                npc_name=definition.name,
            )
            return (result.text or "").strip()
        except Exception as exc:
            logger.warning(
                "[MOMENTS] [WARN] user_post_comment_failed | post_id=%s | npc_id=%s | error=%s",
                post_id,
                npc_id,
                exc,
            )
            return ""


async def _append_npc_comment_to_post(post_id: str, npc_id: str, comment_text: str) -> None:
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
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        if definition is None:
            return
        payload = dict(record.payload_json or {})
        comments: list[dict] = list(payload.get("comments", [])) if isinstance(payload.get("comments"), list) else []
        comments.append(
            {
                "id": f"nc_{uuid4().hex[:12]}",
                "author": definition.name,
                "author_npc_id": npc_id,
                "avatar_url": definition.avatar_url,
                "content": comment_text,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "is_reply": False,
                "reply_to_author": "",
            }
        )
        payload["comments"] = comments
        record.payload_json = payload
        await session.commit()
        logger.info(
            "[MOMENTS] [INFO] user_post_npc_comment | post_id=%s | npc_id=%s | len=%s",
            post_id,
            npc_id,
            len(comment_text),
        )


async def _increment_post_reaction(post_id: str, emoji: str) -> None:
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
        reactions = list(record.reactions_json or [])
        for item in reactions:
            if str(item.get("emoji", "")).strip() == emoji:
                item["count"] = int(item.get("count", 0)) + 1
                break
        else:
            reactions.append({"emoji": emoji, "count": 1})
        record.reactions_json = reactions
        await session.commit()
