from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import desc, select
from pydantic import ValidationError

from app.core import db as db_core
from app.models import ConversationMessage, NpcDefinitionRecord, NpcFeedPostRecord
from app.schemas.chat import ToolCapability
from app.schemas.single_agent import CreateMomentPostTaskArgs, SearchMomentsArgs, SendChatMessageArgs
from app.services.channel_feed_service import list_channel_feed, schedule_moment_task
from app.services.character_runtime import DEFAULT_USER_ID, claim_referral_unlock
from app.services.image_pipeline_service import generate_and_store_image
from app.services.sticker_service import select_sticker
from app.services.time_context import format_time_context


logger = logging.getLogger(__name__)

SEND_CHAT_MESSAGE_TOOL_NAME = "send_chat_message"
SEARCH_MOMENTS_TOOL_NAME = "search_moments"
CREATE_MOMENT_POST_TASK_TOOL_NAME = "create_moment_post_task"


@dataclass(frozen=True)
class ToolDispatch:
    content_type: str
    text: str = ""
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolExecutionResult:
    used_tools: list[str] = field(default_factory=list)
    dispatches: list[ToolDispatch] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def build_tool_definitions(capabilities: list[ToolCapability]) -> list[dict[str, Any]]:
    tool_defs: list[dict[str, Any]] = []
    for capability in capabilities:
        if capability.name == "generate_chat_image":
            tool_defs.append(
                {
                    "type": "function",
                    "function": {
                        "name": "generate_chat_image",
                        "description": (
                            "当角色此刻真的会在微信里发图片时调用，用于生成聊天图片并附带自然配文。"
                            "适合回应对方明确想看、提供新的现场信息、制造临场感或推进邀约；"
                            "不要把它当作每轮默认回复，也不要机械重复上一张相似风景。"
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "caption": {"type": "string", "description": "发送图片前的自然配文"},
                                "image_prompt": {"type": "string", "description": "给图片生成模型的具体画面描述"},
                                "image_style": {"type": "string", "description": "图片风格标签，如 candid_phone/night_drive/desk_scene"},
                                "send_reason": {"type": "string", "description": "此刻为什么自然会发这张图，仅供后端记录"},
                            },
                            "required": ["caption", "image_prompt"],
                        },
                    },
                }
            )
        elif capability.name == "send_sticker":
            tool_defs.append(
                {
                    "type": "function",
                    "function": {
                        "name": "send_sticker",
                        "description": "当角色此刻更适合发一个贴纸或表情包时调用。",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "sticker_name": {"type": "string"},
                                "sticker_query": {"type": "string"},
                                "sticker_tone": {"type": "string"},
                                "emoji": {"type": "string"},
                                "caption": {"type": "string"},
                            },
                            "required": ["sticker_name"],
                        },
                    },
                }
            )
        elif capability.name == "send_red_packet":
            tool_defs.append(
                {
                    "type": "function",
                    "function": {
                        "name": "send_red_packet",
                        "description": "当角色自然会通过红包表达偏心、照顾或逗趣时调用。",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "amount": {"type": "number", "exclusiveMinimum": 0, "maximum": 200, "description": "红包金额，大于0且不超过200元"},
                                "blessing": {"type": "string"},
                            },
                            "required": ["amount", "blessing"],
                        },
                    },
                }
            )
        elif capability.name == "share_contact_card":
            tool_defs.append(
                {
                    "type": "function",
                    "function": {
                        "name": "share_contact_card",
                        "description": "当角色自然会分享一个联系人名片时调用。",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "contact_name": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                            "required": ["contact_name"],
                        },
                    },
                }
            )
        elif capability.name == "share_post":
            tool_defs.append(
                {
                    "type": "function",
                    "function": {
                        "name": "share_post",
                        "description": "当角色自然会顺手分享一条自己的公开动态时调用。",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "commentary": {"type": "string"},
                            },
                            "required": [],
                        },
                    },
                }
            )
        elif capability.name == "unlock_referral_contact":
            tool_defs.append(
                {
                    "type": "function",
                    "function": {
                        "name": "unlock_referral_contact",
                        "description": "当角色自然会把另一个联系人介绍给用户时调用。",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "note": {"type": "string"},
                            },
                            "required": [],
                        },
                    },
                }
            )
        elif capability.name == "schedule_moment_task":
            tool_defs.append(
                {
                    "type": "function",
                    "function": {
                        "name": "schedule_moment_task",
                        "description": (
                            "当这轮聊天里出现少量高价值、事件驱动、用户可轻推的关系变化时调用，"
                            "用于创建一条未来可能发布的朋友圈任务。不要直接发布，不要重复调用。"
                        ),
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "trigger_event": {"type": "string", "description": "发生了什么，以及为什么值得发朋友圈"},
                                "posting_goal": {"type": "string", "description": "这条朋友圈想展示什么"},
                                "content_background": {"type": "object", "description": "场景、潜台词、边界等"},
                                "publish_window_minutes": {
                                    "type": "array",
                                    "items": {"type": "integer"},
                                    "minItems": 2,
                                    "maxItems": 2,
                                },
                                "priority": {"type": "number"},
                                "cooldown_key": {"type": "string"},
                                "optional_background": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["trigger_event"],
                        },
                    },
                }
            )
    return tool_defs


