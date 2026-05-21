from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.core.config import get_settings
from app.schemas.chat import ChatContextPreviewResponse, ChatSessionResponse, ToolCapability
from app.schemas.single_agent import SingleAgentTurnPlan
from app.services.character_runtime import RuntimeContact
from app.services.character_tools import build_deepseek_v4_flash_chat_tool_definitions, build_tool_definitions
from app.services.chat_mode import (
    active_chat_provider_model,
    chat_agent_mode,
    is_doubao_lite_chat_model,
    is_openrouter_deepseek_chat_model,
    is_openrouter_deepseek_v4_flash_model,
    is_openrouter_structured_chat_model,
)
from app.services.chat_runtime_types import PreparedReplyRequest
from app.services.context_builder import build_single_agent_system_prompt
from app.services.prompt_loader import load_prompt
from app.services.structured_output import build_json_schema_response_format
from app.services.time_context import format_time_context


SINGLE_AGENT_ITEM_CLASSES = ["text", "image", "red_packet", "sticker", "moment"]
SINGLE_AGENT_PLAN_SCHEMA_NAME = "SingleAgentTurnPlan"
OPENROUTER_DEEPSEEK_JSON_NOTE = "chat/openrouter_deepseek_json_note.txt"


def _single_agent_available_tool_names(tool_capabilities: list[object]) -> list[str]:
    names = [
        getattr(capability, "name", "")
        for capability in tool_capabilities
        if getattr(capability, "name", "")
        in {
            "generate_chat_image",
            "send_sticker",
            "send_red_packet",
            "share_contact_card",
            "share_post",
            "unlock_referral_contact",
        }
    ]
    if not names:
        names = ["send_sticker", "generate_chat_image", "send_red_packet", "share_post"]
    return names


def _single_agent_tool_capabilities(tool_capabilities: list[object]) -> list[ToolCapability]:
    return [ToolCapability(name=name, label=_single_agent_tool_label(name)) for name in _single_agent_available_tool_names(tool_capabilities)]


def _single_agent_tool_label(name: str) -> str:
    labels = {
        "generate_chat_image": "发图片",
        "send_sticker": "发表情包",
        "send_red_packet": "发红包",
        "share_contact_card": "发名片",
        "share_post": "分享动态",
        "unlock_referral_contact": "发名片",
    }
    return labels.get(name, name)


def build_single_agent_response_format(
    tool_capabilities: list[object],
    *,
    chat_provider: str = "",
    chat_model: str = "",
) -> dict[str, Any] | type[BaseModel] | None:
    """返回当前聊天模型最适合的结构化输出配置。"""
    if is_openrouter_deepseek_v4_flash_model(chat_provider, chat_model):
        return None
    if is_doubao_lite_chat_model(chat_model) or is_openrouter_structured_chat_model(chat_provider, chat_model):
        return build_json_schema_response_format(SingleAgentTurnPlan, name="single_agent_turn_plan")
    return SingleAgentTurnPlan


def _force_send_chat_message_tool_choice() -> dict[str, Any]:
    return {"type": "function", "function": {"name": "send_chat_message"}}


def build_single_agent_preview(
    *,
    contact: RuntimeContact,
    session: ChatSessionResponse,
    aggregated_text: str,
) -> ChatContextPreviewResponse:
    settings = get_settings()
    provider, model = active_chat_provider_model(settings)
    system_prompt = _build_single_agent_system_prompt(
        contact=contact,
        current_time=session.current_time,
        memory=session.memory,
        visible_signals=session.visible_signals,
        known_people=session.known_people,
        recent_visible_messages=session.messages,
        user_profile=session.user_profile,
        tool_capabilities=session.tool_capabilities,
        social_topic_cards=session.social_topic_cards,
    )
    recent_messages: list[dict[str, str]] = []
    for msg in list(session.messages)[-12:]:
        if not msg.visible_to_npc or msg.sender == "system":
            continue
        label = "聊天对象" if msg.sender == "user" else contact.name
        content = msg.text
        if msg.content_type != "text":
            content = f"[{msg.content_type}] {msg.asset_label or msg.text or '非文本消息'}"
        recent_messages.append(
            {
                "role": "user" if msg.sender == "user" else "assistant",
                "sender_label": label,
                "content": content,
                "time": format_time_context(msg.created_at, display_time=msg.time),
            }
        )

    use_send_chat_tool = is_openrouter_deepseek_v4_flash_model(provider, model)
    use_native_json = not use_send_chat_tool and (is_doubao_lite_chat_model(model) or is_openrouter_structured_chat_model(provider, model))
    structured_description = (
        "使用 OpenRouter function call，强制调用 send_chat_message 输出本轮聊天动作。"
        if use_send_chat_tool
        else (
        "使用原生 response_format=json_schema + strict 输出结构化计划，字段包括 items；Lite 模型关闭 thinking。"
        if use_native_json
        else "使用 MD_JSON + Pydantic 校验输出结构化计划，字段包括 items。"
        )
    )
    action_description = (
        "文本、图片、红包和表情包都通过 send_chat_message.content_parts 表达。"
        if use_send_chat_tool
        else (
        "图片、红包和表情包通过 items 计划交由后端执行；朋友圈只输出 class=moment 极简触发器，由后台补全任务。"
        if use_native_json
        else "朋友圈只输出 class=moment 极简触发器；发图、发红包等非文本动作使用原生 function call。"
        )
    )
    preview_tools = (
        build_deepseek_v4_flash_chat_tool_definitions()
        if use_send_chat_tool
        else [
            {
                "name": f"structured_plan:{SINGLE_AGENT_PLAN_SCHEMA_NAME}",
                "description": (
                    structured_description
                    + f"允许 class：{', '.join(SINGLE_AGENT_ITEM_CLASSES)}。"
                    + action_description
                ),
            }
        ]
    )
    return ChatContextPreviewResponse(
        npc_id=contact.id,
        npc_name=contact.name,
        chat_agent_mode=chat_agent_mode(),
        system_prompt=system_prompt,
        user_message="",
        recent_messages=recent_messages,
        tools=preview_tools,
        provider=provider,
        model=model,
    )


