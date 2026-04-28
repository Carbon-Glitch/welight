from __future__ import annotations

from typing import Any, Optional

from arq.connections import ArqRedis, RedisSettings, create_pool

from app.core.config import get_settings


queue_pool: Optional[ArqRedis] = None


def _redis_settings() -> RedisSettings:
    settings = get_settings()
    return RedisSettings.from_dsn(settings.redis_url)


async def init_queue() -> ArqRedis:
    global queue_pool

    if queue_pool is not None:
        return queue_pool

    queue_pool = await create_pool(_redis_settings())
    return queue_pool


async def enqueue_job(job_name: str, **payload: Any) -> str:
    pool = queue_pool or await init_queue()
    job = await pool.enqueue_job(job_name, **payload)
    if job is None:
        raise RuntimeError(f"Failed to enqueue job {job_name}.")
    return job.job_id


async def ping_queue() -> bool:
    try:
        pool = queue_pool or await init_queue()
        await pool.ping()
        return True
    except Exception:
        return False


async def close_queue() -> None:
    global queue_pool

    if queue_pool is not None:
        await queue_pool.aclose()
    queue_pool = None
