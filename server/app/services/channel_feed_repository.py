from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select

from app.core import db as db_core
from app.models import NpcFeedPostRecord, ScheduledNpcActionRecord
from app.services.moment_memory_service import append_moment_post_memory_with_session



async def enqueue_feed_item(
    *,
    user_id: str,
    npc_id: str,
    source: str,
    visibility: str,
    unlock_npc_id: str,
    payload: dict,
    scheduled_for: datetime,
) -> str:
    factory = db_core.get_session_factory()
    async with factory() as session:
        queue_id = uuid4().hex
        action_payload = dict(payload)
        action_payload["source"] = source
        action_payload["visibility"] = visibility
        action_payload["unlock_npc_id"] = unlock_npc_id
        session.add(
            ScheduledNpcActionRecord(
                id=queue_id,
                user_id=user_id,
                npc_id=npc_id,
                action_type="feed_post",
                payload_json=action_payload,
                status="queued",
                scheduled_for=scheduled_for,
            )
        )
        await session.commit()
        return queue_id


async def enqueue_moment_task(
    *,
    user_id: str,
    npc_id: str,
    source: str,
    payload: dict,
    scheduled_for: datetime,
) -> str:
    factory = db_core.get_session_factory()
    async with factory() as session:
        queue_id = uuid4().hex
        action_payload = dict(payload)
        action_payload["source"] = source
        session.add(
            ScheduledNpcActionRecord(
                id=queue_id,
                user_id=user_id,
                npc_id=npc_id,
                action_type="moment_task",
                payload_json=action_payload,
                status="queued",
                scheduled_for=scheduled_for,
            )
        )
        await session.commit()
        return queue_id


async def publish_due_feed_items(*, user_id: str, now: datetime | None = None) -> list[str]:
    current = now or datetime.now(timezone.utc)
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.scalars(
            select(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == user_id,
                ScheduledNpcActionRecord.action_type == "feed_post",
                ScheduledNpcActionRecord.status == "queued",
                ScheduledNpcActionRecord.scheduled_for <= current,
            )
            .order_by(ScheduledNpcActionRecord.scheduled_for.asc(), ScheduledNpcActionRecord.id.asc())
        )
        queue_records = result.all()
        delivered_ids: list[str] = []
        for record in queue_records:
            post_id = uuid4().hex
            payload = dict(record.payload_json or {})
            session.add(
                NpcFeedPostRecord(
                    id=post_id,
                    user_id=record.user_id,
                    npc_id=record.npc_id,
                    author_npc_id=str(payload.get("author_npc_id", "")) or record.npc_id,
                    source=str(payload.get("source", "")),
                    visibility=str(payload.get("visibility", "public")),
                    emotion=str(payload.get("emotion_tag", "")),
                    content=str(payload.get("text", "")),
                    content_type=str(payload.get("content_type", "text")),
                    teaser=str(payload.get("teaser", "")),
                    asset_emoji=str(payload.get("asset_emoji", "")),
                    asset_label=str(payload.get("asset_label", "")),
                    asset_tone=str(payload.get("asset_tone", "")),
                    image_url=str(payload.get("image_url", "")),
                    image_prompt=str(payload.get("image_prompt", "")),
                    unlock_npc_id=str(payload.get("unlock_npc_id", "")),
                    reactions_json=list(payload.get("reactions", [])) if isinstance(payload.get("reactions"), list) else [],
                    payload_json=payload,
                    published_at=current,
                )
            )
            await append_moment_post_memory_with_session(
                session,
                user_id=record.user_id,
                npc_id=record.npc_id,
                moment_id=post_id,
                published_at=current,
                content=str(payload.get("text", "")),
                payload=payload,
            )
            record.status = "delivered"
            record.delivered_at = current
            delivered_ids.append(post_id)
        await session.commit()
        return delivered_ids


async def list_published_feed_posts(*, user_id: str, limit: int = 50) -> list[NpcFeedPostRecord]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.scalars(
            select(NpcFeedPostRecord)
            .where(NpcFeedPostRecord.user_id == user_id)
            .order_by(NpcFeedPostRecord.published_at.desc(), NpcFeedPostRecord.created_at.desc())
            .limit(limit)
        )
        return result.all()


async def get_published_feed_post(post_id: str) -> NpcFeedPostRecord | None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        return await session.scalar(select(NpcFeedPostRecord).where(NpcFeedPostRecord.id == post_id))


async def add_reaction_to_published_feed_post(post_id: str, emoji: str) -> NpcFeedPostRecord | None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(select(NpcFeedPostRecord).where(NpcFeedPostRecord.id == post_id))
        if record is None:
            return None
        reactions = list(record.reactions_json or [])
        for item in reactions:
            if str(item.get("emoji", "")) == emoji:
                item["count"] = int(item.get("count", 0)) + 1
                record.reactions_json = reactions
                await session.commit()
                return record
        reactions.append({"emoji": emoji, "count": 1})
        record.reactions_json = reactions
        await session.commit()
        return record
