from __future__ import annotations

from typing import Any, Iterable

from app.schemas.chat import ChatMessage
from app.services.chat_media_service import build_message_vision_data_url
from app.services.time_context import format_time_context


_SUPPORTED_CONTENT_TYPES = {"text", "image", "sticker", "red_packet", "contact_card", "shared_post"}
_MAX_HISTORY_TURNS = 25
_MAX_HISTORY_MESSAGES = _MAX_HISTORY_TURNS * 2
_MAX_HISTORY_IMAGE_MESSAGES = 2


def build_turn_messages(
    messages: Iterable[ChatMessage],
    *,
    fallback_user_text: str,
) -> tuple[list[dict[str, Any]], str | list[dict[str, Any]]]:
    visible_messages = [
        message
        for message in list(messages)
        if message.visible_to_npc and message.sender != "system" and message.content_type in _SUPPORTED_CONTENT_TYPES
    ]
    current_turn_messages = _extract_current_user_turn(visible_messages)
    history_messages = visible_messages[:-len(current_turn_messages)] if current_turn_messages else visible_messages
    return (
        _build_history_messages(history_messages[-_MAX_HISTORY_MESSAGES:]),
        _build_current_user_content(current_turn_messages, fallback_user_text=fallback_user_text),
    )


def summarize_message_for_text_context(message: ChatMessage) -> str:
    if message.content_type == "text":
        return message.text.strip()
    if message.content_type == "image":
        details = message.text.strip() or message.asset_label or "图片消息"
        return f"[图片] {details}"
    if message.content_type == "sticker":
        details = str((message.payload or {}).get("sticker_name") or message.asset_label or "表情包").strip()
        return f"[贴纸] {details}"
    if message.content_type == "red_packet":
        details = str((message.payload or {}).get("blessing") or "发来一个红包").strip()
        return f"[红包] {details}"
    if message.content_type == "contact_card":
        details = str((message.payload or {}).get("contact_name") or "分享了一张名片").strip()
        return f"[名片] {details}"
    if message.content_type == "shared_post":
        details = str((message.payload or {}).get("title") or message.asset_label or "分享了一条动态").strip()
        return f"[分享动态] {details}"
    return (message.text or "").strip()


def flatten_message_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return str(content or "")
    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        item_type = str(item.get("type", "")).strip()
        if item_type == "text":
            text = str(item.get("text", "")).strip()
            if text:
                parts.append(text)
        elif item_type == "image_url":
            parts.append("[图片]")
    return "\n".join(part for part in parts if part).strip()


def _extract_current_user_turn(messages: list[ChatMessage]) -> list[ChatMessage]:
    current: list[ChatMessage] = []
    for message in reversed(messages):
        if message.sender == "npc":
            break
        if message.sender == "user":
            current.append(message)
    current.reverse()
    return current


def _build_history_messages(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    user_image_indexes = [
        index
        for index, message in enumerate(messages)
        if message.sender == "user" and message.content_type == "image"
    ]
    image_indexes_to_expand = set(user_image_indexes[-_MAX_HISTORY_IMAGE_MESSAGES:])
    history: list[dict[str, Any]] = []
    for index, message in enumerate(messages):
        role = "user" if message.sender == "user" else "assistant"
        content: Any
        if message.sender == "user" and message.content_type == "image" and index in image_indexes_to_expand:
            multimodal_content = _build_image_message_content(message, prefix_text=_message_time_prefix(message))
            content = multimodal_content if multimodal_content is not None else _with_message_time(message, summarize_message_for_text_context(message))
        elif message.content_type == "text":
            content = _with_message_time(message, message.text)
        else:
            content = _with_message_time(message, summarize_message_for_text_context(message))
        history.append({"role": role, "content": content})
    return history


def _build_current_user_content(messages: list[ChatMessage], *, fallback_user_text: str) -> str | list[dict[str, Any]]:
    if not messages:
        return fallback_user_text
    if not any(message.content_type == "image" for message in messages):
        text_rows = [
            _with_message_time(message, message.text)
            for message in messages
            if message.content_type == "text" and message.text.strip()
        ]
        return "\n".join(text_rows) or fallback_user_text

    blocks: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": "聊天对象刚发来了新消息。请认真查看其中的图片内容，再结合完整上下文，用自然的微信聊天语气回复。",
        }
    ]
    for message in messages:
        if message.content_type == "text":
            text = _with_message_time(message, message.text)
            if text:
                blocks.append({"type": "text", "text": text})
            continue
        if message.content_type == "image":
            multimodal_content = _build_image_message_content(
                message,
                prefix_text=_message_time_prefix(message, fallback="这是一张聊天对象刚发来的图片。"),
            )
            if multimodal_content is None:
                blocks.append({"type": "text", "text": _with_message_time(message, summarize_message_for_text_context(message))})
                continue
            blocks.extend(multimodal_content)
            continue
        blocks.append({"type": "text", "text": _with_message_time(message, summarize_message_for_text_context(message))})
    return blocks


def _build_image_message_content(message: ChatMessage, *, prefix_text: str) -> list[dict[str, Any]] | None:
    payload = dict(message.payload or {})
    vision_url = build_message_vision_data_url(payload)
    if not vision_url:
        return None
    blocks: list[dict[str, Any]] = []
    details: list[str] = []
    if prefix_text:
        details.append(prefix_text)
    caption = message.text.strip()
    if caption:
        details.append(f"配文：{caption}")
    elif message.asset_label:
        details.append(f"备注：{message.asset_label}")
    if details:
        blocks.append({"type": "text", "text": " ".join(details)})
    blocks.append({"type": "image_url", "image_url": {"url": vision_url}})
    return blocks


def _message_time_prefix(message: ChatMessage, *, fallback: str = "") -> str:
    context = format_time_context(message.created_at, display_time=message.time)
    if not context:
        return fallback
    prefix = f"【消息时间：{context}】"
    return f"{prefix} {fallback.strip()}" if fallback.strip() else prefix


def _with_message_time(message: ChatMessage, content: str) -> str:
    text = content.strip()
    prefix = _message_time_prefix(message)
    if not prefix:
        return text
    return f"{prefix}\n{text}" if text else prefix
