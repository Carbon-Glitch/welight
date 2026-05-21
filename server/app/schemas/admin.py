from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.channel import ChannelPostResponse


class AdminNpcRow(BaseModel):
    id: str
    name: str
    role: str
    mood: str
    avatar_url: str = ""
    online_status: str
    last_message: str
    response_hint: str
    preferred_style: str
    channel_style: str
    active_hours: str
    is_unlocked: bool
    is_generated: bool
    is_channel_frozen: bool
    channel_post_count: int = Field(ge=0)


class AdminNpcOverview(BaseModel):
    total_npcs: int = Field(ge=0)
    generated_npcs: int = Field(ge=0)
    unlocked_npcs: int = Field(ge=0)
    frozen_channel_npcs: int = Field(ge=0)
    total_channel_posts: int = Field(ge=0)


class AdminNpcDashboardResponse(BaseModel):
    overview: AdminNpcOverview
    npcs: list[AdminNpcRow]
    recent_posts: list[ChannelPostResponse]


class GenerateNpcRequest(BaseModel):
    count: int = Field(default=1, ge=1, le=5)


class BackfillNpcAvatarsRequest(BaseModel):
    only_missing: bool = True


class ToggleNpcChannelRequest(BaseModel):
    frozen: bool


class AdminFeedBatchResponse(BaseModel):
    queued_count: int = Field(ge=0)
    queue_ids: list[str]


class AdminRecommendationExecutionResponse(BaseModel):
    npc_id: str
    strategy: str
    teaser_queue_id: str
    contact_queue_id: str
    teaser_scheduled_for: str
    contact_scheduled_for: str
