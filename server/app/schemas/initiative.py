from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.chat import ContactSummary, ProactiveSnapshot


class InitiativeThreadResponse(BaseModel):
    contact: ContactSummary
    proactive: ProactiveSnapshot
    redirect_to: str
    unread_count: int = Field(ge=0)


class InitiativeCheckResponse(BaseModel):
    total_threads: int = Field(ge=0)
    pending_threads: int = Field(ge=0)
    unread_threads: int = Field(ge=0)
    threads: list[InitiativeThreadResponse]
