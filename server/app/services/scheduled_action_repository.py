from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select, update

from app.core import db as db_core
from app.core.config import get_settings
from app.core.queue import enqueue_job
from app.models import ConversationMessage, ScheduledNpcActionRecord


DEFAULT_USER_ID = "guest-local"
logger = logging.getLogger(__name__)



async def schedule_proactive_action(npc_id: str, *, text: str, delay_seconds: int, trigger: str) -> dict[str, Any]:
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

    factory = db_core.get_session_factory()
    async with factory() as session:
        canceled = await session.execute(
            update(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == DEFAULT_USER_ID,
                ScheduledNpcActionRecord.npc_id == npc_id,
                ScheduledNpcActionRecord.action_type == "proactive_message",
                ScheduledNpcActionRecord.status == "queued",
            )
            .values(status="canceled")
        )
        session.add(
            ScheduledNpcActionRecord(
                id=job_id,
                user_id=DEFAULT_USER_ID,
                npc_id=npc_id,
                action_type="proactive_message",
                payload_json={"text": text, "trigger": trigger},
                status="queued",
                scheduled_for=scheduled_for,
            )
        )
        await session.commit()
    logger.info(
        "proactive_action_scheduled npc_id=%s job_id=%s trigger=%s delay_seconds=%s canceled_previous=%s preview_length=%s queue_name=%s",
        npc_id,
        job_id,
        trigger,
        delay_seconds,
        int(canceled.rowcount or 0),
        len(text[:255]),
        settings.queue_name,
    )

    return {
        "id": job_id,
        "scheduled_at": datetime.now().strftime("%H:%M"),
        "scheduled_for": scheduled_for,
        "text": text,
    }


async def cancel_pending_proactive_actions(npc_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.execute(
            update(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == DEFAULT_USER_ID,
                ScheduledNpcActionRecord.npc_id == npc_id,
                ScheduledNpcActionRecord.action_type == "proactive_message",
                ScheduledNpcActionRecord.status == "queued",
            )
            .values(status="canceled")
        )
        await session.commit()
        logger.info("proactive_actions_canceled npc_id=%s count=%s", npc_id, int(result.rowcount or 0))


async def get_pending_proactive_action(npc_id: str) -> Optional[dict[str, Any]]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == DEFAULT_USER_ID,
                ScheduledNpcActionRecord.npc_id == npc_id,
                ScheduledNpcActionRecord.action_type == "proactive_message",
                ScheduledNpcActionRecord.status == "queued",
            )
            .order_by(ScheduledNpcActionRecord.scheduled_for.asc())
        )
        if record is None:
            return None
        payload = dict(record.payload_json or {})
        return {
            "id": record.id,
            "preview_text": str(payload.get("text", ""))[:255],
            "scheduled_for": record.scheduled_for,
            "created_at": record.created_at,
        }


async def delivered_proactive_action_count(npc_id: str) -> int:
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.scalar(
            select(func.count())
            .select_from(ScheduledNpcActionRecord)
            .where(
                ScheduledNpcActionRecord.user_id == DEFAULT_USER_ID,
                ScheduledNpcActionRecord.npc_id == npc_id,
                ScheduledNpcActionRecord.action_type == "proactive_message",
                ScheduledNpcActionRecord.status == "delivered",
            )
        )
        return int(result or 0)


async def deliver_scheduled_proactive_action(action_id: str) -> Optional[dict[str, Any]]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(ScheduledNpcActionRecord).where(
                ScheduledNpcActionRecord.id == action_id,
                ScheduledNpcActionRecord.action_type == "proactive_message",
                ScheduledNpcActionRecord.status == "queued",
            )
        )
        if record is None:
            logger.info("proactive_action_delivery_skipped action_id=%s reason=%s", action_id, "missing_or_not_queued")
            return None

        payload = dict(record.payload_json or {})
        metadata = {"scheduled_action_id": record.id, "trigger": str(payload.get("trigger", ""))}
        message = ConversationMessage(
            id=f"{action_id}:message",
            user_id=record.user_id,
            npc_id=record.npc_id,
            session_id=record.npc_id,
            sender_type="npc",
            content_type="text",
            text=str(payload.get("text", "")),
            media_payload_json={},
            visible_to_npc=True,
            status="unread",
            metadata_json=metadata,
        )
        session.add(message)
        record.status = "delivered"
        record.delivered_at = datetime.now(timezone.utc)
        await session.commit()
        logger.info(
            "proactive_action_delivered action_id=%s npc_id=%s trigger=%s text_length=%s delivered_at=%s",
            action_id,
            record.npc_id,
            str(payload.get("trigger", "")) or "-",
            len(str(payload.get("text", ""))),
            record.delivered_at.isoformat() if record.delivered_at else "",
        )
        return {
            "id": message.id,
            "sender": message.sender_type,
            "text": message.text,
            "time": (message.created_at or datetime.now(timezone.utc)).astimezone().strftime("%H:%M"),
            "created_at": (message.created_at or datetime.now(timezone.utc)).isoformat(),
            "content_type": message.content_type,
            "asset_id": "",
            "asset_emoji": "",
            "asset_label": "",
            "asset_tone": "",
            "image_url": "",
            "image_prompt": "",
            "delivery_status": message.status,
            "read_at": "",
            "state_changes": None,
        }
