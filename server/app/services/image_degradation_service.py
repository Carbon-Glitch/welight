from __future__ import annotations

import io
import random
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter


def apply_visual_degradation(
    image_bytes: bytes,
    *,
    quality: int | None = None,
    seed: int | None = None,
) -> bytes:
    """将 AI 生成的过于完美的图片降级为真实手机拍照感。

    处理流程：
    1. 轻微高斯模糊 (radius 0.3-0.8)
    2. 降低锐度 (factor 0.65-0.88)
    3. 加噪点 (强度 3-8)
    4. 随机裁切 2-5% 边缘（模拟随手拍构图不完美）
    5. 轻微降低对比度 (factor 0.87-0.96)
    6. 轻微降低饱和度 (factor 0.90-0.98)
    7. 输出 JPEG quality 75-88
    """
    rng = random.Random(seed)

    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    original_size = img.size

    # 1. 随机裁切 2-5% 边缘
    crop_percent = rng.uniform(0.02, 0.05)
    left = int(original_size[0] * crop_percent * rng.uniform(0.0, 1.0))
    top = int(original_size[1] * crop_percent * rng.uniform(0.0, 1.0))
    right = int(original_size[0] * (1 - crop_percent * rng.uniform(0.0, 1.0)))
    bottom = int(original_size[1] * (1 - crop_percent * rng.uniform(0.0, 1.0)))
    img = img.crop((left, top, right, bottom))

    # 2. 轻微高斯模糊
    blur_radius = rng.uniform(0.3, 0.8)
    img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    # 3. 降低锐度
    sharpness_factor = rng.uniform(0.65, 0.88)
    img = ImageEnhance.Sharpness(img).enhance(sharpness_factor)

    # 4. 降低对比度
    contrast_factor = rng.uniform(0.87, 0.96)
    img = ImageEnhance.Contrast(img).enhance(contrast_factor)

    # 5. 降低饱和度
    saturation_factor = rng.uniform(0.90, 0.98)
    img = ImageEnhance.Color(img).enhance(saturation_factor)

    # 6. 加噪点
    noise_intensity = rng.randint(3, 8)
    img = _add_noise(img, noise_intensity, rng)

    # 7. 输出 JPEG
    output_quality = quality or rng.randint(75, 88)
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=output_quality, optimize=True)
    return buffer.getvalue()


def _add_noise(
    img: Image.Image,
    intensity: int,
    rng: random.Random,
) -> Image.Image:
    """添加轻微 RGB 噪点模拟手机传感器噪声。"""
    noise = Image.effect_noise(img.size, float(intensity)).convert("RGB")
    return Image.blend(img, noise, rng.uniform(0.025, 0.045))


# 视觉降级后缀，必须自动追加到每个朋友圈图片 prompt 末尾。
VISUAL_DEGRADATION_SUFFIX = (
    "构图杂乱柔和非均匀光线，像素不高，有轻微模糊和噪点，仿佛随手一拍的真实生活瞬间。"
)

# 反磨皮提示（人物类图片专用）
ANTI_SMOOTHING_SUFFIX = (
    "普通人的自然皮肤质感，脸部细节不完全清晰，肤色受环境光影响，不要磨皮，不要美颜滤镜，不要网红脸。"
)

# Prompt 前缀模板（按图片类型）
ROLE_PREFIXES: dict[str, str] = {
    "self_portrait": " selfie, close-up portrait, natural expression, holding phone at arm length, "
                     "indoor or outdoor ambient light, casual clothing, "
                     "slightly tilted angle, not studio lighting",
    "companion": " candid photo with another person, natural interaction, "
                 "unposed moment, ambient environment, soft lighting",
    "scene_establishing": " wide environmental shot, establishing view, "
                          "natural daylight or ambient indoor light, "
                          "slightly overcast or mixed lighting",
    "detail_closeup": " close-up detail shot, shallow depth of field, "
                      "natural texture and imperfections visible, "
                      "casual framing",
    "object": " everyday object, casual placement, natural shadows, "
              "slightly cluttered background, not product photography",
    "mood": " atmospheric shot, abstract or ambient, soft focus, "
            "moody lighting, grainy texture",
}


def build_full_prompt(
    base_prompt: str,
    *,
    role: str = "scene",
    include_anti_smoothing: bool = False,
) -> str:
    """根据图片角色拼接完整的图像生成 prompt。"""
    prefix = ROLE_PREFIXES.get(role, "")
    suffix = VISUAL_DEGRADATION_SUFFIX
    if include_anti_smoothing:
        suffix = ANTI_SMOOTHING_SUFFIX + suffix
    return f"{base_prompt}{prefix}。{suffix}"
