from __future__ import annotations

import asyncio
import logging
import random
from datetime import datetime, timezone

from app.schemas.chat import ChatMessage
from app.services.character_runtime import build_session, get_contact
from app.services.llm_adapter import llm_adapter
from app.services.prompt_loader import load_prompt
from app.services.scheduled_action_repository import schedule_proactive_action

logger = logging.getLogger(__name__)

PROACTIVE_WRITER_PROMPT = load_prompt(
    "chat/proactive_message_writer.txt",
    fallback=(
        "你现在是 {contact_name}，正在聊天软件里给同一个人补发一条主动消息。\n"
        "角色信息：身份：{role}，偏好语气：{preferred_style}，当前关系阶段：{relationship_stage}\n"
        "要求：只输出最终发给用户的一条私聊消息，20-60字，必须像真人补发。"
    ),
)


async def maybe_schedule_proactive_message(npc_id: str) -> None:
    """对话结束后，判断是否需要调度一条 NPC 主动消息。"""
    try:
        contact = await get_contact(npc_id)
        session = await build_session(npc_id, mark_read=False)

        if not session.messages:
            return

        last_msg = session.messages[-1]
        # 只有最后一条是 NPC 发的才可能触发主动消息
        if last_msg.sender != "npc":
            return

        # 概率控制：50% 概率触发，避免每次对话后都调度
        if random.random() > 0.5:
            logger.info("proactive_message_skipped npc_id=%s reason=probability", npc_id)
            return

        recent_chat = _format_recent_chat(session.messages[-8:])
        current_time = session.current_time

        system_prompt = PROACTIVE_WRITER_PROMPT.format(
            contact_name=contact.name,
            role=contact.role,
            preferred_style=contact.interaction_style or "自然聊天",
            relationship_stage=session.relationship.stage_label,
            ta_perception=session.memory.ta_perception or "暂无稳定印象",
            memory_summary=session.memory.summary or "暂无记忆",
            user_facts="\n".join(f"- {item}" for item in session.memory.memory_entries[:3]) if session.memory.memory_entries else "暂无",
            breakpoint_line=session.relationship.last_breakpoint_summary or "暂无悬念",
            message_goal="",
            tone_hint="",
        )

        user_prompt = (
            f"[最近对话]\n{recent_chat}\n\n"
            f"当前时间：{current_time}\n"
            f"上次你发消息的时间：{last_msg.time}\n\n"
            "如果你现在想主动发一条消息，请直接输出内容；不想发就输出空字符串。"
        )

        result = await llm_adapter.agenerate_reply(
            system_prompt=system_prompt,
            history=[],
            user_message=user_prompt,
            npc_name=contact.name,
            tools=None,
        )

        text = result.text.strip().split("\n")[0].strip()
        if not text:
            logger.info("proactive_message_skipped npc_id=%s reason=empty_generation", npc_id)
            return

        # 延迟时间：5-30 分钟
        delay_seconds = random.randint(300, 1800)

        await schedule_proactive_action(
            npc_id=npc_id,
            text=text,
            delay_seconds=delay_seconds,
            trigger="conversation_follow_up",
        )
        logger.info(
            "proactive_message_scheduled npc_id=%s delay_seconds=%s text_preview=%s",
            npc_id,
            delay_seconds,
            text[:50],
        )
    except Exception:
        logger.exception("proactive_message_error npc_id=%s", npc_id)


def _format_recent_chat(messages: list[ChatMessage]) -> str:
    lines: list[str] = []
    for msg in messages:
        sender = "用户" if msg.sender == "user" else "你"
        content = msg.text
        if msg.content_type != "text":
            content = f"[{msg.content_type}]"
        lines.append(f"{sender}：{content}")
    return "\n".join(lines)
