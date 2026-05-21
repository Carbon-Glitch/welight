from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings
from app.schemas.chat import ChatContextPreviewResponse, ChatSessionResponse, StrategistContextPreviewResponse
from app.services.character_runtime import RuntimeContact, append_system_message, build_session
from app.services.character_tools import build_tool_definitions
from app.services.chat_mode import active_chat_provider_model, chat_agent_mode, is_single_agent_mode
from app.services.chat_multimodal_service import summarize_message_for_text_context
from app.services.chat_runtime_types import PreparedReplyRequest
from app.services.context_builder import build_character_system_prompt, build_strategist_context_text, build_strategist_payload
from app.services.llm_adapter import llm_adapter
from app.services.npc_definition_repository import list_npc_secret_layers
from app.services.prompt_loader import load_prompt
from app.services.time_context import format_time_context


logger = logging.getLogger(__name__)
NEXT_STEP_SYSTEM_PREFIX = "[下一步建议]"
MALE_NEXT_STEP_PROMPT = "chat/男npc两性军师.txt"
FEMALE_NEXT_STEP_PROMPT = "chat/女npc两性军师.txt"
SAME_GENDER_NEXT_STEP_PROMPT = "chat/同性聊天军师.txt"


def build_dual_agent_preview(
    *,
    contact: RuntimeContact,
    session: ChatSessionResponse,
) -> ChatContextPreviewResponse:
    system_prompt = build_character_system_prompt(
        contact=contact,
        current_time=session.current_time,
        memory=session.memory,
        visible_signals=session.visible_signals,
        known_people=session.known_people,
        recent_visible_messages=session.messages,
        user_profile=session.user_profile,
        next_step_advice=next_step_advice_for_context(contact, session),
        social_topic_cards=session.social_topic_cards,
    )
    tool_defs = build_tool_definitions(session.tool_capabilities)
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

    settings = get_settings()
    provider, model = active_chat_provider_model(settings)
    return ChatContextPreviewResponse(
        npc_id=contact.id,
        npc_name=contact.name,
        chat_agent_mode=chat_agent_mode(),
        system_prompt=system_prompt,
        user_message="",
        recent_messages=recent_messages,
        tools=[
            {
                "name": tool.get("function", {}).get("name", ""),
                "description": tool.get("function", {}).get("description", ""),
            }
            for tool in tool_defs
        ],
        provider=provider,
        model=model,
    )


async def build_strategist_preview(
    *,
    npc_id: str,
    contact: RuntimeContact,
    session: ChatSessionResponse,
) -> StrategistContextPreviewResponse:
    secret_layers = await list_npc_secret_layers(npc_id)
    latest_user_text = ""
    for msg in reversed(session.messages):
        if not msg.visible_to_npc:
            continue
        if msg.sender == "user":
            latest_user_text = summarize_message_for_text_context(msg)
            if latest_user_text:
                break

    system_prompt = _next_step_prompt_for_context(contact, session)
    payload = build_strategist_payload(
        contact=contact,
        current_time=session.current_time,
        memory=session.memory,
        secret_layers=secret_layers,
        visible_signals=session.visible_signals,
        known_people=session.known_people,
        tool_capabilities=session.tool_capabilities,
        recent_visible_messages=session.messages,
        user_profile=session.user_profile,
        latest_chat_partner_message=latest_user_text,
    )
    rendered_context = build_strategist_context_text(
        contact=contact,
        current_time=session.current_time,
        memory=session.memory,
        secret_layers=secret_layers,
        visible_signals=session.visible_signals,
        known_people=session.known_people,
        tool_capabilities=session.tool_capabilities,
        recent_visible_messages=session.messages,
        user_profile=session.user_profile,
        latest_chat_partner_message=latest_user_text,
    )
    settings = get_settings()
    return StrategistContextPreviewResponse(
        npc_id=npc_id,
        npc_name=contact.name,
        system_prompt=system_prompt,
        payload=payload,
        rendered_context=rendered_context,
        provider=settings.next_step_provider,
        model=settings.next_step_model,
    )


