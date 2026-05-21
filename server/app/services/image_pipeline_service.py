from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.core.config import get_settings
from app.services.grok_client import GrokClient
from app.services.image_degradation_service import apply_visual_degradation, build_full_prompt
from app.services.r2_storage_service import r2_storage_service


grok_client = GrokClient()
logger = logging.getLogger(__name__)


def _resolve_and_upload_avatar_if_relative(avatar_url: str | None) -> str | None:
    if not avatar_url:
        return None
    
    # If already a public URL or data URL, return it directly
    if avatar_url.startswith(("http://", "https://", "data:")):
        return avatar_url
        
    # Resolve relative path relative to the web/public directory
    relative_path = avatar_url.lstrip("/")
    from pathlib import Path
    base_dir = Path(__file__).parents[3] / "web" / "public"
    local_path = base_dir / relative_path
    
    if not local_path.exists():
        logger.warning("[IMAGE] Local avatar file not found at %s", local_path)
        return None
        
    # If R2 storage is enabled, upload the file
    if r2_storage_service.enabled:
        try:
            with open(local_path, "rb") as f:
                body = f.read()
            content_type = "image/png" if local_path.suffix.lower() == ".png" else "image/jpeg"
            filename = local_path.name
            object_key = f"avatars/{filename}"
            
            logger.info("[IMAGE] Uploading local avatar to R2: %s -> %s", avatar_url, object_key)
            r2_storage_service.client.put_object(
                Bucket=r2_storage_service.settings.r2_bucket,
                Key=object_key,
                Body=body,
                ContentType=content_type,
                CacheControl="public, max-age=31536000, immutable",
            )
            public_url = f"{r2_storage_service.settings.r2_public_base_url.rstrip('/')}/{object_key}"
            logger.info("[IMAGE] Dynamic avatar public URL resolved: %s", public_url)
            return public_url
        except Exception as exc:
            logger.exception("[IMAGE] [ERROR] Failed to upload local avatar to R2: %s", exc)
            return None
    
    return None


def generate_and_store_image(*, prompt: str, key_prefix: str, image_url: str | None = None) -> dict[str, str]:
    resolved_image_url = _resolve_and_upload_avatar_if_relative(image_url) if image_url else None
    result = grok_client.generate_image(prompt=prompt, image_url=resolved_image_url)
    revised_prompt = str(result.get("image_prompt", "")).strip() or prompt

    if not r2_storage_service.enabled:
        image_url = str(result.get("image_url", "")).strip()
        return {
            "image_url": image_url,
            "image_prompt": revised_prompt,
        }

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    object_key = f"{key_prefix.strip('/')}/{timestamp}-{uuid4().hex}"
    image_url = r2_storage_service.upload_generated_image(generated=result, key=object_key)
    return {
        "image_url": image_url,
        "image_prompt": revised_prompt,
    }


