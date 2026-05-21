from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


@dataclass
class _CacheEntry:
    value: str
    expires_at: datetime


class CharacterContextCache:
    def __init__(self, ttl_seconds: int = 3600) -> None:
        self.ttl_seconds = ttl_seconds
        self._entries: dict[str, _CacheEntry] = {}

    def get(self, key: str) -> str | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        if entry.expires_at <= datetime.now(UTC):
            self._entries.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: str) -> str:
        self._entries[key] = _CacheEntry(
            value=value,
            expires_at=datetime.now(UTC) + timedelta(seconds=self.ttl_seconds),
        )
        return value

    def get_or_set(self, key: str, builder) -> str:
        cached = self.get(key)
        if cached is not None:
            return cached
        value = builder()
        return self.set(key, value)


character_context_cache = CharacterContextCache()
