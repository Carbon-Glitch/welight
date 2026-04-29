from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


SenderType = Literal["npc", "user", "system"]
ContentType = Literal["text", "image"]
InteractionFit = Literal["GOOD", "NEUTRAL", "OFF", "TRIGGER"]
SafetyStatus = Literal["clear", "soft_block", "block"]
SafetyCategory = Literal["none", "self_harm", "financial", "meetup", "off_platform", "explicit", "minor"]
ResponseMode = Literal["NORMAL", "COLD", "BURST", "IGNORE"]
AgentState = Literal["ENGAGED", "OPEN", "GUARDED", "WITHDRAWN"]
DeliveryMode = Literal["immediate", "delayed", "silent"]


class ContactSummary(BaseModel):
    id: str
    name: str
    role: str
    mood: str
    avatar_url: str = ""
    unread: int
    relationship_stage: str
    last_message: str
    online_status: str
    response_hint: str
    trust: float


class ChatMessage(BaseModel):
    id: str
    sender: SenderType
    text: str = ""
    time: str
    created_at: str = ""
    content_type: ContentType = "text"
    asset_id: str = ""
    asset_emoji: str = ""
    asset_label: str = ""
    asset_tone: str = ""
    image_url: str = ""
    image_prompt: str = ""


class StateSnapshot(BaseModel):
    trust: float = Field(ge=0.0, le=1.0)
    value: float = Field(ge=0.0, le=1.0)
    availability: float = Field(ge=0.0, le=1.0)
    dopamine: float = Field(ge=0.0, le=1.0)
    cortisol: float = Field(ge=0.0, le=1.0)
    oxytocin: float = Field(ge=0.0, le=1.0)
    serotonin: float = Field(ge=0.0, le=1.0)
    fear_of_loss: float = Field(ge=0.0, le=1.0)


class MemorySnapshot(BaseModel):
    summary: str
    user_facts: list[str]
    relationship_note: str
    impression_tags: list[str]
    updated_at: str
    turns_since_refresh: int = Field(ge=0)
    rounds_until_refresh: int = Field(ge=0, le=10)


class ProactiveSnapshot(BaseModel):
    mode: Literal["IDLE", "PROACTIVE"]
    has_pending: bool
    next_message_preview: str = ""
    next_due_in_seconds: Optional[int] = Field(default=None, ge=0)
    scheduled_at: str = ""
    delivered_count: int = Field(ge=0)


class ResponseProfileSnapshot(BaseModel):
    agent_state: AgentState
    mode: ResponseMode
    delivery_mode: DeliveryMode
    reply_delay_ms: int = Field(ge=0)
    reply_style: str
    length_hint: Literal["short", "medium", "long"]
    follow_up_probability: float = Field(ge=0.0, le=1.0)
    rationale: str


class ReferralSnapshot(BaseModel):
    mode: Literal["IDLE", "AVAILABLE", "CLAIMED"]
    source_npc_id: str
    source_npc_name: str
    target_npc_id: str = ""
    target_npc_name: str = ""
    target_role: str = ""
    teaser: str = ""
    unlock_reason: str = ""
    claim_label: str = ""


class SafetyAssessment(BaseModel):
    status: SafetyStatus
    category: SafetyCategory
    reason: str = ""
    user_guidance: str = ""


class ChatSessionResponse(BaseModel):
    contact: ContactSummary
    messages: list[ChatMessage]
    state: StateSnapshot
    memory: MemorySnapshot
    proactive: ProactiveSnapshot
    response_profile: ResponseProfileSnapshot
    referral: ReferralSnapshot


class SendMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class SendMessageResponse(BaseModel):
    session: ChatSessionResponse
    interaction_fit: InteractionFit
    response_mode: ResponseMode
    source: Literal["grok", "fallback"]
    reply_delay_ms: int
    feedback_text: str
    safety: SafetyAssessment


class ReferralUnlockResponse(BaseModel):
    session: ChatSessionResponse
    contact: ContactSummary
    unlocked_now: bool
    redirect_to: str
    welcome_message: str
