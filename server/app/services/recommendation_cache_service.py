from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Optional

from app.core.config import get_settings
from app.core.redis_client import redis_client


_LOCAL_CACHE: dict[str, tuple[datetime, str]] = {}


async def get_cached_json(key: str) -> Optional[dict]:
    if redis_client is not None:
        try:
            raw = await redis_client.get(key)
            if raw:
                return json.loads(raw)
        except Exception:
            pass

    record = _LOCAL_CACHE.get(key)
    if not record:
        return None
    expires_at, payload = record
    if expires_at <= datetime.utcnow():
        _LOCAL_CACHE.pop(key, None)
        return None
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return None


async def set_cached_json(key: str, payload: dict, ttl_seconds: Optional[int] = None) -> None:
    encoded = json.dumps(payload, ensure_ascii=False)
    ttl = ttl_seconds or get_settings().recommendation_cache_ttl_seconds

    if redis_client is not None:
        try:
            await redis_client.set(key, encoded, ex=ttl)
            return
        except Exception:
            pass

    _LOCAL_CACHE[key] = (datetime.utcnow() + timedelta(seconds=ttl), encoded)
