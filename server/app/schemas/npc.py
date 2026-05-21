from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.chat import (
    ContactSummary,
    KnownPersonSnapshot,
    MemorySnapshot,
    RelationshipSnapshot,
    SecretStateSnapshot,
    VisibleSignalSnapshot,
)


class NpcProfileResponse(BaseModel):
    id: str
    slug: str = ""
    name: str
    age: int = Field(ge=0)
    gender: str = ""
    occupation: str = ""
    role_label: str = ""
    avatar_url: str = ""
    city: str = ""
    tagline: str = ""
    is_unlocked: bool = True
    display_tags: list[str] = Field(default_factory=list)
    public_identity: str = ""
    background_story: str = ""
    social_presence: str = ""
    visual_impression: str = ""
    interaction_style: str = ""
    caring_style: str = ""
    topic_profile: dict = Field(default_factory=dict)
    availability_profile: dict = Field(default_factory=dict)
    plotline_recommendations: list[str] = Field(default_factory=list)


class NpcRelationshipProfileResponse(BaseModel):
    profile: NpcProfileResponse
    contact: ContactSummary
    relationship: RelationshipSnapshot
    memory: MemorySnapshot
    secret_state: SecretStateSnapshot
    visible_signals: list[VisibleSignalSnapshot] = Field(default_factory=list)
    known_people: list[KnownPersonSnapshot] = Field(default_factory=list)
