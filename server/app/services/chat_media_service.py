from __future__ import annotations

import base64
import binascii
from pathlib import Path
from typing import Any
from uuid import uuid4


_ALLOWED_IMAGE_CONTENT_TYPES: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
_CONTENT_TYPE_BY_SUFFIX = {suffix: content_type for content_type, suffix in _ALLOWED_IMAGE_CONTENT_TYPES.items()}
_MAX_CHAT_IMAGE_BYTES = 8 * 1024 * 1024
_CHAT_MEDIA_ROOT = Path(__file__).resolve().parents[2] / ".runtime_uploads" / "chat_media"


def decode_chat_image_base64(*, image_base64: str, image_content_type: str) -> bytes:
    content_type = normalize_chat_image_content_type(image_content_type)
    try:
        image_bytes = base64.b64decode(image_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("图片数据无效，无法解析。") from exc
    if not image_bytes:
        raise ValueError("图片内容为空。")
    if len(image_bytes) > _MAX_CHAT_IMAGE_BYTES:
        raise ValueError("图片不能超过 8MB。")
    if not content_type.startswith("image/"):
        raise ValueError("仅支持图片消息。")
    return image_bytes


def normalize_chat_image_content_type(image_content_type: str) -> str:
    normalized = image_content_type.strip().lower()
    if normalized not in _ALLOWED_IMAGE_CONTENT_TYPES:
        raise ValueError("仅支持 JPEG、PNG、WEBP 或 GIF 图片。")
    return normalized


def store_chat_image(
    *,
    image_bytes: bytes,
    image_content_type: str,
    original_file_name: str = "",
) -> dict[str, Any]:
    content_type = normalize_chat_image_content_type(image_content_type)
    suffix = _ALLOWED_IMAGE_CONTENT_TYPES[content_type]
    storage_key = f"{uuid4().hex}{suffix}"
    target_path = _CHAT_MEDIA_ROOT / storage_key
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(image_bytes)
    return {
        "media_kind": "user_upload",
        "media_storage_key": storage_key,
        "media_content_type": content_type,
        "file_size_bytes": len(image_bytes),
        "original_file_name": Path(original_file_name).name[:255],
    }


def build_chat_media_url(message_id: str) -> str:
    return f"/api/chat/media/{message_id}"


def build_message_image_url(*, message_id: str, payload: dict[str, Any]) -> str:
    existing = str(payload.get("image_url", "")).strip()
    if existing:
        return existing
    if str(payload.get("media_kind", "")).strip() == "user_upload" and str(payload.get("media_storage_key", "")).strip():
        return build_chat_media_url(message_id)
    return ""


def build_message_vision_data_url(payload: dict[str, Any]) -> str:
    media_kind = str(payload.get("media_kind", "")).strip()
    if media_kind == "user_upload":
        content_type, image_bytes, _ = load_chat_image(payload)
        encoded = base64.b64encode(image_bytes).decode("ascii")
        return f"data:{content_type};base64,{encoded}"
    image_url = str(payload.get("image_url", "")).strip()
    if image_url.startswith("data:") or image_url.startswith("http://") or image_url.startswith("https://"):
        return image_url
    return ""


def load_chat_image(payload: dict[str, Any]) -> tuple[str, bytes, Path]:
    storage_key = str(payload.get("media_storage_key", "")).strip()
    if not storage_key:
        raise FileNotFoundError("图片存储键不存在。")
    target_path = _resolve_storage_path(storage_key)
    if not target_path.exists():
        raise FileNotFoundError("图片文件不存在。")
    content_type = str(payload.get("media_content_type", "")).strip().lower()
    if not content_type:
        content_type = _CONTENT_TYPE_BY_SUFFIX.get(target_path.suffix.lower(), "application/octet-stream")
    return content_type, target_path.read_bytes(), target_path


def chat_image_asset_label(payload: dict[str, Any]) -> str:
    original_name = str(payload.get("original_file_name", "")).strip()
    if not original_name:
        return "聊天图片"
    stem = Path(original_name).stem.strip()
    return stem[:48] or "聊天图片"


def _resolve_storage_path(storage_key: str) -> Path:
    candidate = (_CHAT_MEDIA_ROOT / storage_key).resolve()
    root = _CHAT_MEDIA_ROOT.resolve()
    if root not in candidate.parents and candidate != root:
        raise ValueError("非法图片路径。")
    return candidate