async def prepare_dual_agent_turn_context(
    *,
    npc_id: str,
    contact: RuntimeContact,
    session: ChatSessionResponse,
    aggregated_text: str,
) -> tuple[str, ChatSessionResponse, str | None]:
    next_step_advice = await generate_and_store_next_step_advice_for_turn(
        npc_id=npc_id,
        latest_chat_partner_message=aggregated_text,
        contact=contact,
        session=session,
    )
    session = await build_session(npc_id, mark_read=False)
    latest_aggregated_text = _aggregate_latest_user_text(session, fallback=aggregated_text)
    if latest_aggregated_text != aggregated_text:
        aggregated_text = latest_aggregated_text
        next_step_advice = await generate_and_store_next_step_advice_for_turn(
            npc_id=npc_id,
            latest_chat_partner_message=aggregated_text,
            contact=contact,
            session=session,
        )
        session = await build_session(npc_id, mark_read=False)
    else:
        aggregated_text = latest_aggregated_text
    return aggregated_text, session, next_step_advice


def build_dual_agent_request(
    *,
    contact: RuntimeContact,
    session: ChatSessionResponse,
    next_step_advice: str | None,
) -> PreparedReplyRequest:
    advice_for_context = next_step_advice if next_step_advice is not None else next_step_advice_for_context(contact, session)
    return PreparedReplyRequest(
        system_prompt=build_character_system_prompt(
            contact=contact,
            current_time=session.current_time,
            memory=session.memory,
            visible_signals=session.visible_signals,
            known_people=session.known_people,
            recent_visible_messages=session.messages,
            user_profile=session.user_profile,
            next_step_advice=advice_for_context,
            social_topic_cards=session.social_topic_cards,
        ),
        tools=build_tool_definitions(session.tool_capabilities),
        tool_choice=None,
        response_format=None,
        temperature=None,
        top_p=None,
        reasoning_effort=None,
        parallel_tool_calls=None,
    )


async def generate_and_store_next_step_advice_for_turn(
    npc_id: str,
    latest_chat_partner_message: str,
    *,
    contact: RuntimeContact,
    session: ChatSessionResponse,
) -> str | None:
    if not _should_use_strategist(contact, session):
        return None
    try:
        advice = await _generate_next_step_advice(
            contact=contact,
            user_text=latest_chat_partner_message,
            session=session,
        )
    except Exception:
        logger.exception("[CHAT] [ERROR] action=generate_next_step_advice | npc_id=%s", npc_id)
        return ""
    if advice:
        await append_system_message(npc_id, f"{NEXT_STEP_SYSTEM_PREFIX}\n{advice}")
    return advice


def next_step_advice_for_context(contact: object, session: ChatSessionResponse) -> str | None:
    if not _should_use_strategist(contact, session):
        return None
    return _stored_next_step_advice(session)


def next_step_prompt_for_npc(contact: object) -> str:
    normalized = _infer_npc_gender(contact)
    if normalized.startswith("女") or normalized in {"female", "f", "woman", "girl"}:
        return load_prompt(FEMALE_NEXT_STEP_PROMPT, fallback=_next_step_prompt_fallback("female"))
    return load_prompt(MALE_NEXT_STEP_PROMPT, fallback=_next_step_prompt_fallback("male"))


async def _generate_next_step_advice(
    *,
    contact: RuntimeContact,
    user_text: str,
    session: ChatSessionResponse,
) -> str:
    secret_layers = await list_npc_secret_layers(contact.id)
    rendered_context = build_strategist_context_text(
        contact=contact,
        current_time=session.current_time,
        memory=session.memory,
        secret_layers=secret_layers,
        visible_signals=session.visible_signals,
        known_people=session.known_people,
        tool_capabilities=session.tool_capabilities,
        recent_visible_messages=session.messages,
        user_profile=session.user_profile,
        latest_chat_partner_message=user_text,
    )
    result = await llm_adapter.agenerate_text_task(
        task_name="npc_next_step_advice",
        system_prompt=_next_step_prompt_for_context(contact, session),
        user_payload=rendered_context,
        max_output_tokens=1000,
        temperature=0.6,
        force_provider=get_settings().next_step_provider,
        model=get_settings().next_step_model,
    )
    return result.text.strip()


