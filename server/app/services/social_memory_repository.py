from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select

from app.models import SocialEventRecord, TopicAnchorRecord
from app.schemas.social_memory import SocialEvent, SocialEventKind, TopicAnchor


def _anchor_from_record(record: TopicAnchorRecord) -> TopicAnchor:
    payload = dict(record.payload_json or {})
    return TopicAnchor(
        anchor_id=record.id,
        source_post_id=record.source_post_id or None,
        owner_id=record.owner_id,
        visible_to_npc_id=record.npc_id,
        title=record.title,
        hook_lines=list(payload.get("hook_lines", [])),
        safe_openers=list(payload.get("safe_openers", [])),
        unresolved_questions=list(payload.get("unresolved_questions", [])),
        freshness_score=float(record.freshness_score or 0),
        intimacy_weight=float(record.intimacy_weight or 0),
        topics=list(payload.get("topics", [])),
        emotions=list(payload.get("emotions", [])),
    )


async def insert_social_event(
    session,
    *,
    user_id: str,
    event: SocialEvent,
) -> SocialEventRecord:
    record = SocialEventRecord(
        id=event.id,
        user_id=user_id,
        kind=event.kind.value,
        actor_id=event.actor_id,
        target_npc_id=event.target_npc_id or "",
        source_id=event.source_id,
        payload_json=event.model_dump(mode="json", exclude={"id", "created_at"}),
        created_at=event.created_at or datetime.now(timezone.utc),
    )
    session.add(record)
    return record


async def upsert_topic_anchor(
    session,
    *,
    user_id: str,
    anchor: TopicAnchor,
) -> TopicAnchorRecord:
    existing = await session.scalar(
        select(TopicAnchorRecord).where(
            TopicAnchorRecord.user_id == user_id,
            TopicAnchorRecord.npc_id == anchor.visible_to_npc_id,
            TopicAnchorRecord.source_post_id == (anchor.source_post_id or ""),
        )
    )
    payload = {
        "hook_lines": anchor.hook_lines,
        "safe_openers": anchor.safe_openers,
        "unresolved_questions": anchor.unresolved_questions,
        "topics": anchor.topics,
        "emotions": anchor.emotions,
    }
    now = datetime.now(timezone.utc)
    if existing is None:
        record = TopicAnchorRecord(
            id=anchor.anchor_id or uuid4().hex,
            user_id=user_id,
            npc_id=anchor.visible_to_npc_id,
            source_post_id=anchor.source_post_id or "",
            owner_id=anchor.owner_id,
            title=anchor.title,
            payload_json=payload,
            freshness_score=anchor.freshness_score,
            intimacy_weight=anchor.intimacy_weight,
            created_at=now,
            updated_at=now,
        )
        session.add(record)
        return record

    existing.title = anchor.title or existing.title
    existing.owner_id = anchor.owner_id or existing.owner_id
    existing.payload_json = payload
    existing.freshness_score = anchor.freshness_score
    existing.intimacy_weight = anchor.intimacy_weight
    existing.updated_at = now
    return existing


async def list_topic_anchors_for_npc(
    session,
    *,
    user_id: str,
    npc_id: str,
    limit: int = 20,
) -> list[TopicAnchor]:
    records = (
        await session.scalars(
            select(TopicAnchorRecord)
            .where(
                TopicAnchorRecord.user_id == user_id,
                TopicAnchorRecord.npc_id == npc_id,
            )
            .order_by(TopicAnchorRecord.updated_at.desc(), TopicAnchorRecord.id.desc())
            .limit(limit)
        )
    ).all()
    return [_anchor_from_record(record) for record in records]


async def get_topic_anchor_by_post(
    session,
    *,
    user_id: str,
    npc_id: str,
    source_post_id: str,
) -> TopicAnchor | None:
    record = await session.scalar(
        select(TopicAnchorRecord).where(
            TopicAnchorRecord.user_id == user_id,
            TopicAnchorRecord.npc_id == npc_id,
            TopicAnchorRecord.source_post_id == source_post_id,
        )
    )
    if record is None:
        return None
    return _anchor_from_record(record)