def build_send_chat_message_tool_definition() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": SEND_CHAT_MESSAGE_TOOL_NAME,
            "description": "生成 NPC 在私聊中要发送给用户的一条或多条微信消息。",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "content_parts": {
                        "type": "array",
                        "description": "本轮要发送的消息块，按顺序执行，最多 5 条。",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "type": {"type": "string", "enum": ["text", "sticker", "image", "red_packet"]},
                                "text": {"type": "string", "description": "type=text 时填写的聊天文字。"},
                                "sticker_intent": {"type": "string", "description": "type=sticker 时填写表情包意图，不要编造素材 URL。"},
                                "image_intent": {"type": "string", "description": "type=image 时填写图片生成意图，不要编造图片 URL。"},
                                "caption": {"type": "string", "description": "图片、表情或红包前后的自然配文，可为空。"},
                                "amount": {"type": "number", "description": "type=red_packet 时填写红包金额。"},
                                "blessing": {"type": "string", "description": "type=red_packet 时填写红包祝福语。"},
                                "delay_ms": {"type": "integer", "description": "当前消息块发送前的延迟毫秒数。"},
                            },
                            "required": ["type"],
                        },
                    },
                    "delivery": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "mode": {"type": "string", "enum": ["immediate", "delayed"]},
                            "delay_seconds": {"type": "integer"},
                            "reason": {"type": "string"},
                        },
                        "required": ["mode", "delay_seconds", "reason"],
                    },
                    "intent": {"type": "string", "description": "本轮回复意图。"},
                    "tone": {"type": "string", "description": "本轮语气。"},
                    "state_delta_hint": {"type": "string", "description": "给状态跟踪器的状态变化提示，不直接改 narrative_state。"},
                },
                "required": ["content_parts", "delivery", "intent", "tone", "state_delta_hint"],
            },
        },
    }


def build_search_moments_tool_definition() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": SEARCH_MOMENTS_TOOL_NAME,
            "description": (
                "查询 NPC 当前可见的朋友圈动态，用于理解上下文或引用近期动态。"
                "返回结果同时包含文案和配图视觉线索；回答前要把文字、图片描述、地点和事件摘要一起判断。"
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "query": {"type": "string", "description": "要查找的朋友圈主题、人物或关键词。"},
                    "scope": {"type": "string", "enum": ["user", "npc", "visible_contacts", "all_visible"]},
                    "limit": {"type": "integer", "description": "最多返回条数，1-10。"},
                    "reason": {"type": "string", "description": "为什么此刻需要查询朋友圈。"},
                },
                "required": ["query", "scope", "limit", "reason"],
            },
        },
    }


def build_create_moment_post_task_tool_definition() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": CREATE_MOMENT_POST_TASK_TOOL_NAME,
            "description": "为 NPC 创建一条朋友圈发布任务；只创建任务，不直接发布。",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "topic": {"type": "string", "description": "朋友圈任务主题或触发事件。"},
                    "copy_intent": {"type": "string", "description": "朋友圈文案想表达什么。"},
                    "media_intent": {"type": "string", "description": "图片或素材方向，不要编造 URL。"},
                    "publish_timing": {"type": "string", "enum": ["now", "delayed", "background"]},
                    "reason": {"type": "string", "description": "为什么 NPC 此刻会创建这条朋友圈任务。"},
                },
                "required": ["topic", "copy_intent", "media_intent", "publish_timing", "reason"],
            },
        },
    }


