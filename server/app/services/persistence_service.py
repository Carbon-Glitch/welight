from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core import db as db_core
from app.core.queue import enqueue_job
from app.models import ConversationMessage, NpcStateRecord, ScheduledJob

DEFAULT_USER_ID = "guest-local"


def _session_factory():
    current_factory = db_core.session_factory
    if current_factory is None:
        db_core.init_db()
        current_factory = db_core.session_factory
    if current_factory is None:
        raise RuntimeError("Database session factory is not initialized.")
    return current_factory


async def ensure_npc_seeded(
    npc_id: str,
    *,
    seed_state: dict[str, float],
    relationship_stage: str,
    seed_messages: list[dict[str, Any]],
) -> None:
    factory = _session_factory()
    async with factory() as session:
        await _ensure_npc_seeded_with_session(
            session,
            npc_id=npc_id,
            seed_state=seed_state,
            relationship_stage=relationship_stage,
            seed_messages=seed_messages,
        )
        await session.commit()


async def fetch_state(npc_id: str) -> dict[str, Any]:
    factory = _session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcStateRecord).where(
                NpcStateRecord.user_id == DEFAULT_USER_ID,
                NpcStateRecord.npc_id == npc_id,
            )
        )
        if record is None:
            raise RuntimeError(f"NpcStateRecord missing for npc_id={npc_id}.")

        return {
            "trust": record.trust,
            "value": record.value,
            "availability": record.availability,
            "dopamine": record.dopamine,
            "cortisol": record.cortisol,
            "oxytocin": record.oxytocin,
            "serotonin": record.serotonin,
            "fear_of_loss": record.fear_of_loss,
            "relationship_stage": record.relationship_stage,
        }


async def apply_state_delta(npc_id: str, delta: dict[str, float], relationship_stage: str) -> dict[str, float]:
    factory = _session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcStateRecord).where(
                NpcStateRecord.user_id == DEFAULT_USER_ID,
                NpcStateRecord.npc_id == npc_id,
            )
        )
        if record is None:
            raise RuntimeError(f"NpcStateRecord missing for npc_id={npc_id}.")

        for key, value in delta.items():
            current = getattr(record, key)
            setattr(record, key, max(0.0, min(1.0, round(current + value, 3))))
        record.relationship_stage = relationship_stage
        await session.commit()

        return {
            "trust": record.trust,
            "value": record.value,
            "availability": record.availability,
            "dopamine": record.dopamine,
            "cortisol": record.cortisol,
            "oxytocin": record.oxytocin,
            "serotonin": record.serotonin,
            "fear_of_loss": record.fear_of_loss,
        }


async def append_message_record(
    npc_id: str,
    *,
    message_id: str,
    sender: str,
    text: str,
    content_type: str,
    asset_id: str,
    asset_emoji: str,
    asset_label: str,
    asset_tone: str,
    image_url: str,
    image_prompt: str,
    count_as_unread: bool,
) -> dict[str, Any]:
    factory = _session_factory()
    async with factory() as session:
        message = ConversationMessage(
            id=message_id,
            conversation_id=npc_id,
            sender_type=sender,
            sender_id=npc_id if sender == "npc" else "",
            content_type=content_type,
            text=text,
            asset_id=asset_id,
            status="unread" if sender == "npc" and count_as_unread else "sent",
            metadata_json={
                "asset_emoji": asset_emoji,
                "asset_label": asset_label,
                "asset_tone": asset_tone,
                "image_url": image_url,
                "image_prompt": image_prompt,
            },
        )
        session.add(message)
        await session.commit()
        return _message_to_dict(message)


async def fetch_messages(npc_id: str) -> list[dict[str, Any]]:
    factory = _session_factory()
    async with factory() as session:
        result = await session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == npc_id)
            .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
        )
        return [_message_to_dict(message) for message in result.all()]


async def count_user_messages_db(npc_id: str) -> int:
    factory = _session_factory()
    async with factory() as session:
        result = await session.scalar(
            select(func.count())
            .select_from(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == npc_id,
                ConversationMessage.sender_type == "user",
            )
        )
        return int(result or 0)


