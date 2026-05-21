from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from app.core import db as db_core
from app.models import UserNpcRelationshipRecord
from app.services.character_runtime import DEFAULT_USER_ID, RuntimeContact, ensure_runtime_state_for_npc, get_contact
from app.services import npc_definition_repository
from app.services.npc_agent_service import build_generated_npc_payload


@dataclass(frozen=True)
class SecretProgressionDecision:
    relevant_unlocked_secret_ids: list[str]
    suggest_unlock_secret_ids: list[str]
    reason: str = ""


async def get_npc_definition(npc_id: str) -> dict | None:
    return await npc_definition_repository.fetch_npc_definition(npc_id)


async def get_npc_secret_layers(npc_id: str) -> list[dict]:
    return await npc_definition_repository.list_npc_secret_layers(npc_id)


async def create_runtime_npc_from_recommendation(new_npc: dict) -> RuntimeContact:
    npc_id = await _next_generated_contact_id()
    base_payload = build_generated_npc_payload(seed=(await _generated_seed()) * 31 + 101, npc_id=npc_id)
    definition = _definition_payload_from_generated_base(
        npc_id=npc_id,
        base_payload=base_payload,
        payload=new_npc,
        generated_by="recommendation",
    )
    return await _create_generated_npc(
        npc_id=npc_id,
        definition=definition,
        secret_levels=list(new_npc.get("secret_levels", [])),
        lock_initially=True,
    )


async def create_runtime_npc_from_generated_seed(payload: dict) -> RuntimeContact:
    npc_id = str(payload.get("id", "")).strip() or await _next_generated_contact_id()
    definition = _definition_payload_from_generated_base(
        npc_id=npc_id,
        base_payload=payload,
        payload={},
        generated_by="admin",
    )
    return await _create_generated_npc(
        npc_id=npc_id,
        definition=definition,
        secret_levels=[],
        lock_initially=False,
    )


async def _create_generated_npc(
    *,
    npc_id: str,
    definition: dict,
    secret_levels: list[dict],
    lock_initially: bool,
) -> RuntimeContact:
    await npc_definition_repository.create_npc_definition(
        npc_id=npc_id,
        definition=definition,
        secret_levels=secret_levels,
    )
    await ensure_runtime_state_for_npc(npc_id)
    if lock_initially:
        await _mark_relationship_locked(npc_id)
    return await get_contact(npc_id, allow_locked=True)


