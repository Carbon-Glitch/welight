from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.services.channel_feed_repository import publish_due_feed_items
from app.services.channel_feed_service import publish_due_moment_tasks, queue_daily_feed_batch
from app.services.character_runtime import refresh_memory
from app.services.scheduled_action_repository import deliver_scheduled_proactive_action
from app.services.recommendation_execution_service import execute_recommendation_flow

logger = logging.getLogger(__name__)


async def proactive_message_job(
    ctx: dict[str, Any], *, scheduled_job_id: str, npc_id: str, text: str, trigger: str
) -> None:
    delivered = await deliver_scheduled_proactive_action(scheduled_job_id)
    logger.info(
        "processing proactive_message_job",
        extra={
            "scheduled_job_id": scheduled_job_id,
            "npc_id": npc_id,
            "trigger": trigger,
            "text_length": len(text),
            "delivered": bool(delivered),
        },
    )


async def memory_refresh_job(ctx: dict[str, Any], *, npc_id: str, triggered_at: str) -> None:
    await refresh_memory(npc_id)
    logger.info("processing memory_refresh_job", extra={"npc_id": npc_id, "triggered_at": triggered_at})


async def queue_daily_feed_batch_job(ctx: dict[str, Any], *, user_id: str = "guest-local") -> None:
    queue_ids = await queue_daily_feed_batch(user_id=user_id)
    logger.info("processing queue_daily_feed_batch_job", extra={"user_id": user_id, "queued_count": len(queue_ids)})


async def publish_scheduled_feed_actions_job(ctx: dict[str, Any], *, user_id: str = "guest-local") -> None:
    moment_ids = await publish_due_moment_tasks(user_id=user_id)
    published_ids = await publish_due_feed_items(user_id=user_id)
    logger.info(
        "processing publish_scheduled_feed_actions_job",
        extra={"user_id": user_id, "published_count": len(published_ids), "moment_count": len(moment_ids)},
    )


async def execute_recommendation_flow_job(ctx: dict[str, Any], *, strategy_override: str = "") -> None:
    result = await execute_recommendation_flow(strategy_override=strategy_override or None)
    logger.info(
        "processing execute_recommendation_flow_job",
        extra={
            "strategy": result.recommendation.strategy,
            "npc_id": result.recommendation.decision.npc_id,
            "teaser_queue_id": result.teaser_queue_id,
            "contact_queue_id": result.contact_queue_id,
        },
    )


async def startup(ctx: dict[str, Any]) -> None:
    ctx["started_at"] = datetime.utcnow().isoformat()


class WorkerSettings:
    functions = [
        proactive_message_job,
        memory_refresh_job,
        queue_daily_feed_batch_job,
        publish_scheduled_feed_actions_job,
        execute_recommendation_flow_job,
    ]
    cron_jobs = [
        cron(queue_daily_feed_batch_job, hour=7, minute=15, second=0, name="queue_daily_feed_batch"),
        cron(publish_scheduled_feed_actions_job, minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}, second=0, name="publish_scheduled_feed_actions"),
    ]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    queue_name = get_settings().queue_name
