from __future__ import annotations

from typing import Mapping, Optional

from app.schemas.chat import InteractionFit, ResponseMode
from app.services.chat_store import ContactProfile


IMAGE_ASSETS: dict[str, dict[str, str]] = {
    "chenpi_burst_laugh": {
        "asset_id": "chenpi_burst_laugh",
        "asset_emoji": "🤣",
        "asset_label": "笑死我了",
        "asset_tone": "chaotic",
    },
    "chenpi_support_pat": {
        "asset_id": "chenpi_support_pat",
        "asset_emoji": "🫳",
        "asset_label": "先拍一拍",
        "asset_tone": "supportive",
    },
    "linyue_soft_cloud": {
        "asset_id": "linyue_soft_cloud",
        "asset_emoji": "☁️",
        "asset_label": "轻轻接住",
        "asset_tone": "gentle",
    },
    "zhouyuan_ok_note": {
        "asset_id": "zhouyuan_ok_note",
        "asset_emoji": "📝",
        "asset_label": "收到重点",
        "asset_tone": "steady",
    },
    "tangning_stage_fire": {
        "asset_id": "tangning_stage_fire",
        "asset_emoji": "🔥",
        "asset_label": "这句够现场",
        "asset_tone": "electric",
    },
    "suhe_night_frame": {
        "asset_id": "suhe_night_frame",
        "asset_emoji": "📷",
        "asset_label": "这帧有感觉",
        "asset_tone": "moody",
    },
}


def maybe_build_image_message(
    *,
    npc_id: str,
    interaction_fit: InteractionFit,
    response_mode: ResponseMode,
) -> Optional[dict[str, str]]:
    if interaction_fit not in {"GOOD", "NEUTRAL"}:
        return None

    if npc_id == "chenpi":
        if response_mode == "BURST":
            return IMAGE_ASSETS["chenpi_burst_laugh"]
        if interaction_fit == "GOOD":
            return IMAGE_ASSETS["chenpi_support_pat"]

    if npc_id == "linyue" and response_mode in {"NORMAL", "BURST"} and interaction_fit == "GOOD":
        return IMAGE_ASSETS["linyue_soft_cloud"]

    if npc_id == "zhouyuan" and interaction_fit == "GOOD":
        return IMAGE_ASSETS["zhouyuan_ok_note"]

    if npc_id == "tangning" and response_mode == "BURST":
        return IMAGE_ASSETS["tangning_stage_fire"]

    if npc_id == "suhe" and interaction_fit == "GOOD":
        return IMAGE_ASSETS["suhe_night_frame"]

    return None


def build_generated_image_prompt(
    *,
    contact: ContactProfile,
    descriptor: Mapping[str, str],
    reply_text: str,
) -> str:
    likes = "、".join(contact.likes[:3]) if contact.likes else "自然生活细节"
    motifs = "、".join(contact.photo_motifs[:3]) if contact.photo_motifs else descriptor.get("asset_label", "日常一瞬")
    scene_tags = "、".join(contact.life_scene_tags[:2]) if contact.life_scene_tags else "真实生活场景"
    reply_excerpt = _reply_excerpt(reply_text)
    tone = descriptor.get("asset_tone", "gentle")
    label = descriptor.get("asset_label", "聊天里随手发来的一张照片")

    return (
        f"Generate a realistic candid smartphone photo that feels like a private chat image sent by an adult named "
        f"{contact.name}, who works as {contact.role}. The mood should feel {tone}, warm, lived-in, and personal. "
        f"The main visual idea is {label}. Use everyday details connected to {likes}. "
        f"Scene references: {scene_tags}. Visual motifs: {motifs}. "
        f"Match the emotional context of this chat reply: {reply_excerpt}. "
        "The image should look like a genuine phone snapshot from real life, with natural lighting, slight imperfection, "
        "no collage, no split panels, no app UI, no captions, no text overlay, and no watermark. "
        "Keep it safe for work, emotionally expressive, and clearly depict only adults."
    )


def _reply_excerpt(reply_text: str) -> str:
    cleaned = " ".join(reply_text.split())
    if not cleaned:
        return "a soft, natural continuation of the conversation"
    return cleaned[:180]
