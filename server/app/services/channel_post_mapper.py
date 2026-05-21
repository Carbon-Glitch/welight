from __future__ import annotations

from typing import Any

from app.models import NpcDefinitionRecord, NpcFeedPostRecord, UserNpcRelationshipRecord

USER_AUTHOR_NPC_ID = "user"
USER_AVATAR_URL = "/images/avatar-me.jpg"


def is_user_post(record: NpcFeedPostRecord | Any) -> bool:
    author_id = str(getattr(record, "author_npc_id", "") or getattr(record, "npc_id", "")).strip()
    if author_id == USER_AUTHOR_NPC_ID:
        return True
    payload = getattr(record, "payload_json", None) or {}
    if isinstance(payload, dict) and str(payload.get("author_type", "")).strip() == "user":
        return True
    return str(getattr(record, "source", "")).strip() == "user_post"


def greet_allowed(record: NpcFeedPostRecord | Any) -> bool:
    if is_user_post(record):
        return False
    return bool(str(getattr(record, "unlock_npc_id", "") or "").strip())


def resolve_author_display(
    record: NpcFeedPostRecord | Any,
    *,
    author: NpcDefinitionRecord | None,
    user_nickname: str = "",
) -> tuple[str, str]:
    if is_user_post(record):
        nickname = (user_nickname or "").strip()
        return nickname or "我", USER_AVATAR_URL
    author_id = str(getattr(record, "author_npc_id", "") or getattr(record, "npc_id", "")).strip()
    author_name = author.name if author else author_id
    author_avatar_url = ""
    if author:
        author_avatar_url = author.avatar_url
    return author_name, author_avatar_url


def resolve_greet_fields(
    record: NpcFeedPostRecord | Any,
    target_relation: UserNpcRelationshipRecord | None,
) -> tuple[str | None, bool, str]:
    if not greet_allowed(record):
        return None, True, ""
    unlock_npc_id = str(getattr(record, "unlock_npc_id", "") or "").strip() or None
    is_unlocked = (target_relation is None) or (target_relation.relationship_stage_code != "locked")
    if not unlock_npc_id or (target_relation and target_relation.relationship_stage_code != "locked"):
        greet_label = "去私聊"
    else:
        greet_label = "打个招呼，认识一下"
    return unlock_npc_id, is_unlocked, greet_label


def build_visible_signal_summary(record: NpcFeedPostRecord, *, user_nickname: str = "") -> str:
    payload = record.payload_json or {}
    image_urls = list(payload.get("image_urls", [])) if isinstance(payload.get("image_urls"), list) else []
    if not image_urls and record.image_url:
        image_urls = [record.image_url]
    image_count = len(image_urls)
    content = (record.content or "").strip()
    location_hint = str(payload.get("location_hint", "")).strip()

    parts: list[str] = []
    if is_user_post(record):
        parts.append("【用户朋友圈】")
    if content:
        parts.append(content[:120] + ("…" if len(content) > 120 else ""))
    if image_count and not content:
        parts.append(f"[配图x{image_count}]")
    elif image_count:
        parts.append(f"（附图{image_count}张）")
    if location_hint:
        parts.append(f"@{location_hint}")
    if not parts:
        return "发了一条动态"
    return "".join(parts)
