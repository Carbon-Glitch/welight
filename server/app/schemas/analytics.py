from __future__ import annotations

from pydantic import BaseModel, Field


class AnalyticsEventRequest(BaseModel):
    event_type: str = Field(min_length=1, max_length=64)
    npc_id: str = ""
    session_id: str = ""
    payload: dict = Field(default_factory=dict)


class AnalyticsEventResponse(BaseModel):
    accepted: bool
    event_id: str = ""
