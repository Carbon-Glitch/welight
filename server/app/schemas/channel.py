from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.chat import ContactSummary


class ChannelReaction(BaseModel):
    emoji: str
    count: int = Field(ge=0)


class ChannelPostResponse(BaseModel):
    id: str
    author: str
    author_npc_id: str
    emotion: str
    time: str
    created_at: str = ""
    content: str
    content_type: str = "text"
    asset_emoji: str = ""
    asset_label: str = ""
    asset_tone: str = ""
    image_url: str = ""
    image_prompt: str = ""
    teaser: str
    reactions: list[ChannelReaction]
    unlock_npc_id: Optional[str] = None
    is_contact_unlocked: bool
    greet_label: str


class ChannelReactionRequest(BaseModel):
    emoji: str = Field(min_length=1, max_length=8)


class ChannelGreetResponse(BaseModel):
    post: ChannelPostResponse
    contact: ContactSummary
    unlocked_now: bool
    redirect_to: str
    welcome_message: str
