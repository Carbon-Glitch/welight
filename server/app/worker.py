from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.services.persistence_service import deliver_scheduled_proactive_job

logger = logging.getLogger(__name__)


async def proactive_message_job(
    ctx: dict[str, Any], *, scheduled_job_id: str, npc_id: str, text: str, trigger: str
) -> None:
    delivered = await deliver_scheduled_proactive_job(scheduled_job_id)
    logger.info(
        "processing proactive_message_job",
        extra={
            "scheduled_job_id": scheduled_job_id,
            "npc_id": npc_id,
            "text": text,
            "trigger": trigger,
            "delivered": bool(delivered),
        },
    )


async def memory_refresh_job(ctx: dict[str, Any], *, npc_id: str, triggered_at: str) -> None:
    logger.info("processing memory_refresh_job", extra={"npc_id": npc_id, "triggered_at": triggered_at})


async def startup(ctx: dict[str, Any]) -> None:
    ctx["started_at"] = datetime.utcnow().isoformat()


class WorkerSettings:
    functions = [proactive_message_job, memory_refresh_job]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    queue_name = get_settings().queue_name