def build_single_agent_request(
    *,
    contact: RuntimeContact,
    session: ChatSessionResponse,
    user_text: str,
) -> PreparedReplyRequest:
    settings = get_settings()
    provider, model = active_chat_provider_model(settings)
    use_send_chat_tool = is_openrouter_deepseek_v4_flash_model(provider, model)
    use_native_json = not use_send_chat_tool and (is_doubao_lite_chat_model(model) or is_openrouter_structured_chat_model(provider, model))
    tools = (
        build_deepseek_v4_flash_chat_tool_definitions()
        if use_send_chat_tool
        else [] if use_native_json else build_tool_definitions(_single_agent_tool_capabilities(session.tool_capabilities))
    )
    return PreparedReplyRequest(
        system_prompt=_build_single_agent_system_prompt(
            contact=contact,
            current_time=session.current_time,
            memory=session.memory,
            visible_signals=session.visible_signals,
            known_people=session.known_people,
            recent_visible_messages=session.messages,
            user_profile=session.user_profile,
            tool_capabilities=session.tool_capabilities,
            social_topic_cards=session.social_topic_cards,
        ),
        tools=tools,
        tool_choice="required" if use_send_chat_tool else None,
        response_format=build_single_agent_response_format(
            session.tool_capabilities,
            chat_provider=provider,
            chat_model=model,
        ),
        temperature=settings.single_agent_chat_temperature,
        top_p=settings.single_agent_chat_top_p,
        reasoning_effort=None if (use_native_json and not is_openrouter_deepseek_chat_model(provider, model)) else settings.single_agent_chat_reasoning_effort,
        parallel_tool_calls=False,
    )


def _build_single_agent_system_prompt(
    *,
    contact: RuntimeContact,
    current_time: str,
    memory,
    visible_signals,
    known_people,
    recent_visible_messages,
    user_profile,
    tool_capabilities,
    social_topic_cards: str = "",
) -> str:
    settings = get_settings()
    provider, model = active_chat_provider_model(settings)
    base_prompt = build_single_agent_system_prompt(
        contact=contact,
        current_time=current_time,
        memory=memory,
        visible_signals=visible_signals,
        known_people=known_people,
        recent_visible_messages=recent_visible_messages,
        user_profile=user_profile,
        tool_capabilities=tool_capabilities,
        social_topic_cards=social_topic_cards,
    )
    if is_openrouter_deepseek_chat_model(provider, model) and not is_openrouter_deepseek_v4_flash_model(provider, model):
        return base_prompt + "\n\n" + load_prompt(OPENROUTER_DEEPSEEK_JSON_NOTE, fallback=_openrouter_deepseek_json_note_fallback())
    return base_prompt


def _openrouter_deepseek_json_note_fallback() -> str:
    return (
        "OpenRouter DeepSeek 需要只输出合法 JSON 对象，不要 Markdown、代码块、解释、纯数字或空内容。"
        "顶层必须包含 items 数组。"
        "items 中可使用 class=moment 作为极简朋友圈触发器，格式示例：{\"class\":\"moment\",\"moment_hint\":\"周末碎片\",\"delay_ms\":0}。"
        "最小可见聊天示例：{\"items\":[{\"class\":\"text\",\"text\":\"在。\",\"delay_ms\":0}]}"
    )
