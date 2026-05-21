from __future__ import annotations

import json
import logging
from typing import Any

from app.schemas.chat import ToolCapability
from app.services.character_runtime import build_session, get_contact
from app.services.character_tools import build_tool_definitions, execute_tool_calls
from app.services.chat_multimodal_service import summarize_message_for_text_context
from app.services.chat_runtime_types import GeneratedTurn
from app.services.llm_adapter import llm_adapter
from app.services.prompt_loader import load_prompt


logger = logging.getLogger(__name__)

MOMENT_TRIGGER_PROMPT = load_prompt(
    "channel/moment_trigger_agent.txt",
    fallback=(
        "你是朋友圈任务军师。只有收到聊天模型给出的 moment 触发器时，"
        "才根据上下文通过 function call 调用 schedule_moment_task；不值得创建时输出 NO_MOMENT。"
    ),
)


async def maybe_schedule_moment_from_chat(npc_id: str, user_text: str, turn: GeneratedTurn) -> None:
    if _already_scheduled_moment(turn):
        return
    if not user_text.strip():
        return
    moment_triggers = _moment_triggers_from_turn(turn)
    if not moment_triggers:
        return
    moment_trigger = moment_triggers[0]

    try:
        contact = await get_contact(npc_id)
        session = await build_session(npc_id, mark_read=False)
        payload = {
            "moment_trigger": moment_trigger,
            "npc": {
                "id": contact.id,
                "name": contact.name,
                "role": contact.role,
                "social_presence": contact.social_presence,
                "interaction_style": contact.interaction_style,
            },
            "relationship": {
                "stage": session.relationship.stage_label,
                "summary": session.relationship.summary,
                "last_breakpoint": session.relationship.last_breakpoint_summary,
            },
            "memory": {
                "summary": session.memory.summary,
                "ta_perception": session.memory.ta_perception,
                "recent_entries": list(session.memory.memory_entries[-4:]),
            },
            "latest_user_text": user_text,
            "latest_npc_reply": turn.text or turn.reaction_text,
            "recent_chat": _recent_chat_payload(session.messages[-8:], contact.name),
        }
        result = await llm_adapter.agenerate_reply(
            system_prompt=MOMENT_TRIGGER_PROMPT,
            history=[],
            user_message=json.dumps(payload, ensure_ascii=False),
            npc_name=contact.name,
            tools=build_tool_definitions([ToolCapability(name="schedule_moment_task", label="安排朋友圈")]),
            tool_choice=None,
            response_format=None,
            temperature=0.25,
            top_p=0.8,
            reasoning_effort=None,
            parallel_tool_calls=False,
        )
        if not result.tool_calls:
            logger.info("[MOMENTS] [INFO] action=chat_trigger_skip | npc_id=%s | reason=no_tool_call", npc_id)
            return
        executed = await execute_tool_calls(npc_id, result.tool_calls)
        task_id = str((executed.metadata.get("moment_task") or {}).get("task_id", "")).strip()
        if task_id:
            logger.info(
                "[MOMENTS] [INFO] action=chat_trigger_scheduled | npc_id=%s | task_id=%s | tool_calls=%s | hint=%s",
                npc_id,
                task_id,
                len(result.tool_calls),
                str(moment_trigger.get("moment_hint", ""))[:80],
            )
        else:
            logger.info(
                "[MOMENTS] [INFO] action=chat_trigger_checked | npc_id=%s | used_tools=%s | scheduled=false",
                npc_id,
                ",".join(executed.used_tools),
            )
    except Exception:
        logger.exception("[MOMENTS] [ERROR] action=chat_trigger_failed | npc_id=%s", npc_id)


def _already_scheduled_moment(turn: GeneratedTurn) -> bool:
    if "schedule_moment_task" in turn.used_tools:
        return True
    if turn.metadata and turn.metadata.get("moment_task"):
        return True
    return False


def _moment_triggers_from_turn(turn: GeneratedTurn) -> list[dict[str, Any]]:
    metadata = turn.metadata or {}
    raw = metadata.get("moment_triggers")
    if not isinstance(raw, list):
        return []
    triggers: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        hint = str(item.get("moment_hint", "")).strip()
        if not hint:
            continue
        triggers.append({"moment_hint": hint})
    return triggers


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
