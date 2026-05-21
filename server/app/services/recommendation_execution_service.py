from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.schemas.recommendation import RecommendationResult
from app.services.channel_feed_service import queue_feed_post
from app.services.character_runtime import build_session, get_contact
from app.services.discovery_tracking_repository import record_recommendation_log
from app.services.npc_definition_service import create_runtime_npc_from_recommendation
from app.services.recommendation_service import recommend_npc_candidate


logger = logging.getLogger(__name__)
DEFAULT_USER_ID = "guest-local"


@dataclass(frozen=True)
class RecommendationExecutionResult:
    recommendation: RecommendationResult
    teaser_queue_id: str
    contact_queue_id: str
    teaser_scheduled_for: str
    contact_scheduled_for: str


async def execute_recommendation_flow(*, strategy_override: str | None = None) -> RecommendationExecutionResult:
    recommendation = await recommend_npc_candidate(strategy_override=strategy_override)
    npc_id = recommendation.decision.npc_id
    if recommendation.decision.recommendation_type == "new" and recommendation.decision.new_npc:
        generated_contact = await create_runtime_npc_from_recommendation(recommendation.decision.new_npc)
        npc_id = generated_contact.id
        recommendation.decision.npc_id = npc_id
        recommendation.decision.recommendation_type = "existing"
    if not npc_id:
        raise RuntimeError("Recommendation decision produced no npc_id.")

    contact = await get_contact(npc_id, allow_locked=True)
    session = await build_session(npc_id, mark_read=False, allow_locked=True)
    summary = session.memory.summary
    recent_memories = list(session.memory.memory_entries[:3])
    narrative_state = {
        "relationship_stage": session.relationship.stage_label,
        "recent_memories": recent_memories,
    }

    now = datetime.now(timezone.utc)
    teaser_time = now + timedelta(minutes=30)
    contact_time = now + timedelta(days=random.randint(2, 7))
    suspense_hint = recommendation.decision.surprise_element or recommendation.decision.match_reason

    recommendation_log_id = await record_recommendation_log(
        user_id=DEFAULT_USER_ID,
        npc_id=npc_id,
        source="recommendation_flow",
        strategy=recommendation.strategy,
        user_profile=recommendation.user_profile.model_dump(mode="json"),
        decision=recommendation.decision.model_dump(mode="json"),
    )

    teaser_queue_id = await queue_feed_post(
        npc_id=npc_id,
        source="recommendation_teaser",
        scheduled_for=teaser_time,
        narrative_state=narrative_state,
        summary=summary,
        suspense_hint=suspense_hint,
        unlock_npc_id=npc_id if session.relationship.stage_code == "locked" else "",
    )
    contact_queue_id = await queue_feed_post(
        npc_id=npc_id,
        source="recommendation_contact",
        scheduled_for=contact_time,
        narrative_state=narrative_state,
        summary=summary,
        suspense_hint=f"{contact.name} 可能会在更晚的时候突然来敲你",
        unlock_npc_id=npc_id if session.relationship.stage_code == "locked" else "",
    )
    logger.info(
        "[RECOMMENDATION] [INFO] action=execute_flow | npc_id=%s | strategy=%s | recommendation_log_id=%s | teaser_queue_id=%s | contact_queue_id=%s",
        npc_id,
        recommendation.strategy,
        recommendation_log_id,
        teaser_queue_id,
        contact_queue_id,
    )
    return RecommendationExecutionResult(
        recommendation=recommendation,
        teaser_queue_id=teaser_queue_id,
        contact_queue_id=contact_queue_id,
        teaser_scheduled_for=teaser_time.isoformat(),
        contact_scheduled_for=contact_time.isoformat(),
    )
