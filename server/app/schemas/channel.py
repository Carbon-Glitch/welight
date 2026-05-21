from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.chat import ContactSummary


class ChannelReaction(BaseModel):
    emoji: str
    count: int = Field(ge=0)


class ChannelComment(BaseModel):
    id: str = ""
    author: str = ""
    author_npc_id: str = ""
    avatar_url: str = ""
    content: str = ""
    created_at: str = ""
    is_reply: bool = False
    reply_to_author: str = ""


class ChannelPostResponse(BaseModel):
    id: str
    author: str
    author_npc_id: str
    author_avatar_url: str = ""
    emotion: str
    time: str
    created_at: str = ""
    time_context: str = ""
    content: str
    content_type: str = "text"
    asset_emoji: str = ""
    asset_label: str = ""
    asset_tone: str = ""
    image_url: str = ""
    image_urls: list[str] = []
    image_prompt: str = ""
    location_hint: str = ""
    event_summary: str = ""
    teaser: str
    reactions: list[ChannelReaction]
    comments: list[ChannelComment] = []
    unlock_npc_id: Optional[str] = None
    is_contact_unlocked: bool
    greet_label: str


class ChannelReactionRequest(BaseModel):
    emoji: str = Field(min_length=1, max_length=8)


class ChannelCommentRequest(BaseModel):
    content: str = Field(min_length=1, max_length=300)
    reply_to_comment_id: str = ""


class ChannelGreetResponse(BaseModel):
    post: ChannelPostResponse
    contact: ContactSummary
    unlocked_now: bool
    redirect_to: str
    welcome_message: str


class MomentTaskRequest(BaseModel):
    npc_id: str = Field(min_length=1, max_length=64)
    source: str = Field(default="strategist_tool", max_length=64)
    trigger_event: str = Field(min_length=1, max_length=500)
    posting_goal: str = Field(default="", max_length=500)
    content_background: dict = Field(default_factory=dict)
    publish_window_minutes: list[int] = Field(default_factory=lambda: [30, 180])
    priority: float = Field(default=0.5, ge=0.0, le=1.0)
    cooldown_key: str = Field(default="", max_length=128)
    optional_background: list[str] = Field(default_factory=list)


class MomentTaskResponse(BaseModel):
    task_id: str
    scheduled: bool = True


class ChannelPostImageInput(BaseModel):
    image_base64: str = Field(min_length=1)
    image_content_type: str = Field(min_length=1, max_length=64)


class ChannelPostCreateRequest(BaseModel):
    content: str = Field(default="", max_length=2000)
    images: list[ChannelPostImageInput] = Field(default_factory=list, max_length=9)
    location_hint: str = Field(default="", max_length=128)
    visibility: str = Field(default="public", max_length=16)