def _aggregate_latest_user_text(session: ChatSessionResponse, *, fallback: str) -> str:
    rows: list[str] = []
    for message in reversed(session.messages):
        if message.sender == "npc" and message.visible_to_npc:
            break
        if not message.visible_to_npc:
            continue
        if message.sender == "user":
            content = summarize_message_for_text_context(message)
            if content:
                rows.append(content)
    rows.reverse()
    return "\n".join(rows) or fallback


def _stored_next_step_advice(session: ChatSessionResponse) -> str:
    for message in reversed(session.messages):
        if message.sender != "system":
            continue
        text = (message.text or "").strip()
        if text.startswith(NEXT_STEP_SYSTEM_PREFIX):
            return text.removeprefix(NEXT_STEP_SYSTEM_PREFIX).strip()
    return ""


def _should_use_strategist(contact: object, session: ChatSessionResponse) -> bool:
    if is_single_agent_mode():
        return False
    npc_gender = _normalize_gender(_infer_npc_gender(contact))
    user_gender = _normalize_gender(session.user_profile.gender)
    return bool(npc_gender and user_gender)


def _next_step_prompt_for_context(contact: object, session: ChatSessionResponse) -> str:
    npc_gender = _normalize_gender(_infer_npc_gender(contact))
    user_gender = _normalize_gender(session.user_profile.gender)
    if npc_gender and user_gender and npc_gender == user_gender:
        return load_prompt(SAME_GENDER_NEXT_STEP_PROMPT, fallback=_same_gender_prompt_fallback())
    return next_step_prompt_for_npc(contact)


def _infer_npc_gender(contact: object) -> str:
    metadata = getattr(contact, "metadata", {}) or {}
    asset_profile = getattr(contact, "asset_profile", {}) or {}
    candidates = [
        getattr(contact, "gender", ""),
        metadata.get("npc_gender") if isinstance(metadata, dict) else "",
        metadata.get("gender") if isinstance(metadata, dict) else "",
        asset_profile.get("npc_gender") if isinstance(asset_profile, dict) else "",
        asset_profile.get("gender") if isinstance(asset_profile, dict) else "",
        getattr(contact, "public_identity", ""),
        getattr(contact, "role_label", ""),
        getattr(contact, "role", ""),
        getattr(contact, "visual_impression", ""),
    ]
    text = " ".join(str(item).strip().lower() for item in candidates if str(item).strip())
    if any(token in text for token in ("女性", "女生", "女孩", "女人", "女友", "学姐", "姐姐", "female", "woman", "girl", "她")):
        return "女"
    if any(token in text for token in ("男性", "男生", "男人", "男友", "学长", "哥哥", "male", "man", "boy", "他")):
        return "男"
    return ""


def _normalize_gender(value: object) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    if any(token in text for token in ("女性", "女生", "女孩", "女人", "女", "female", "woman", "girl", "f")):
        return "女"
    if any(token in text for token in ("男性", "男生", "男人", "男", "male", "man", "boy", "m")):
        return "男"
    return ""


def _next_step_prompt_fallback(positioning: str) -> str:
    label = "女性" if positioning == "female" else "男性"
    return (
        f"你是 NPC 背后的{label}军师 agent。只根据完整角色卡、聊天对象资料、短期记忆和 NPC 的记忆，"
        "输出下一步建议。不要输出量化状态，不要替 NPC 直接说话，不要泄露秘密。"
        "直接输出自然语言建议，不要输出 JSON、字段名或代码块。"
    )


def _same_gender_prompt_fallback() -> str:
    return (
        "你是 NPC 背后的同性聊天军师 agent。只根据完整角色卡、聊天对象资料、短期记忆和 NPC 的记忆，"
        "输出下一步建议。重点提升同伴关系里的趣味、故事感、好奇心、共同话题和可持续互动。"
        "不要输出量化状态，不要替 NPC 直接说话，不要泄露秘密。"
        "直接输出自然语言建议，不要输出 JSON、字段名或代码块。"
    )
