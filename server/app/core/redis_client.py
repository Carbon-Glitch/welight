from __future__ import annotations

from typing import Optional

from redis.asyncio import Redis

from app.core.config import get_settings


redis_client: Optional[Redis] = None


def init_redis() -> Redis:
    global redis_client

    if redis_client is not None:
        return redis_client

    settings = get_settings()
    redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return redis_client


async def ping_redis() -> bool:
    client = redis_client or init_redis()
    try:
        await client.ping()
        return True
    except Exception:
        return False


async def close_redis() -> None:
    global redis_client

    if redis_client is not None:
        await redis_client.aclose()
    redis_client = None
