from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.chat import ContactSummary
from app.schemas.npc import NpcProfileResponse


class ShakeSkipRequest(BaseModel):
    previous_npc_id: str = ""


class ShakeGreetRequest(BaseModel):
    npc_id: str = Field(min_length=1)


class ShakeMatchResponse(BaseModel):
    profile: NpcProfileResponse
    strategy: str
    match_reason: str
    surprise_element: str = ""
    used_attempts: int = Field(ge=0)
    remaining_attempts: int = Field(ge=0)
    daily_limit: int = Field(ge=1)
    reset_at: str


class ShakeGreetResponse(BaseModel):
    contact: ContactSummary
    unlocked_now: bool
    redirect_to: str
    welcome_message: str