def build_send_long_essay_tool_definition() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "send_long_essay",
            "description": "当角色情绪极大爆发、极其严肃、拉扯较深或认真探讨时调用，输出不受1-18字字数限制的长篇深情大作。普通聊天千万不要调用此工具。",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "text": {"type": "string", "description": "要发送的完整长文或小作文文本。"},
                    "emotional_trigger": {"type": "string", "description": "触发写小作文的情绪或动机（例如：感动、委屈、决绝、极度认真等）。"},
                    "delay_ms": {"type": "integer", "description": "小作文发送前的延迟毫秒数。"},
                },
                "required": ["text"],
            },
        },
    }


def build_deepseek_v4_flash_chat_tool_definitions() -> list[dict[str, Any]]:
    return [
        build_send_chat_message_tool_definition(),
        build_search_moments_tool_definition(),
        build_create_moment_post_task_tool_definition(),
        build_send_long_essay_tool_definition(),
    ]


def is_valid_send_chat_message_tool_call(tool_call: dict[str, Any]) -> bool:
    function = tool_call.get("function", {})
    if not isinstance(function, dict) or str(function.get("name", "")).strip() != SEND_CHAT_MESSAGE_TOOL_NAME:
        return False
    try:
        SendChatMessageArgs.model_validate(_load_arguments(function.get("arguments")))
    except ValidationError:
        return False
    return True


def is_final_chat_tool_call(tool_call: dict[str, Any]) -> bool:
    function = tool_call.get("function", {})
    name = str(function.get("name", "")).strip() if isinstance(function, dict) else ""
    return name in (SEND_CHAT_MESSAGE_TOOL_NAME, "send_long_essay")


