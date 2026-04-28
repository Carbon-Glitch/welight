from __future__ import annotations

from typing import TYPE_CHECKING

from app.schemas.chat import InteractionFit, ResponseProfileSnapshot
from app.services.reply_agent import build_prompt_instruction, build_reply_agent_decision, build_typing_script

if TYPE_CHECKING:
    from app.services.chat_store import ContactProfile


def build_response_profile(
    *,
    contact: ContactProfile,
    interaction_fit: InteractionFit,
    previous_interaction_fit: InteractionFit | None = None,
) -> ResponseProfileSnapshot:
    return build_reply_agent_decision(
        contact,
        interaction_fit,
        previous_interaction_fit=previous_interaction_fit,
    )


__all__ = [
    "build_prompt_instruction",
    "build_response_profile",
    "build_typing_script",
]
