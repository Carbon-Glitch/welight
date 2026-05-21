from __future__ import annotations

import json
import logging
import random
from typing import Any

from app.schemas.chat import ToolCapability
from app.schemas.social_memory import MomentOpportunityResult
from app.services.channel_feed_service import schedule_moment_task
from app.services.character_runtime import build_session, get_contact
from app.services.chat_multimodal_service import summarize_message_for_text_context
from app.services.chat_runtime_types import GeneratedTurn
from app.services.llm_adapter import llm_adapter
from app.services.moment_trigger_service import _already_scheduled_moment, _moment_triggers_from_turn
from app.services.prompt_loader import load_prompt
from app.services.structured_output import build_json_schema_response_format

logger = logging.getLogger(__name__)

MOMENT_OPPORTUNITY_PROMPT = load_prompt(
    "social/moment_opportunity_detector.txt",
    fallback="你是 MomentOpportunityDetector，只输出 JSON。",
)
MOMENT_OPPORTUNITY_RESPONSE_FORMAT = build_json_schema_response_format(
    MomentOpportunityResult,
    name="moment_opportunity",
    require_all_properties=True,
)
OPPORTUNITY_CONFIDENCE_THRESHOLD = 0.72
CHAT_MILESTONE_SOURCE = "chat_milestone"


async def maybe_schedule_moment_from_opportunity(npc_id: str, user_text: str, turn: GeneratedTurn) -> None:
    if _already_scheduled_moment(turn):
        return
    if _moment_triggers_from_turn(turn):
        return
    if not user_text.strip():
        return

    try:
        contact = await get_contact(npc_id)
        session = await build_session(npc_id, mark_read=False)
        payload = {
            "npc": {
                "id": contact.id,
                "name": contact.name,
                "role": contact.role,
                "social_presence": contact.social_presence,
            },
            "relationship": {
                "stage": session.relationship.stage_label,
                "summary": session.relationship.summary,
            },
            "memory": {
                "ta_perception": session.memory.ta_perception,
                "recent_entries": list(session.memory.memory_entries[-4:]),
            },
            "latest_user_text": user_text,
            "latest_npc_reply": turn.text or turn.reaction_text,
            "recent_chat": _recent_chat_payload(session.messages[-10:], contact.name),
        }
        result = await llm_adapter.agenerate_structured_json(
            task_name="moment_opportunity_detector",
            system_prompt=MOMENT_OPPORTUNITY_PROMPT,
            user_payload=payload,
            max_output_tokens=420,
            temperature=0.35,
            response_format=MOMENT_OPPORTUNITY_RESPONSE_FORMAT,
        )
        if not isinstance(result, dict):
            logger.info("[SOCIAL] [INFO] action=opportunity_skip | npc_id=%s | reason=no_result", npc_id)
            return

        decision = MomentOpportunityResult.model_validate(result)
        if not decision.should_schedule_moment:
            logger.info(
                "[SOCIAL] [INFO] action=opportunity_skip | npc_id=%s | reason=llm_decline | detail=%s",
                npc_id,
                decision.reason[:80],
            )
            return
        if decision.confidence < OPPORTUNITY_CONFIDENCE_THRESHOLD:
            logger.info(
                "[SOCIAL] [INFO] action=opportunity_skip | npc_id=%s | reason=low_confidence | confidence=%.2f",
                npc_id,
                decision.confidence,
            )
            return

        content_background = dict(decision.content_background or {})
        content_background.setdefault("source", CHAT_MILESTONE_SOURCE)
        trigger_event = str(content_background.get("chat_summary", "")).strip() or decision.reason or user_text[:80]
        posting_goal = str(content_background.get("posting_goal", "")).strip() or "发一条能被用户读懂但不点名的朋友圈"

        task_id = await schedule_moment_task(
            npc_id=npc_id,
            source=CHAT_MILESTONE_SOURCE,
            trigger_event=trigger_event,
            posting_goal=posting_goal,
            content_background=content_background,
            publish_window_minutes=[20, 120],
            priority=min(0.95, 0.55 + decision.confidence * 0.35),
            cooldown_key=(decision.cooldown_key or f"chat_milestone_{decision.moment_type or 'default'}").strip(),
            optional_background=[decision.reason] if decision.reason else [],
        )
        if task_id:
            logger.info(
                "[SOCIAL] [INFO] action=opportunity_scheduled | npc_id=%s | task_id=%s | confidence=%.2f | type=%s",
                npc_id,
                task_id,
                decision.confidence,
                decision.moment_type,
            )
        else:
            logger.info("[SOCIAL] [INFO] action=opportunity_throttled | npc_id=%s | confidence=%.2f", npc_id, decision.confidence)
    except Exception:
        logger.exception("[SOCIAL] [ERROR] action=opportunity_detector_failed | npc_id=%s", npc_id)


def _recent_chat_payload(messages: list[Any], npc_name: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for message in messages:
        if getattr(message, "sender", "") == "system":
            continue
        content = summarize_message_for_text_context(message)
        if not content:
            continue
        rows.append(
            {
                "sender": "聊天对象" if getattr(message, "sender", "") == "user" else npc_name,
                "content": content,
                "time": str(getattr(message, "time", "")),
            }
        )
    return rows
