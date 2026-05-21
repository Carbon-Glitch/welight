from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select

from app.models import UserNpcMemoryRecord
from app.services.memory_service import MAX_MEMORY_ENTRIES
from app.services.time_context import format_time_context


async def append_moment_post_memory_with_session(
    session,
    *,
    user_id: str,
    npc_id: str,
    moment_id: str,
    published_at: datetime,
    content: str,
    payload: dict[str, Any],
) -> None:
    memory = await session.scalar(
        select(UserNpcMemoryRecord).where(
            UserNpcMemoryRecord.user_id == user_id,
            UserNpcMemoryRecord.npc_id == npc_id,
        )
    )
    if memory is None:
        memory = UserNpcMemoryRecord(
            id=f"{user_id}:{npc_id}",
            user_id=user_id,
            npc_id=npc_id,
            memory_summary="",
            ta_perception="",
            memory_entries_json=[],
            refresh_source_turn=0,
        )
        session.add(memory)

    entry = _build_moment_memory_entry(
        moment_id=moment_id,
        published_at=published_at,
        content=content,
        payload=payload,
    )
    existing_entries = [str(item).strip() for item in list(memory.memory_entries_json or []) if str(item).strip()]
    existing_entries = [item for item in existing_entries if f"moment_id={moment_id}" not in item]
    existing_entries.append(entry)
    memory.memory_entries_json = existing_entries[-MAX_MEMORY_ENTRIES:]
    memory.memory_summary = entry


def _build_moment_memory_entry(
    *,
    moment_id: str,
    published_at: datetime,
    content: str,
    payload: dict[str, Any],
) -> str:
    event_summary = str(payload.get("event_summary", "")).strip()
    hidden_subtext = str(payload.get("hidden_subtext", "")).strip()
    relationship_signal = str(payload.get("relationship_signal", "")).strip()
    chat_hint = str(payload.get("chat_hint", "")).strip()
    visible_copy = _compact(content, limit=80)
    pieces = [
        f"[朋友圈记忆 moment_id={moment_id}]",
        f"发布时间：{format_time_context(published_at)}",
        f"可见文案：{visible_copy}" if visible_copy else "",
        f"事件：{event_summary}" if event_summary else "",
        f"潜台词：{hidden_subtext}" if hidden_subtext else "",
        f"关系信号：{relationship_signal}" if relationship_signal else "",
        f"聊天提示：{chat_hint}" if chat_hint else "",
        "不要复述图片 prompt，不要说这是专门按策略发的。",
    ]
    return "；".join(piece for piece in pieces if piece)


def _compact(value: str, *, limit: int) -> str:
    text = " ".join(value.strip().split())
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}…"