async def generate_and_store_images_batch(
    *,
    images: list[dict[str, Any]],
    key_prefix: str,
    npc_avatar_url: str | None = None,
    degradation_enabled: bool = True,
) -> list[dict[str, str]]:
    """并发生成多张图片，应用视觉降级，上传存储。

    Args:
        images: 每张图的配置，每个dict需包含:
            - prompt: str 基础英文prompt
            - role: str 图片角色 (self_portrait|companion|scene_establishing|detail_closeup|object|mood)
            - aspect_ratio: str (默认 1:1)
            - resolution: str (默认 1k)
            - use_avatar_reference: bool (默认 False)
        key_prefix: R2存储路径前缀
        npc_avatar_url: NPC头像URL（人物类图片可选参考）
        degradation_enabled: 是否应用视觉降级

    Returns:
        [{image_url, image_prompt, revised_prompt}, ...] 与输入同序
    """
    settings = get_settings()
    max_images = getattr(settings, "moments_max_images_per_post", 6)
    images = images[:max_images]

    # 构建完整prompt
    prompts_for_api: list[dict[str, Any]] = []
    for img in images:
        role = str(img.get("role", "scene"))
        base_prompt = str(img.get("prompt", "")).strip()
        include_anti_smoothing = role in ("self_portrait", "companion")
        full_prompt = build_full_prompt(base_prompt, role=role, include_anti_smoothing=include_anti_smoothing)
        
        # 确定是否使用NPC头像做一致性参考
        ref_image_url = None
        if img.get("use_avatar_reference") and npc_avatar_url:
            ref_image_url = _resolve_and_upload_avatar_if_relative(npc_avatar_url)
            if ref_image_url:
                logger.info(
                    "[IMAGE] Using NPC avatar as reference | npc_avatar_url=%s | resolved=%s | role=%s",
                    npc_avatar_url,
                    ref_image_url,
                    role,
                )

        prompts_for_api.append({
            "prompt": full_prompt,
            "aspect_ratio": str(img.get("aspect_ratio", "1:1")),
            "resolution": str(img.get("resolution", "1k")),
            "image_url": ref_image_url,
        })

    # 并发生成
    generation_results = await grok_client.generate_images_batch(prompts=prompts_for_api)

    # 处理每张图：降级+上传
    async def _process_one(index: int, gen_result: dict[str, str]) -> tuple[int, dict[str, str]]:
        try:
            # 检查是否生成失败
            if gen_result.get("error") or not gen_result.get("image_url"):
                return index, {
                    "image_url": "",
                    "image_prompt": prompts_for_api[index]["prompt"],
                    "revised_prompt": "",
                    "error": str(gen_result.get("error") or "image generation returned no image_url"),
                }

            # 提取图片bytes
            image_bytes = _extract_image_bytes(gen_result)

            # 视觉降级
            if degradation_enabled:
                image_bytes = apply_visual_degradation(image_bytes)

            # 构造上传用的 generated dict
            degraded_generated = {
                "image_base64": base64.b64encode(image_bytes).decode("ascii"),
                "image_content_type": "image/jpeg",
                "image_prompt": gen_result.get("image_prompt", ""),
            }

            # 上传
            if r2_storage_service.enabled:
                timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                object_key = f"{key_prefix.strip('/')}/{timestamp}-{uuid4().hex}"
                image_url = r2_storage_service.upload_generated_image(
                    generated=degraded_generated, key=object_key
                )
            else:
                image_url = f"data:image/jpeg;base64,{degraded_generated['image_base64']}"

            return index, {
                "image_url": image_url,
                "image_prompt": prompts_for_api[index]["prompt"],
                "revised_prompt": gen_result.get("image_prompt", ""),
            }
        except Exception as exc:
            return index, {
                "image_url": "",
                "image_prompt": prompts_for_api[index]["prompt"],
                "revised_prompt": "",
                "error": str(exc),
            }

    tasks = [_process_one(i, r) for i, r in enumerate(generation_results)]
    processed_results = await asyncio.gather(*tasks, return_exceptions=True)

    output: list[dict[str, str]] = [{} for _ in images]
    for result in processed_results:
        if isinstance(result, Exception):
            continue
        index, item = result
        output[index] = item

    failures = [item for item in output if item.get("error") or not item.get("image_url")]
    for item in failures:
        logger.warning(
            "[IMAGE] [WARN] action=generate_batch_item_failed | key_prefix=%s | error=%s | prompt_hash=%s",
            key_prefix,
            str(item.get("error", "unknown"))[:240],
            _fingerprint(str(item.get("image_prompt", ""))),
        )
    if images and not any(item.get("image_url") for item in output):
        errors = "; ".join(str(item.get("error", "unknown")) for item in failures if item) or "unknown"
        raise RuntimeError(f"Image batch generation failed for all requested images: {errors}")

    return output


def _extract_image_bytes(generated: dict[str, str]) -> bytes:
    """从 generate_image 结果中提取图片二进制数据。"""
    image_base64 = str(generated.get("image_base64", "")).strip()
    if image_base64:
        return base64.b64decode(image_base64)

    image_url = str(generated.get("image_url", "")).strip()
    if image_url.startswith("data:"):
        encoded = image_url.split(",", 1)[1]
        return base64.b64decode(encoded)

    if image_url:
        from urllib import error, request
        try:
            with request.urlopen(image_url, timeout=60) as response:
                return response.read()
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Failed to download image: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Failed to download image: {exc.reason}") from exc

    raise RuntimeError("No image payload found.")


def _fingerprint(value: str) -> str:
    if not value:
        return ""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
