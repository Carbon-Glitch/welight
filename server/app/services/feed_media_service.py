from __future__ import annotations

import shutil
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.services.chat_media_service import decode_chat_image_base64, normalize_chat_image_content_type

_FEED_MEDIA_ROOT = Path(__file__).resolve().parents[2] / ".runtime_uploads" / "feed_media"
_MAX_FEED_IMAGES = 9
_POST_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")


def build_feed_media_url(post_id: str, index: int) -> str:
    _validate_feed_post_id(post_id)
    return f"/api/channel/media/{post_id}/{index}"


def cleanup_feed_images(post_id: str) -> None:
    if not _is_valid_feed_post_id(post_id):
        return
    target_dir = _FEED_MEDIA_ROOT / post_id
    if target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)


def store_feed_images(
    post_id: str,
    *,
    images: list[dict[str, str]],
) -> list[str]:
    _validate_feed_post_id(post_id)
    if len(images) > _MAX_FEED_IMAGES:
        raise ValueError(f"朋友圈最多支持 {_MAX_FEED_IMAGES} 张图片。")
    if not images:
        return []

    target_dir = _FEED_MEDIA_ROOT / post_id
    target_dir.mkdir(parents=True, exist_ok=True)
    urls: list[str] = []
    try:
        for index, item in enumerate(images):
            image_bytes = decode_chat_image_base64(
                image_base64=str(item.get("image_base64", "")),
                image_content_type=str(item.get("image_content_type", "")),
            )
            content_type = normalize_chat_image_content_type(str(item.get("image_content_type", "")))
            suffix = {
                "image/jpeg": ".jpg",
                "image/png": ".png",
                "image/webp": ".webp",
                "image/gif": ".gif",
            }[content_type]
            storage_name = f"{index:02d}_{uuid4().hex[:8]}{suffix}"
            (target_dir / storage_name).write_bytes(image_bytes)
            urls.append(build_feed_media_url(post_id, index))
    except Exception:
        cleanup_feed_images(post_id)
        raise
    return urls


def resolve_feed_media_path(post_id: str, index: int) -> tuple[Path, str] | None:
    if not _is_valid_feed_post_id(post_id):
        return None
    root = _FEED_MEDIA_ROOT.resolve()
    target_dir = (root / post_id).resolve()
    if root not in target_dir.parents:
        return None
    if not target_dir.exists():
        return None
    candidates = sorted(target_dir.iterdir())
    if index < 0 or index >= len(candidates):
        return None
    file_path = candidates[index]
    if not file_path.is_file():
        return None
    resolved_file_path = file_path.resolve()
    if root not in resolved_file_path.parents:
        return None
    suffix = file_path.suffix.lower()
    content_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(suffix, "application/octet-stream")
    return resolved_file_path, content_type


def feed_image_payloads(images: list[dict[str, str]]) -> list[dict[str, Any]]:
    return [
        {
            "image_base64": str(item.get("image_base64", "")),
            "image_content_type": str(item.get("image_content_type", "")),
        }
        for item in images
    ]


def _is_valid_feed_post_id(post_id: str) -> bool:
    return bool(_POST_ID_PATTERN.fullmatch(str(post_id).strip()))


def _validate_feed_post_id(post_id: str) -> None:
    if not _is_valid_feed_post_id(post_id):
        raise ValueError("非法动态 ID。")
