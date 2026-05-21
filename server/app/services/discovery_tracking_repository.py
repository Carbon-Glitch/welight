from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import db as db_core
from app.models import RecommendationLogRecord, ShakeLogRecord



async def record_recommendation_log(
    *,
    user_id: str,
    npc_id: str,
    source: str,
    strategy: str,
    user_profile: dict,
    decision: dict,
) -> str:
    factory = db_core.get_session_factory()
    async with factory() as session:
        log_id = uuid4().hex
        session.add(
            RecommendationLogRecord(
                id=log_id,
                user_id=user_id,
                npc_id=npc_id,
                source=source,
                strategy=strategy,
                user_profile_json=dict(user_profile),
                decision_json=dict(decision),
                feedback_status="",
            )
        )
        await session.commit()
        return log_id


async def record_shake_log(
    *,
    user_id: str,
    npc_id: str,
    action: str,
    strategy: str,
    greeted: bool,
    payload: dict,
) -> str:
    factory = db_core.get_session_factory()
    async with factory() as session:
        log_id = uuid4().hex
        session.add(
            ShakeLogRecord(
                id=log_id,
                user_id=user_id,
                npc_id=npc_id,
                action=action,
                strategy=strategy,
                greeted=greeted,
                payload_json=dict(payload),
                greeted_at=datetime.now(timezone.utc) if greeted else None,
            )
        )
        await session.commit()
        return log_id


async def mark_shake_log_greeted(log_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(select(ShakeLogRecord).where(ShakeLogRecord.id == log_id))
        if record is None:
            return
        record.greeted = True
        record.greeted_at = datetime.now(timezone.utc)
        await session.commit()


async def update_recommendation_feedback(
    *,
    log_id: str = "",
    user_id: str,
    npc_id: str = "",
    feedback_status: str,
) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = None
        if log_id:
            record = await session.scalar(select(RecommendationLogRecord).where(RecommendationLogRecord.id == log_id))
        elif npc_id:
            record = await session.scalar(
                select(RecommendationLogRecord)
                .where(
                    RecommendationLogRecord.user_id == user_id,
                    RecommendationLogRecord.npc_id == npc_id,
                )
                .order_by(RecommendationLogRecord.created_at.desc(), RecommendationLogRecord.id.desc())
            )
        if record is None:
            return
        record.feedback_status = feedback_status
        await session.commit()
