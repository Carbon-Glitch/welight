from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SocialEventKind(str, Enum):
    user_moment = "user_moment"
    npc_moment = "npc_moment"
    chat_milestone = "chat_milestone"
    comment = "comment"
    reaction = "reaction"


class PostOpportunity(BaseModel):
    should_post: bool = False
    reason: str = ""
    suggested_angle: str = ""


class SocialEvent(BaseModel):
    id: str
    kind: SocialEventKind
    actor_id: str
    target_npc_id: str | None = None
    source_id: str
    summary: str = ""
    topics: list[str] = Field(default_factory=list)
    emotions: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    relationship_signal: str = ""
    conversation_hooks: list[str] = Field(default_factory=list)
    post_opportunity: PostOpportunity | None = None
    created_at: datetime | None = None


class TopicAnchor(BaseModel):
    anchor_id: str
    source_post_id: str | None = None
    owner_id: str
    visible_to_npc_id: str
    title: str = ""
    hook_lines: list[str] = Field(default_factory=list)
    safe_openers: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    freshness_score: float = 0.0
    intimacy_weight: float = 0.0
    topics: list[str] = Field(default_factory=list)
    emotions: list[str] = Field(default_factory=list)


class SocialEventExtractResult(BaseModel):
    summary: str = ""
    topics: list[str] = Field(default_factory=list)
    emotions: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    relationship_signal: str = ""
    conversation_hooks: list[str] = Field(default_factory=list)
    hook_lines: list[str] = Field(default_factory=list)
    safe_openers: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    title: str = ""


class ContextCuratorResult(BaseModel):
    focus_anchor_id: str = ""
    selected_anchor_ids: list[str] = Field(default_factory=list)


class MomentOpportunityResult(BaseModel):
    should_schedule_moment: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    moment_type: str = ""
    reason: str = ""
    content_background: dict[str, Any] = Field(default_factory=dict)
    cooldown_key: str = ""
    reply_to_post_id: str = ""


class ChatInitiativeResult(BaseModel):
    should_open_chat: bool = False
    opener_hint: str = ""
    delay_minutes: int = Field(default=5, ge=0, le=120)
    reason: str = ""
