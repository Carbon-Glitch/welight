from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from app.services.character_tools import ToolDispatch


@dataclass(frozen=True)
class GeneratedTurn:
    provider: str
    model: str
    text: str
    used_tools: list[str]
    reaction_text: str = ""
    dispatches: tuple[ToolDispatch, ...] = ()
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True)
class PreparedReplyRequest:
    system_prompt: str
    tools: list[dict[str, Any]]
    tool_choice: str | dict[str, Any] | None
    response_format: dict[str, Any] | type[BaseModel] | None
    temperature: float | None
    top_p: float | None
    reasoning_effort: str | None
    parallel_tool_calls: bool | None