async def execute_tool_calls(npc_id: str, tool_calls: list[dict[str, Any]]) -> ToolExecutionResult:
    used_tools: list[str] = []
    dispatches: list[ToolDispatch] = []
    metadata: dict[str, Any] = {}
    sticker_sent_in_this_execution = False
    for tool_call in tool_calls:
        function = tool_call.get("function", {})
        name = str(function.get("name", "")).strip()
        if not name:
            continue
        arguments = _load_arguments(function.get("arguments"))
        used_tools.append(name)
        if name == SEND_CHAT_MESSAGE_TOOL_NAME:
            try:
                message_args = SendChatMessageArgs.model_validate(arguments)
            except ValidationError as exc:
                logger.warning("[CHAT] [WARN] action=invalid_send_chat_message_tool | error=%s", exc.errors())
                used_tools.pop()
                continue
            nested_tools, nested_dispatches, nested_metadata = await _dispatches_from_send_chat_message(npc_id, message_args)
            used_tools.extend(nested_tools)
            dispatches.extend(nested_dispatches)
            metadata.update(nested_metadata)
            if message_args.delivery.mode == "delayed":
                metadata["delivery"] = message_args.delivery.model_dump(mode="json")
            if message_args.intent or message_args.tone or message_args.state_delta_hint:
                metadata["chat_action"] = {
                    "intent": message_args.intent,
                    "tone": message_args.tone,
                    "state_delta_hint": message_args.state_delta_hint,
                }
        elif name == "generate_chat_image":
            caption = str(arguments.get("caption", "")).strip()
            image_prompt = str(arguments.get("image_prompt", "")).strip()
            if caption:
                dispatches.append(ToolDispatch(content_type="text", text=caption))
            if image_prompt:
                try:
                    # Query NPC definition to retrieve consistent avatar URL
                    factory = db_core.get_session_factory()
                    npc_avatar_url = None
                    async with factory() as db_session:
                        npc_rec = await db_session.scalar(
                            select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id)
                        )
                        if npc_rec:
                            npc_avatar_url = npc_rec.avatar_url or (npc_rec.asset_profile_json or {}).get("avatar_url", "")

                    generated = await asyncio.to_thread(
                        generate_and_store_image,
                        prompt=image_prompt,
                        key_prefix=f"chat-images/{npc_id}",
                        image_url=npc_avatar_url,
                    )
                    image_url = str(generated.get("image_url", ""))
                    dispatches.append(
                        ToolDispatch(
                            content_type="image",
                            payload={
                                "asset_label": str(arguments.get("image_style", "聊天图片")) or "聊天图片",
                                "asset_tone": "generated",
                                "image_url": image_url,
                            }
                        )
                    )
                    metadata.setdefault("tool_results", []).append(
                        _tool_result_payload(
                            tool_call=tool_call,
                            name="generate_chat_image",
                            payload={"success": True, "image_url": image_url},
                        )
                    )
                except Exception as exc:
                    logger.warning("[CHAT] [WARN] action=generate_chat_image_failed | error=%s", str(exc))
                    metadata.setdefault("tool_results", []).append(
                        _tool_result_payload(
                            tool_call=tool_call,
                            name="generate_chat_image",
                            payload={
                                "is_error": True,
                                "error_code": "IMAGE_PIPELINE_ERROR",
                                "recoverable": True,
                                "user_safe_summary": "图片生成失败",
                            },
                        )
                    )
            else:
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="generate_chat_image",
                        payload={"success": True, "note": "No image prompt provided"},
                    )
                )
        elif name == "send_sticker":
            try:
                if sticker_sent_in_this_execution or await _has_recent_sticker_in_two_turn_window(npc_id):
                    logger.warning("[STICKER] [WARN] action=skip_sticker_cooldown | npc_id=%s", npc_id)
                    used_tools.pop()
                    continue
                caption = str(arguments.get("caption", "")).strip()
                if caption:
                    dispatches.append(ToolDispatch(content_type="text", text=caption))
                sticker_query = str(arguments.get("sticker_query", "") or arguments.get("sticker_name", "")).strip()
                sticker_tone = str(arguments.get("sticker_tone", "")).strip()
                sticker = select_sticker(query=sticker_query, tone=sticker_tone)
                if sticker is not None:
                    payload = {
                        "sticker_name": sticker.label,
                        "sticker_query": sticker_query,
                        "sticker_tone": sticker_tone,
                        "sticker_url": sticker.url,
                        "asset_label": sticker.label,
                        "asset_emoji": "",
                    }
                else:
                    payload = {
                        "sticker_name": str(arguments.get("sticker_name", "表情包")),
                        "emoji": str(arguments.get("emoji", "🙂")) or "🙂",
                        "asset_label": str(arguments.get("sticker_name", "表情包")),
                        "asset_emoji": str(arguments.get("emoji", "🙂")) or "🙂",
                    }
                dispatches.append(
                    ToolDispatch(
                        content_type="sticker",
                        payload=payload,
                    )
                )
                sticker_sent_in_this_execution = True
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="send_sticker",
                        payload={"success": True, "sticker_name": payload.get("sticker_name")},
                    )
                )
            except Exception as exc:
                logger.warning("[STICKER] [WARN] action=send_sticker_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="send_sticker",
                        payload={
                            "is_error": True,
                            "error_code": "STICKER_SERVICE_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "表情包发送失败",
                        },
                    )
                )
        elif name == "send_red_packet":
            try:
                amount = float(arguments.get("amount", 0) or 0)
                blessing = str(arguments.get("blessing", "收着"))
                if amount <= 0:
                    logger.warning(
                        "[RED_PACKET] [WARN] action=skip_invalid_npc_red_packet | npc_id=%s | amount=%.2f",
                        npc_id,
                        amount,
                    )
                    used_tools.pop()
                    continue
                if amount > 200:
                    logger.warning(
                        "[RED_PACKET] [WARN] action=clamp_npc_red_packet | npc_id=%s | original_amount=%.2f | clamped_to=200.00",
                        npc_id,
                        amount,
                    )
                    amount = 200.0
                logger.info(
                    "[RED_PACKET] [INFO] sender=npc | npc_id=%s | amount=%.2f | status=unclaimed",
                    npc_id,
                    amount,
                )
                dispatches.append(
                    ToolDispatch(
                        content_type="red_packet",
                        payload={
                            "amount": amount,
                            "blessing": blessing,
                            "asset_label": "红包",
                            "asset_emoji": "🧧",
                        },
                    )
                )
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="send_red_packet",
                        payload={"success": True, "amount": amount},
                    )
                )
            except Exception as exc:
                logger.warning("[RED_PACKET] [WARN] action=send_red_packet_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="send_red_packet",
                        payload={
                            "is_error": True,
                            "error_code": "RED_PACKET_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "红包发送失败",
                        },
                    )
                )
        elif name == "share_contact_card":
            try:
                contact_name = str(arguments.get("contact_name", "联系人"))
                reason = str(arguments.get("reason", ""))
                dispatches.append(
                    ToolDispatch(
                        content_type="contact_card",
                        payload={
                            "contact_name": contact_name,
                            "reason": reason,
                            "asset_label": "好友名片",
                            "asset_emoji": "🪪",
                        },
                    )
                )
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="share_contact_card",
                        payload={"success": True, "contact_name": contact_name},
                    )
                )
            except Exception as exc:
                logger.warning("[CONTACT_CARD] [WARN] action=share_contact_card_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="share_contact_card",
                        payload={
                            "is_error": True,
                            "error_code": "CONTACT_CARD_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "名片分享失败",
                        },
                    )
                )
        elif name == "share_post":
            try:
                shared_post = await _latest_shareable_post(npc_id)
                if shared_post:
                    commentary = str(arguments.get("commentary", ""))
                    dispatches.append(
                        ToolDispatch(
                            content_type="shared_post",
                            payload={
                                "post_id": shared_post["id"],
                                "title": shared_post["title"],
                                "summary": shared_post["summary"],
                                "commentary": commentary,
                                "asset_label": "分享动态",
                                "asset_emoji": "📰",
                            },
                        )
                    )
                    metadata.setdefault("tool_results", []).append(
                        _tool_result_payload(
                            tool_call=tool_call,
                            name="share_post",
                            payload={"success": True, "post_id": shared_post["id"]},
                        )
                    )
                else:
                    metadata.setdefault("tool_results", []).append(
                        _tool_result_payload(
                            tool_call=tool_call,
                            name="share_post",
                            payload={"success": False, "note": "No shareable post found"},
                        )
                    )
            except Exception as exc:
                logger.warning("[SHARE_POST] [WARN] action=share_post_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="share_post",
                        payload={
                            "is_error": True,
                            "error_code": "SHARE_POST_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "动态分享失败",
                        },
                    )
                )
        elif name == "send_long_essay":
            try:
                text = str(arguments.get("text", "")).strip()
                emotional_trigger = str(arguments.get("emotional_trigger", "")).strip()
                delay_ms = arguments.get("delay_ms")
                try:
                    delay_val = int(delay_ms) if delay_ms is not None else 0
                except (ValueError, TypeError):
                    delay_val = 0
                if text:
                    dispatches.append(
                        ToolDispatch(
                            content_type="text",
                            text=text,
                            payload={"style": "long_essay", "emotional_trigger": emotional_trigger}
                        )
                    )
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="send_long_essay",
                        payload={"success": True},
                    )
                )
                metadata["ordered_dispatch_delays_ms"] = [delay_val]
            except Exception as exc:
                logger.warning("[CHAT] [WARN] action=send_long_essay_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="send_long_essay",
                        payload={
                            "is_error": True,
                            "error_code": "LONG_ESSAY_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "长文发送失败",
                        },
                    )
                )
        elif name == "unlock_referral_contact":
            try:
                contact, unlocked_now, starter_message = await claim_referral_unlock(npc_id)
                metadata["referral"] = {
                    "contact": contact.model_dump(mode="json"),
                    "unlocked_now": unlocked_now,
                    "starter_message": starter_message,
                }
                note = str(arguments.get("note", "")).strip()
                if note:
                    dispatches.append(ToolDispatch(content_type="text", text=note))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="unlock_referral_contact",
                        payload={"success": True, "contact_id": getattr(contact, "id", "")},
                    )
                )
            except Exception as exc:
                logger.warning("[REFERRAL] [WARN] action=unlock_referral_contact_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="unlock_referral_contact",
                        payload={
                            "is_error": True,
                            "error_code": "REFERRAL_UNLOCK_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "解锁好友失败",
                        },
                    )
                )
        elif name == "schedule_moment_task":
            try:
                task_id = await schedule_moment_task(
                    npc_id=npc_id,
                    source="strategist_tool",
                    trigger_event=str(arguments.get("trigger_event", "")).strip(),
                    posting_goal=str(arguments.get("posting_goal", "")).strip(),
                    content_background=arguments.get("content_background", {}) if isinstance(arguments.get("content_background"), dict) else {},
                    publish_window_minutes=arguments.get("publish_window_minutes", [30, 180]) if isinstance(arguments.get("publish_window_minutes"), list) else [30, 180],
                    priority=float(arguments.get("priority", 0.5) or 0.5),
                    cooldown_key=str(arguments.get("cooldown_key", "")).strip(),
                    optional_background=[str(item).strip() for item in arguments.get("optional_background", []) if str(item).strip()] if isinstance(arguments.get("optional_background"), list) else [],
                )
                metadata["moment_task"] = {"task_id": task_id}
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="schedule_moment_task",
                        payload={"success": True, "scheduled": bool(task_id), "task_id": task_id},
                    )
                )
            except Exception as exc:
                logger.warning("[MOMENTS] [WARN] action=schedule_moment_task_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name="schedule_moment_task",
                        payload={
                            "is_error": True,
                            "error_code": "SCHEDULE_MOMENT_TASK_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "朋友圈任务调度失败",
                        },
                    )
                )
        elif name == SEARCH_MOMENTS_TOOL_NAME:
            try:
                search_args = SearchMomentsArgs.model_validate(arguments)
            except ValidationError as exc:
                logger.warning("[MOMENTS] [WARN] action=invalid_search_moments_tool | error=%s", exc.errors())
                used_tools.pop()
                continue
            result_payload = await _search_moments_result(search_args)
            metadata.setdefault("tool_results", []).append(
                _tool_result_payload(
                    tool_call=tool_call,
                    name=SEARCH_MOMENTS_TOOL_NAME,
                    payload=result_payload,
                )
            )
        elif name == CREATE_MOMENT_POST_TASK_TOOL_NAME:
            try:
                task_args = CreateMomentPostTaskArgs.model_validate(arguments)
            except ValidationError as exc:
                logger.warning("[MOMENTS] [WARN] action=invalid_create_moment_post_task_tool | error=%s", exc.errors())
                used_tools.pop()
                continue
            try:
                task_id = await schedule_moment_task(
                    npc_id=npc_id,
                    source="strategist_tool",
                    trigger_event=task_args.topic,
                    posting_goal=task_args.copy_intent or task_args.reason,
                    content_background={
                        "topic": task_args.topic,
                        "copy_intent": task_args.copy_intent,
                        "media_intent": task_args.media_intent,
                        "reason": task_args.reason,
                        "publish_timing": task_args.publish_timing,
                    },
                    publish_window_minutes=_publish_window_for_moment_task(task_args.publish_timing),
                    priority=0.7 if task_args.publish_timing == "now" else 0.55,
                    cooldown_key=f"deepseek_tool:{task_args.topic[:64]}",
                    optional_background=[item for item in [task_args.media_intent, task_args.reason] if item],
                )
                metadata["moment_task"] = {"task_id": task_id}
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name=CREATE_MOMENT_POST_TASK_TOOL_NAME,
                        payload={"scheduled": bool(task_id), "task_id": task_id, "topic": task_args.topic},
                    )
                )
            except Exception as exc:
                logger.warning("[MOMENTS] [WARN] action=create_moment_post_task_failed | error=%s", str(exc))
                metadata.setdefault("tool_results", []).append(
                    _tool_result_payload(
                        tool_call=tool_call,
                        name=CREATE_MOMENT_POST_TASK_TOOL_NAME,
                        payload={
                            "is_error": True,
                            "error_code": "CREATE_MOMENT_TASK_ERROR",
                            "recoverable": True,
                            "user_safe_summary": "朋友圈任务创建失败",
                        },
                    )
                )

    return ToolExecutionResult(used_tools=used_tools, dispatches=dispatches, metadata=metadata)