async def unread_npc_messages_count(npc_id: str) -> int:
    factory = _session_factory()
    async with factory() as session:
        result = await session.scalar(
            select(func.count())
            .select_from(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == npc_id,
                ConversationMessage.sender_type == "npc",
                ConversationMessage.status == "unread",
            )
        )
        return int(result or 0)


async def mark_npc_messages_read(npc_id: str) -> None:
    factory = _session_factory()
    async with factory() as session:
        await session.execute(
            update(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == npc_id,
                ConversationMessage.sender_type == "npc",
                ConversationMessage.status == "unread",
            )
            .values(status="read")
        )
        await session.commit()


async def last_visible_message_preview(npc_id: str) -> str:
    factory = _session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == npc_id,
                ConversationMessage.sender_type.in_(["npc", "user"]),
            )
            .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
        )
        if record is None:
            return ""
        if record.content_type == "image":
            label = str(record.metadata_json.get("asset_label", "") if record.metadata_json else "")
            return f"[图片] {label or '图片消息'}"
        return record.text


async def recent_npc_message_at(npc_id: str) -> Optional[datetime]:
    factory = _session_factory()
    async with factory() as session:
        result = await session.scalar(
            select(ConversationMessage.created_at)
            .where(
                ConversationMessage.conversation_id == npc_id,
                ConversationMessage.sender_type == "npc",
            )
            .order_by(ConversationMessage.created_at.desc())
        )
        return result


async def schedule_proactive_job(npc_id: str, *, text: str, delay_seconds: int, trigger: str) -> dict[str, Any]:
    settings = get_settings()
    job_id = f"proactive:{npc_id}:{datetime.now(timezone.utc).timestamp():.0f}"
    scheduled_for = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
    await enqueue_job(
        "proactive_message_job",
        _job_id=job_id,
        _queue_name=settings.queue_name,
        _defer_by=timedelta(seconds=delay_seconds),
        scheduled_job_id=job_id,
        npc_id=npc_id,
        text=text,
        trigger=trigger,
    )

    factory = _session_factory()
    async with factory() as session:
        await session.execute(
            update(ScheduledJob)
            .where(
                ScheduledJob.npc_id == npc_id,
                ScheduledJob.job_name == "proactive_message_job",
                ScheduledJob.status == "queued",
            )
            .values(status="canceled")
        )
        session.add(
            ScheduledJob(
                id=job_id,
                queue_name=settings.queue_name,
                job_name="proactive_message_job",
                npc_id=npc_id,
                preview_text=text[:255],
                trigger=trigger,
                payload_json={"text": text, "trigger": trigger},
                status="queued",
                scheduled_for=scheduled_for,
            )
        )
        await session.commit()

    return {
        "id": job_id,
        "scheduled_at": datetime.now().strftime("%H:%M"),
        "scheduled_for": scheduled_for,
        "text": text,
    }


async def cancel_pending_proactive_jobs_db(npc_id: str) -> None:
    factory = _session_factory()
    async with factory() as session:
        await session.execute(
            update(ScheduledJob)
            .where(
                ScheduledJob.npc_id == npc_id,
                ScheduledJob.job_name == "proactive_message_job",
                ScheduledJob.status == "queued",
            )
            .values(status="canceled")
        )
        await session.commit()


async def get_pending_proactive_job(npc_id: str) -> Optional[dict[str, Any]]:
    factory = _session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(ScheduledJob)
            .where(
                ScheduledJob.npc_id == npc_id,
                ScheduledJob.job_name == "proactive_message_job",
                ScheduledJob.status == "queued",
            )
            .order_by(ScheduledJob.scheduled_for.asc())
        )
        if record is None:
            return None
        return {
            "id": record.id,
            "preview_text": record.preview_text,
            "scheduled_for": record.scheduled_for,
            "created_at": record.created_at,
        }


