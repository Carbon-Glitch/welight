from __future__ import annotations

from typing import Optional

from app.schemas.chat import InteractionFit, ResponseMode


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
