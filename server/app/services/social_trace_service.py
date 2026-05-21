from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core import db as db_core
from app.models import NpcFeedPostRecord
from app.schemas.chat import MomentActivityHint
from app.services.analytics_service import track_event
DEFAULT_USER_ID = "guest-local"

logger = logging.getLogger(__name__)

CHAT_MILESTONE_HINT_HOURS = 8


async def record_chat_to_moment_trace(
    *,
    npc_id: str,
    moment_task_id: str,
    post_id: str,
    content_background: dict,
) -> None:
    await track_event(
        event_type="social_trace_chat_to_moment",
        npc_id=npc_id,
        session_id=npc_id,
        payload={
            "moment_task_id": moment_task_id,
            "post_id": post_id,
            "content_background": content_background,
        },
    )
    logger.info(
        "[SOCIAL] [INFO] action=trace_chat_to_moment | npc_id=%s | task_id=%s | post_id=%s",
        npc_id,
        moment_task_id,
        post_id,
    )


async def record_moment_to_chat_trace(
    *,
    npc_id: str,
    post_id: str,
    proactive_job_id: str = "",
) -> None:
    await track_event(
        event_type="social_trace_moment_to_chat",
        npc_id=npc_id,
        session_id=npc_id,
        payload={"post_id": post_id, "proactive_job_id": proactive_job_id},
    )


async def get_moment_activity_hint(npc_id: str) -> MomentActivityHint | None:
    """最近由聊天触发的 NPC 朋友圈，供聊天页弱提示。"""
    factory = db_core.get_session_factory()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=CHAT_MILESTONE_HINT_HOURS)
    async with factory() as session:
        records = (
            await session.scalars(
                select(NpcFeedPostRecord)
                .where(
                    NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                    NpcFeedPostRecord.author_npc_id == npc_id,
                    NpcFeedPostRecord.published_at >= cutoff,
                )
                .order_by(NpcFeedPostRecord.published_at.desc(), NpcFeedPostRecord.id.desc())
                .limit(6)
            )
        ).all()
    from app.services.character_runtime import _relative_time_label  # noqa: PLC0415

    now = datetime.now(timezone.utc)
    for record in records:
        payload = dict(record.payload_json or {})
        moment_task = payload.get("moment_task") if isinstance(payload.get("moment_task"), dict) else {}
        content_bg = moment_task.get("content_background") if isinstance(moment_task.get("content_background"), dict) else {}
        if content_bg.get("source") != "chat_milestone" and not payload.get("notify_chat_hint"):
            continue
        preview = (record.content or record.teaser or "").strip()
        if not preview:
            preview = "发了一条新动态"
        return MomentActivityHint(
            post_id=record.id,
            preview=preview[:80],
            published_label=_relative_time_label(record.published_at, now),
        )
    return None