def _definition_payload_from_generated_base(
    *,
    npc_id: str,
    base_payload: dict,
    payload: dict,
    generated_by: str,
) -> dict:
    role = str(payload.get("occupation", payload.get("role", base_payload.get("role", ""))))
    public_identity = str(payload.get("public_identity", "")).strip() or str(base_payload.get("channel_style", "")).strip() or role
    interaction_style = str(payload.get("interaction_style", "")).strip() or str(base_payload.get("preferred_style", "")).strip()
    likes = list(payload.get("likes", []) or base_payload.get("likes", []))
    dislikes = list(payload.get("dislikes", []) or base_payload.get("dislikes", []))
    hard_boundaries = list(payload.get("hard_boundaries", []) or base_payload.get("allergies", []))
    expertise = list(payload.get("expertise", []) or base_payload.get("expertise_domains", []))
    blind_spots = list(payload.get("blind_spots", []) or base_payload.get("unfamiliar_domains", []))
    soft_boundaries = list(payload.get("soft_boundaries", []))
    hobbies = list(payload.get("hobbies", []) or base_payload.get("hobbies", []))
    city = str(payload.get("city", "")).strip()
    tagline = str(payload.get("tagline", "")).strip() or public_identity
    asset_profile = {
        "starter_message": str(
            payload.get(
                "starter_message",
                base_payload.get("starter_message", f"{payload.get('name', base_payload.get('name', '这个人'))} 像是一直在等一个更自然的开场。"),
            )
        ).strip(),
        "life_scene_tags": list(payload.get("life_scene_tags", []) or base_payload.get("life_scene_tags", [])),
        "photo_motifs": list(payload.get("photo_motifs", []) or base_payload.get("photo_motifs", [])),
        "image_tone": str(payload.get("image_tone", "")).strip() or str(base_payload.get("image_tone", "gentle")),
        "avatar_style": str(payload.get("avatar_style", "")).strip() or str(base_payload.get("avatar_style", "")),
        "avatar_prompt": str(payload.get("avatar_prompt", "")).strip() or str(base_payload.get("avatar_prompt", "")),
        "avatar_url": str(payload.get("avatar_url", "")).strip() or str(base_payload.get("avatar_url", "")),
        "mood": str(payload.get("mood", "")).strip() or str(base_payload.get("mood", "")),
        "response_hint": str(payload.get("response_hint", "")).strip() or str(base_payload.get("response_hint", "")),
        "generative_display_core": dict(payload.get("generative_display_core") or base_payload.get("generative_display_core") or {}),
    }
    topic_profile = {
        "likes": likes[:6],
        "dislikes": dislikes[:6],
        "soft_boundaries": soft_boundaries[:4],
        "hard_boundaries": hard_boundaries[:4],
        "expertise": (list(payload.get("expertise", [])) or expertise or hobbies)[:6],
        "blind_spots": blind_spots[:6],
    }
    active_hours = tuple(base_payload.get("channel_active_hours") or (20, 24))
    availability_profile = dict(payload.get("availability_profile_json") or {})
    if not availability_profile:
        availability_profile = {
            "timezone": "Asia/Shanghai",
            "reply_windows": [
                {
                    "label": "night",
                    "start": f"{int(active_hours[0]):02d}:00",
                    "end": f"{int(active_hours[1] % 24):02d}:00",
                }
            ],
            "low_response_windows": [],
            "proactive_windows": [f"{int(active_hours[0]):02d}:00-{int(active_hours[1] % 24):02d}:00"],
            "delay_style": "白天更克制，夜里更容易把没说完的话讲完整。",
        }
    return {
        "slug": str(payload.get("slug", "")).strip() or npc_id,
        "name": str(payload.get("name", base_payload.get("name", ""))).strip(),
        "age": int(payload.get("age", 24) or 24),
        "gender": _normalize_gender_value(payload.get("gender") or base_payload.get("gender") or base_payload.get("npc_gender")),
        "occupation": role,
        "role_label": str(payload.get("role_label", "")).strip() or role,
        "core_tag_profile_json": dict(payload.get("core_tag_profile_json") or _fallback_core_tag_profile(role, public_identity)),
        "public_identity": public_identity,
        "background_story": str(payload.get("background_story", "")).strip() or public_identity,
        "past_key_events_json": list(payload.get("past_key_events_json", [])),
        "secret_profile_json": dict(payload.get("secret_profile_json") or {}),
        "true_motivation": str(payload.get("true_motivation", "")).strip(),
        "inner_conflict": str(payload.get("inner_conflict", "")).strip(),

        "plotline_recommendations_json": list(payload.get("plotline_recommendations_json", payload.get("plotline_recommendations", []))),
        "interaction_style": interaction_style,
        "caring_style": str(payload.get("caring_style", "")).strip() or interaction_style,
        "social_presence": str(payload.get("social_presence", "")).strip() or public_identity,
        "visual_impression": str(payload.get("visual_impression", "")).strip() or str(base_payload.get("avatar_style", "")),
        "topic_profile_json": topic_profile,
        "availability_profile_json": availability_profile,
        "avatar_url": asset_profile.get("avatar_url") or "",
        "starter_message": asset_profile.get("starter_message") or "",
        "image_tone": asset_profile.get("image_tone") or "gentle",
        "life_scene_tags": list(asset_profile.get("life_scene_tags") or []),
        "photo_motifs": list(asset_profile.get("photo_motifs") or []),
        "asset_profile_json": asset_profile,
        "metadata_json": {
            "city": city,
            "tagline": tagline,
            "definition_source": "generated",
            "generated_by": generated_by,
        },
        "version": int(payload.get("version", 1) or 1),
        "is_active": True,
    }


def _normalize_gender_value(value: object) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    if any(token in text for token in ("女性", "女生", "女孩", "女人", "女", "female", "woman", "girl", "f")):
        return "女"
    if any(token in text for token in ("男性", "男生", "男人", "男", "male", "man", "boy", "m")):
        return "男"
    return str(value).strip()


async def _next_generated_contact_id() -> str:
    definitions = await npc_definition_repository.list_npc_definitions()
    max_suffix = 40
    for definition in definitions:
        npc_id = str(definition.get("id", "")).strip()
        if not npc_id.startswith("npcgen_"):
            continue
        try:
            max_suffix = max(max_suffix, int(npc_id.split("_", 1)[1]))
        except ValueError:
            continue
    return f"npcgen_{max_suffix + 1}"


async def _generated_seed() -> int:
    definitions = await npc_definition_repository.list_npc_definitions()
    return len(definitions)


def _fallback_core_tag_profile(role: str, public_identity: str) -> dict[str, list[str]]:
    display_tags = [tag for tag in [role, public_identity[:12].strip()] if tag]
    return {
        "display_tags": display_tags[:4],
        "identity_tags": [role] if role else [],
        "relationship_tags": ["新联系人"],
        "desire_tags": [],
        "personality_tags": [public_identity[:24].strip()] if public_identity else [],
        "voice_tags": [],
    }


async def _mark_relationship_locked(npc_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == npc_id,
            )
        )
        if relation is None:
            return
        relation.relationship_stage_code = "locked"
        relation.relationship_stage_label = "未解锁联系人"
        relation.trust = 0.0
        relation.affinity = 0.0
        relation.tension = 0.0
        relation.mystery = 0.0
        relation.relationship_summary = "还没进入私聊。"
        relation.last_breakpoint_summary = ""
        relation.last_visible_status = "还没加上你"
        relation.unlocked_secret_ids_json = []
        await session.commit()