async def _search_moments_result(search_args: SearchMomentsArgs) -> dict[str, Any]:
    posts = await list_channel_feed()
    query = search_args.query.strip().lower()
    scoped = [_moment_summary(post) for post in posts if _moment_in_scope(post, search_args.scope)]
    if query:
        matches = [
            item
            for item in scoped
            if query in _moment_search_text(item)
        ]
        if matches:
            scoped = matches
    return {
        "query": search_args.query,
        "scope": search_args.scope,
        "reason": search_args.reason,
        "moments": scoped[: search_args.limit],
    }


def _moment_summary(post: Any) -> dict[str, Any]:
    image_urls = _moment_image_urls(post)
    image_prompt = _moment_payload_text(post, "image_prompt") or str(getattr(post, "image_prompt", "")).strip()
    image_prompts = _moment_payload_list(post, "image_prompts")
    if image_prompt and image_prompt not in image_prompts:
        image_prompts = [image_prompt, *image_prompts]
    image_visual_summary = _moment_image_visual_summary(post, image_prompts=image_prompts)
    display_time = str(getattr(post, "time", ""))
    time_context = str(getattr(post, "time_context", "")).strip() or format_time_context(
        getattr(post, "created_at", ""),
        display_time=display_time,
    )
    return {
        "post_id": str(getattr(post, "id", "")),
        "author": str(getattr(post, "author", "")),
        "author_npc_id": str(getattr(post, "author_npc_id", "")),
        "content": str(getattr(post, "content", ""))[:240],
        "teaser": str(getattr(post, "teaser", ""))[:120],
        "time": display_time,
        "created_at": str(getattr(post, "created_at", "")),
        "time_context": time_context,
        "content_type": str(getattr(post, "content_type", "")),
        "location_hint": str(getattr(post, "location_hint", "")),
        "event_summary": str(getattr(post, "event_summary", ""))[:160],
        "image_count": len(image_urls),
        "image_urls": image_urls[:4],
        "image_prompt": image_prompt[:240],
        "image_prompts": [item[:240] for item in image_prompts[:4]],
        "image_visual_summary": image_visual_summary[:360],
        "asset_label": str(getattr(post, "asset_label", "") or _moment_payload_text(post, "asset_label"))[:120],
        "asset_tone": str(getattr(post, "asset_tone", "") or _moment_payload_text(post, "asset_tone"))[:80],
    }


