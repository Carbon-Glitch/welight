from __future__ import annotations

from app.schemas.npc import NpcProfileResponse, NpcRelationshipProfileResponse
from app.services.character_runtime import build_session, get_contact, list_contacts


async def list_unlocked_npcs():
    return await list_contacts()


async def get_npc_detail(npc_id: str) -> NpcProfileResponse:
    contact = await get_contact(npc_id, allow_locked=True)
    return NpcProfileResponse(
        id=contact.id,
        slug=contact.slug,
        name=contact.name,
        age=contact.age,
        gender=getattr(contact, "gender", ""),
        occupation=contact.role,
        role_label=contact.role_label,
        avatar_url=contact.avatar_url,
        city=str((contact.metadata or {}).get("city", "")),
        tagline=str((contact.metadata or {}).get("tagline", "")),
        is_unlocked=bool(getattr(contact, "is_unlocked", True)),
        display_tags=[str(item) for item in contact.core_tag_profile.get("display_tags", []) if str(item).strip()],
        public_identity=contact.public_identity,
        background_story=contact.background_story,
        social_presence=contact.social_presence,
        visual_impression=contact.visual_impression,
        interaction_style=contact.interaction_style,
        caring_style=contact.caring_style,
        topic_profile=contact.topic_profile,
        availability_profile=contact.availability_profile,
        plotline_recommendations=contact.plotline_recommendations,
    )


async def get_npc_relationship_profile(npc_id: str) -> NpcRelationshipProfileResponse:
    session = await build_session(npc_id, mark_read=False, allow_locked=True)
    return NpcRelationshipProfileResponse(
        profile=await get_npc_detail(npc_id),
        contact=session.contact,
        relationship=session.relationship,
        memory=session.memory,
        secret_state=session.secret_state,
        visible_signals=session.visible_signals,
        known_people=session.known_people,
    )


def build_npc_profile(contact, *, is_unlocked: bool = True) -> NpcProfileResponse:
    core_tags = getattr(contact, "core_tag_profile", {}) or {}
    topic_profile = getattr(contact, "topic_profile", {}) or {}
    availability_profile = getattr(contact, "availability_profile", {}) or {}
    plotline_recommendations = getattr(contact, "plotline_recommendations", []) or []
    return NpcProfileResponse(
        id=getattr(contact, "id", ""),
        slug=getattr(contact, "slug", getattr(contact, "id", "")),
        name=getattr(contact, "name", ""),
        age=int(getattr(contact, "age", 0) or 0),
        gender=getattr(contact, "gender", ""),
        occupation=getattr(contact, "role", getattr(contact, "occupation", "")),
        role_label=getattr(contact, "role_label", getattr(contact, "role", "")),
        avatar_url=getattr(contact, "avatar_url", ""),
        city=str((getattr(contact, "metadata", {}) or {}).get("city", "")) if isinstance(getattr(contact, "metadata", {}), dict) else "",
        tagline=str((getattr(contact, "metadata", {}) or {}).get("tagline", "")) if isinstance(getattr(contact, "metadata", {}), dict) else "",
        is_unlocked=is_unlocked,
        display_tags=[str(item) for item in core_tags.get("display_tags", []) if str(item).strip()],
        public_identity=getattr(contact, "public_identity", ""),
        background_story=getattr(contact, "background_story", ""),
        social_presence=getattr(contact, "social_presence", ""),
        visual_impression=getattr(contact, "visual_impression", ""),
        interaction_style=getattr(contact, "interaction_style", getattr(contact, "preferred_style", "")),
        caring_style=getattr(contact, "caring_style", ""),
        topic_profile=dict(topic_profile),
        availability_profile=dict(availability_profile),
        plotline_recommendations=list(plotline_recommendations),
    )
