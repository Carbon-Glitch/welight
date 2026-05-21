from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


SenderType = Literal["npc", "user", "system"]
ContentType = Literal["text", "image", "sticker", "red_packet", "contact_card", "shared_post", "system_signal"]
SafetyStatus = Literal["clear", "soft_block", "block"]
SafetyCategory = Literal["none", "self_harm", "financial", "meetup", "off_platform", "explicit", "minor"]

class StateChangeSnapshot(BaseModel):
    summary: str = ""


class ContactSummary(BaseModel):
    id: str
    name: str
    role: str
    mood: str = ""
    avatar_url: str = ""
    unread: int = Field(ge=0)
    relationship_label: str = ""
    relationship_stage_code: str = ""
    relationship_stage: str = ""
    last_message: str = ""
    online_status: str = ""
    response_hint: str = ""
    trust: float = 0.0
    affinity: float = 0.0
    tension: float = 0.0
    mystery: float = 0.0


class ChatMessage(BaseModel):
    id: str
    sender: SenderType
    content_type: ContentType = "text"
    text: str = ""
    time: str
    created_at: str = ""
    visible_to_npc: bool = True
    payload: dict[str, Any] = Field(default_factory=dict)
    asset_id: str = ""
    asset_emoji: str = ""
    asset_label: str = ""
    asset_tone: str = ""
    image_url: str = ""
    image_prompt: str = ""
    delivery_status: str = "sent"
    read_at: str = ""
    state_changes: Optional[StateChangeSnapshot] = None


class RelationshipSnapshot(BaseModel):
    stage_code: str
    stage_label: str
    trust: float = 0.0
    affinity: float = 0.0
    tension: float = 0.0
    mystery: float = 0.0
    summary: str
    last_breakpoint_summary: str = ""
    last_breakpoint_at: str = ""
    last_visible_status: str = ""


class MemorySnapshot(BaseModel):
    summary: str = ""
    ta_perception: str = ""
    memory_entries: list[str] = Field(default_factory=list)
    refresh_source_turn: int = Field(default=0, ge=0)
    updated_at: str = ""


class SecretStateSnapshot(BaseModel):
    active_hints: list[str] = Field(default_factory=list)
    revealed_secrets: list[str] = Field(default_factory=list)


class UserProfileSnapshot(BaseModel):
    nickname: str = ""
    gender: str = ""
    red_packet_balance: float = Field(default=888888.0, ge=0)


class VisibleSignalSnapshot(BaseModel):
    id: str
    source: str
    summary: str
    time_label: str = ""


class MomentActivityHint(BaseModel):
    post_id: str
    preview: str = ""
    published_label: str = ""


class KnownPersonSnapshot(BaseModel):
    npc_id: str
    name: str
    relationship_type: str = ""
    public_summary: str = ""
    private_bias: str = ""


class ToolCapability(BaseModel):
    name: Literal[
        "generate_chat_image",
        "send_sticker",
        "send_red_packet",
        "share_contact_card",
        "share_post",
        "unlock_referral_contact",
        "schedule_moment_task",
        "send_long_essay",
    ]
    enabled: bool = True
    label: str = ""


class SafetyAssessment(BaseModel):
    status: SafetyStatus
    category: SafetyCategory
    reason: str = ""
    user_guidance: str = ""


class ProactiveSnapshot(BaseModel):
    mode: Literal["IDLE", "PROACTIVE"] = "IDLE"
    has_pending: bool = False
    next_message_preview: str = ""
    next_due_in_seconds: Optional[int] = Field(default=None, ge=0)
    scheduled_at: str = ""
    delivered_count: int = Field(default=0, ge=0)


class ChatSessionResponse(BaseModel):
    contact: ContactSummary
    current_time: str = ""
    messages: list[ChatMessage]
    relationship: RelationshipSnapshot
    memory: MemorySnapshot
    secret_state: SecretStateSnapshot
    visible_signals: list[VisibleSignalSnapshot] = Field(default_factory=list)
    social_topic_cards: str = ""
    moment_activity_hint: MomentActivityHint | None = None
    known_people: list[KnownPersonSnapshot] = Field(default_factory=list)
    tool_capabilities: list[ToolCapability] = Field(default_factory=list)
    user_profile: UserProfileSnapshot = Field(default_factory=UserProfileSnapshot)


class SendMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    topic_post_id: str = Field(default="", max_length=64)
    topic_anchor_id: str = Field(default="", max_length=96)


class SendImageMessageRequest(BaseModel):
    image_base64: str = Field(min_length=1)
    image_content_type: str = Field(min_length=1, max_length=64)
    file_name: str = Field(default="", max_length=255)
    caption: str = Field(default="", max_length=2000)


class ChatApiRequest(BaseModel):
    npc_id: str = Field(min_length=1)
    message: str = Field(min_length=1, max_length=2000)
    client_timestamp: int = 0
    topic_post_id: str = Field(default="", max_length=64)
    topic_anchor_id: str = Field(default="", max_length=96)


class SendMessageResponse(BaseModel):
    session: ChatSessionResponse
    source: Literal["doubao", "grok", "minimax", "openrouter", "fallback"]
    model: str
    used_tools: list[str] = Field(default_factory=list)
    safety: SafetyAssessment
    state_changes: Optional[StateChangeSnapshot] = None


class ChatContextPreviewResponse(BaseModel):
    npc_id: str
    npc_name: str
    chat_agent_mode: str = "single"
    system_prompt: str
    user_message: str = ""
    recent_messages: list[dict[str, str]] = Field(default_factory=list)
    tools: list[dict[str, Any]] = Field(default_factory=list)
    provider: str = ""
    model: str = ""


class StrategistContextPreviewResponse(BaseModel):
    npc_id: str
    npc_name: str
    system_prompt: str
    payload: dict[str, Any] = Field(default_factory=dict)
    rendered_context: str = ""
    provider: str = ""
    model: str = ""


class ReferralUnlockResponse(BaseModel):
    session: ChatSessionResponse
    contact: ContactSummary
    unlocked_now: bool
    redirect_to: str
    welcome_message: str