def _moment_search_text(item: dict[str, Any]) -> str:
    values = [
        item.get("content"),
        item.get("author"),
        item.get("teaser"),
        item.get("time_context"),
        item.get("event_summary"),
        item.get("location_hint"),
        item.get("image_prompt"),
        item.get("image_visual_summary"),
        item.get("asset_label"),
        item.get("asset_tone"),
        " ".join(str(value) for value in item.get("image_prompts", []) if value),
    ]
    return " ".join(str(value).lower() for value in values if value)


def _moment_payload(post: Any) -> dict[str, Any]:
    payload = getattr(post, "payload", None)
    if not isinstance(payload, dict):
        payload = getattr(post, "payload_json", None)
    return payload if isinstance(payload, dict) else {}


def _moment_payload_text(post: Any, key: str) -> str:
    return str(_moment_payload(post).get(key, "")).strip()


def _moment_payload_list(post: Any, key: str) -> list[str]:
    raw = _moment_payload(post).get(key)
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if str(item).strip()]


def _moment_image_urls(post: Any) -> list[str]:
    urls = list(getattr(post, "image_urls", []) or [])
    if not urls:
        urls = _moment_payload_list(post, "image_urls")
    image_url = str(getattr(post, "image_url", "") or _moment_payload_text(post, "image_url")).strip()
    if image_url and image_url not in urls:
        urls = [image_url, *urls]
    return [str(url).strip() for url in urls if str(url).strip()]