async def delivered_proactive_count(npc_id: str) -> int:
    factory = _session_factory()
    async with factory() as session:
        result = await session.scalar(
            select(func.count())
            .select_from(ScheduledJob)
            .where(
                ScheduledJob.npc_id == npc_id,
                ScheduledJob.job_name == "proactive_message_job",
                ScheduledJob.status == "delivered",
            )
        )
        return int(result or 0)


async def deliver_scheduled_proactive_job(job_id: str) -> Optional[dict[str, Any]]:
    factory = _session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(ScheduledJob).where(
                ScheduledJob.id == job_id,
                ScheduledJob.status == "queued",
            )
        )
        if record is None:
            return None

        payload = dict(record.payload_json or {})
        message = ConversationMessage(
            id=f"{job_id}:message",
            conversation_id=record.npc_id,
            sender_type="npc",
            sender_id=record.npc_id,
            content_type="text",
            text=str(payload.get("text", "")),
            asset_id="",
            status="unread",
            metadata_json={},
        )
        session.add(message)
        record.status = "delivered"
        record.delivered_at = datetime.now(timezone.utc)
        await session.commit()
        return _message_to_dict(message)


async def _ensure_npc_seeded_with_session(
    session: AsyncSession,
    *,
    npc_id: str,
    seed_state: dict[str, float],
    relationship_stage: str,
    seed_messages: list[dict[str, Any]],
) -> None:
    state_exists = await session.scalar(
        select(NpcStateRecord).where(
            NpcStateRecord.user_id == DEFAULT_USER_ID,
            NpcStateRecord.npc_id == npc_id,
        )
    )
    if state_exists is None:
        session.add(
            NpcStateRecord(
                id=f"{DEFAULT_USER_ID}:{npc_id}",
                user_id=DEFAULT_USER_ID,
                npc_id=npc_id,
                trust=seed_state["trust"],
                value=seed_state["value"],
                availability=seed_state["availability"],
                dopamine=seed_state["dopamine"],
                cortisol=seed_state["cortisol"],
                oxytocin=seed_state["oxytocin"],
                serotonin=seed_state["serotonin"],
                fear_of_loss=seed_state["fear_of_loss"],
                relationship_stage=relationship_stage,
            )
        )

    existing_messages = await session.scalar(
        select(func.count())
        .select_from(ConversationMessage)
        .where(ConversationMessage.conversation_id == npc_id)
    )
    if int(existing_messages or 0) == 0:
        for seed in seed_messages:
            session.add(
                ConversationMessage(
                    id=str(seed["id"]),
                    conversation_id=npc_id,
                    sender_type=str(seed["sender"]),
                    sender_id=npc_id if seed["sender"] == "npc" else "",
                    content_type=str(seed.get("content_type", "text")),
                    text=str(seed.get("text", "")),
                    asset_id=str(seed.get("asset_id", "")),
                    status="sent",
                    metadata_json={
                        "asset_emoji": seed.get("asset_emoji", ""),
                        "asset_label": seed.get("asset_label", ""),
                        "asset_tone": seed.get("asset_tone", ""),
                        "image_url": seed.get("image_url", ""),
                        "image_prompt": seed.get("image_prompt", ""),
                    },
                )
            )


def _message_to_dict(message: ConversationMessage) -> dict[str, Any]:
    created_at = message.created_at or datetime.now(timezone.utc)
    metadata = message.metadata_json or {}
    return {
        "id": message.id,
        "sender": message.sender_type,
        "text": message.text,
        "time": created_at.astimezone().strftime("%H:%M"),
        "created_at": created_at.isoformat(),
        "content_type": message.content_type,
        "asset_id": message.asset_id,
        "asset_emoji": str(metadata.get("asset_emoji", "")),
        "asset_label": str(metadata.get("asset_label", "")),
        "asset_tone": str(metadata.get("asset_tone", "")),
        "image_url": str(metadata.get("image_url", "")),
        "image_prompt": str(metadata.get("image_prompt", "")),
        "status": message.status,
    }
