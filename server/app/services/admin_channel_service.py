from __future__ import annotations

from typing import Any

from sqlalchemy import select
from app.core import db as db_core
from app.models import NpcDefinitionRecord
from app.schemas.channel import ChannelPostResponse
from app.services.asset_service import build_npc_avatar_prompt
from app.services.character_runtime import build_session, get_contact, list_channel_posts as list_runtime_channel_posts, list_contacts
from app.services.errors import NotFoundError
from app.services.image_pipeline_service import generate_and_store_image
from app.services.npc_agent_service import build_generated_npc_payload
from app.services.npc_definition_repository import list_npc_definitions
from app.services.npc_definition_service import create_runtime_npc_from_generated_seed


_FROZEN_CHANNEL_NPC_IDS: set[str] = set()


async def generated_contacts_count() -> int:
    return len([item for item in await list_npc_definitions() if _is_generated_definition(item)])


async def total_contacts_count() -> int:
    return len(await list_npc_definitions())


async def unlocked_contacts_count() -> int:
    return len(await list_contacts())


def frozen_channel_npcs_count() -> int:
    return len(_FROZEN_CHANNEL_NPC_IDS)


async def total_channel_posts_count() -> int:
    return len(await list_channel_posts())


async def current_channel_posts_count() -> int:
    return len(await list_channel_posts())


async def list_channel_posts() -> list[ChannelPostResponse]:
    return await list_runtime_channel_posts()


async def generate_admin_npcs(count: int):
    created = []
    definitions = await list_npc_definitions()
    base_seed = len(definitions) * 17 + await generated_contacts_count() * 29

    for index in range(max(1, count)):
        npc_id = await _next_generated_contact_id()
        payload = build_generated_npc_payload(seed=base_seed + index + 1, npc_id=npc_id)
        created.append(await create_runtime_npc_from_generated_seed(payload))

    return created


async def set_channel_npc_frozen(npc_id: str, frozen: bool):
    try:
        await get_contact(npc_id, allow_locked=True)
    except NotFoundError as exc:
        raise KeyError(npc_id) from exc
    if frozen:
        _FROZEN_CHANNEL_NPC_IDS.add(npc_id)
    else:
        _FROZEN_CHANNEL_NPC_IDS.discard(npc_id)


async def refresh_admin_channel_posts() -> list[ChannelPostResponse]:
    return await list_channel_posts()


async def list_admin_npc_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    unlocked_ids = {contact.id for contact in await list_contacts()}
    generated_ids = {item["id"] for item in await list_npc_definitions() if _is_generated_definition(item)}
    posts = await list_channel_posts()
    definitions = await list_npc_definitions()

    for definition in sorted(definitions, key=lambda item: (item["id"] not in unlocked_ids, item["name"])):
        contact = await get_contact(str(definition["id"]), allow_locked=True)
        session = await build_session(str(definition["id"]), mark_read=False, allow_locked=True)
        asset_profile = dict(definition.get("asset_profile_json") or {})
        rows.append(
            {
                "id": contact.id,
                "name": contact.name,
                "role": contact.role,
                "mood": str(asset_profile.get("mood", "")),
                "avatar_url": contact.avatar_url,
                "online_status": session.relationship.last_visible_status,
                "last_message": session.contact.last_message,
                "response_hint": str(asset_profile.get("response_hint", "")),
                "preferred_style": contact.interaction_style,
                "channel_style": contact.social_presence,
                "active_hours": _format_active_hours(dict(definition.get("availability_profile_json") or {})),
                "is_unlocked": contact.id in unlocked_ids,
                "is_generated": contact.id in generated_ids,
                "is_channel_frozen": contact.id in _FROZEN_CHANNEL_NPC_IDS,
                "channel_post_count": sum(1 for post in posts if post.author_npc_id == contact.id),
            }
        )
    return rows


async def ensure_contact_avatar(npc_id: str, *, force: bool = False):
    contact = await get_contact(npc_id, allow_locked=True)
    if contact.avatar_url and not force:
        return contact

    prompt = build_npc_avatar_prompt(
        npc_name=contact.name,
        role=contact.role,
        vibe=contact.social_presence or contact.interaction_style or contact.public_identity,
        interests=[str(item) for item in (contact.topic_profile.get("likes") or [])[:3]],
        tone=str((contact.asset_profile or {}).get("image_tone", "gentle")),
        appearance_hint=str((contact.asset_profile or {}).get("avatar_style", "")).strip() or contact.visual_impression,
    )
    try:
        result = generate_and_store_image(prompt=prompt, key_prefix=f"npc-avatars/{contact.id}")
    except RuntimeError:
        return contact

    image_url = str(result.get("image_url", "")).strip()
    image_prompt = str(result.get("image_prompt", "")).strip() or prompt
    if image_url:
        await _update_avatar_fields(contact.id, image_url=image_url, image_prompt=image_prompt)
        return await get_contact(contact.id, allow_locked=True)
    return contact


async def backfill_all_npc_avatars(*, only_missing: bool = True):
    updated = []
    for definition in await list_npc_definitions():
        contact = await get_contact(str(definition["id"]), allow_locked=True)
        if only_missing and contact.avatar_url:
            continue
        before = contact.avatar_url
        refreshed = await ensure_contact_avatar(contact.id, force=not only_missing)
        if refreshed.avatar_url and refreshed.avatar_url != before:
            updated.append(refreshed)
    return updated


async def _update_avatar_fields(npc_id: str, *, image_url: str, image_prompt: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        if record is None:
            return
        asset_profile = dict(record.asset_profile_json or {})
        asset_profile["avatar_url"] = image_url
        asset_profile["avatar_prompt"] = image_prompt
        record.asset_profile_json = asset_profile
        record.avatar_url = image_url
        await session.commit()


def _format_active_hours(availability_profile: dict[str, Any]) -> str:
    reply_windows = availability_profile.get("reply_windows", [])
    if isinstance(reply_windows, list) and reply_windows:
        first = reply_windows[0]
        start = str(first.get("start", "")).strip()
        end = str(first.get("end", "")).strip()
        if start and end:
            return f"{start} - {end}"
    proactive_windows = availability_profile.get("proactive_windows", [])
    if isinstance(proactive_windows, list) and proactive_windows:
        return str(proactive_windows[0])
    return ""


def _is_generated_definition(definition: dict[str, Any]) -> bool:
    metadata = dict(definition.get("metadata_json") or {})
    return str(definition.get("id", "")).startswith("npcgen_") or str(metadata.get("generated_by", "")).strip() != ""


async def _next_generated_contact_id() -> str:
    max_suffix = 40
    for definition in await list_npc_definitions():
        npc_id = str(definition.get("id", "")).strip()
        if not npc_id.startswith("npcgen_"):
            continue
        try:
            max_suffix = max(max_suffix, int(npc_id.split("_", 1)[1]))
        except ValueError:
            continue
    return f"npcgen_{max_suffix + 1}"