def _moment_image_visual_summary(post: Any, *, image_prompts: list[str]) -> str:
    explicit = (
        _moment_payload_text(post, "image_visual_summary")
        or _moment_payload_text(post, "photo_hint")
        or _moment_payload_text(post, "media_intent")
    )
    pieces = [explicit, *_moment_payload_list(post, "image_descriptions"), *image_prompts]
    return "；".join(piece for piece in pieces if piece)


def _moment_in_scope(post: Any, scope: str) -> bool:
    author_npc_id = str(getattr(post, "author_npc_id", ""))
    if scope == "user":
        return author_npc_id in {"user", "guest-local", "__user__"}
    if scope == "npc":
        return bool(author_npc_id) and author_npc_id not in {"user", "guest-local", "__user__"}
    return True


def _tool_result_payload(*, tool_call: dict[str, Any], name: str, payload: dict[str, Any]) -> dict[str, str]:
    return {
        "tool_call_id": str(tool_call.get("id") or f"call_{name}"),
        "name": name,
        "content": json.dumps(payload, ensure_ascii=False),
    }


def _publish_window_for_moment_task(publish_timing: str) -> list[int]:
    if publish_timing == "now":
        return [0, 20]
    if publish_timing == "background":
        return [60, 360]
    return [30, 180]


