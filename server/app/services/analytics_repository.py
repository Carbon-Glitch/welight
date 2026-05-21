from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import db as db_core
from app.models import AnalyticsEventRecord



async def record_analytics_event(
    *,
    user_id: str,
    event_type: str,
    npc_id: str,
    session_id: str,
    payload: dict,
) -> str:
    factory = db_core.get_session_factory()
    async with factory() as session:
        return await _record_analytics_event_with_session(
            session,
            user_id=user_id,
            event_type=event_type,
            npc_id=npc_id,
            session_id=session_id,
            payload=payload,
        )


async def _record_analytics_event_with_session(
    session: AsyncSession,
    *,
    user_id: str,
    event_type: str,
    npc_id: str,
    session_id: str,
    payload: dict,
) -> str:
    event_id = uuid4().hex
    session.add(
        AnalyticsEventRecord(
            id=event_id,
            user_id=user_id,
            event_type=event_type,
            npc_id=npc_id,
            session_id=session_id,
            payload_json=dict(payload),
        )
    )
    await session.commit()
    return event_id


async def list_recent_analytics_events(*, user_id: str, limit: int = 20) -> list[dict]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.scalars(
            select(AnalyticsEventRecord)
            .where(AnalyticsEventRecord.user_id == user_id)
            .order_by(AnalyticsEventRecord.created_at.desc(), AnalyticsEventRecord.id.desc())
            .limit(limit)
        )
        return [
            {
                "event_type": record.event_type,
                "npc_id": record.npc_id,
                "session_id": record.session_id,
                "payload": dict(record.payload_json or {}),
                "created_at": record.created_at.isoformat() if record.created_at else "",
            }
            for record in result.all()
        ]