async def _dispatches_from_send_chat_message(npc_id: str, message_args: SendChatMessageArgs) -> tuple[list[str], list[ToolDispatch], dict[str, Any]]:
    used_tools: list[str] = []
    dispatches: list[ToolDispatch] = []
    metadata: dict[str, Any] = {"ordered_plan": True}
    delays_ms: list[int] = []
    for part in message_args.content_parts:
        before_count = len(dispatches)
        if part.type == "text":
            text = part.text.strip()
            if text:
                dispatches.append(ToolDispatch(content_type="text", text=text))
        elif part.type == "sticker":
            intent = part.sticker_intent.strip()
            executed = await execute_tool_calls(
                npc_id,
                [
                    {
                        "function": {
                            "name": "send_sticker",
                            "arguments": {
                                "sticker_name": intent or "表情包",
                                "sticker_query": intent,
                                "sticker_tone": "",
                                "caption": part.caption.strip(),
                            },
                        }
                    },
                ],
            )
            used_tools.extend(executed.used_tools)
            dispatches.extend(executed.dispatches)
            metadata.update(executed.metadata)
        elif part.type == "image":
            intent = part.image_intent.strip()
            if intent:
                executed = await execute_tool_calls(
                    npc_id,
                    [
                        {
                            "function": {
                                "name": "generate_chat_image",
                                "arguments": {
                                    "caption": part.caption.strip(),
                                    "image_prompt": intent,
                                    "image_style": "chat_intent",
                                },
                            }
                        },
                    ],
                )
                used_tools.extend(executed.used_tools)
                dispatches.extend(executed.dispatches)
                metadata.update(executed.metadata)
        elif part.type == "red_packet":
            executed = await execute_tool_calls(
                npc_id,
                [
                    {
                        "function": {
                            "name": "send_red_packet",
                            "arguments": {
                                "amount": part.amount,
                                "blessing": part.blessing.strip() or "收着",
                            },
                        }
                    },
                ],
            )
            used_tools.extend(executed.used_tools)
            dispatches.extend(executed.dispatches)
            metadata.update(executed.metadata)
        added = len(dispatches) - before_count
        if added > 0:
            delays_ms.extend([part.delay_ms] + [0] * (added - 1))
    metadata["ordered_dispatch_delays_ms"] = delays_ms
    return used_tools, dispatches, metadata



async def _has_recent_sticker_in_two_turn_window(npc_id: str) -> bool:
    """Return true when the previous completed user turn already got a sticker.

    The current user message is already stored before tool execution. Limiting
    stickers against the previous completed turn gives "at most one sticker
    across two adjacent chat rounds" without blocking a sticker from two rounds
    ago.
    """
    try:
        factory = db_core.get_session_factory()
        async with factory() as session:
            messages = (
                await session.scalars(
                    select(ConversationMessage)
                    .where(ConversationMessage.session_id == npc_id)
                    .order_by(desc(ConversationMessage.created_at), desc(ConversationMessage.id))
                    .limit(40)
                )
            ).all()
    except Exception:
        logger.warning("[STICKER] [WARN] action=rate_limit_lookup_failed | npc_id=%s", npc_id)
        return False

    seen_current_user_turn = False
    for message in messages:
        if message.sender_type == "user":
            if seen_current_user_turn:
                break
            seen_current_user_turn = True
            continue
        if not seen_current_user_turn:
            continue
        if message.sender_type == "npc" and message.content_type == "sticker":
            return True
    return False


async def _latest_shareable_post(npc_id: str) -> dict[str, str] | None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        post = await session.scalar(
            select(NpcFeedPostRecord)
            .where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID, NpcFeedPostRecord.author_npc_id == npc_id)
            .order_by(NpcFeedPostRecord.published_at.desc())
        )
        if post is None:
            return None
        author = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == (post.author_npc_id or post.npc_id)))
        return {
            "id": post.id,
            "title": f"{author.name if author else npc_id} 的动态",
            "summary": post.content,
        }


def _load_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}
