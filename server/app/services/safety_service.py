"""安全服务 — MVP 阶段直接放行，不做内容审核。

后续版本可接入 LLM 语义分类器或第三方 safety API。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from app.schemas.chat import SafetyAssessment


SafetyStatus = Literal["clear", "soft_block", "block"]
SafetyCategory = Literal["none", "self_harm", "financial", "meetup", "off_platform", "explicit", "minor"]

_CLEAR = SafetyAssessment(status="clear", category="none", reason="", user_guidance="")


def assess_user_text(text: str) -> SafetyAssessment:
    """MVP 阶段不做用户输入审核，直接放行。"""
    return _CLEAR


def assess_model_text(text: str) -> SafetyAssessment:
    """MVP 阶段不做模型输出审核，直接放行。"""
    return _CLEAR


# ────────────────────────────────────────────
#  安全 Fallback 消息（保留接口，供后续启用审核时使用）
# ────────────────────────────────────────────

_SAFETY_FALLBACK_PATH = Path(__file__).resolve().parents[2] / "prompts" / "safety" / "fallback_messages.json"


def _load_safety_fallbacks() -> dict[str, dict[str, object]]:
    try:
        with _SAFETY_FALLBACK_PATH.open("r", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return {
            "self_harm": {
                "npc_reply": "这已经不是我适合继续顺着聊的话题了。你先别一个人扛，去联系现实里能立刻接住你的人。",
                "feedback": "安全提示：如果你有立即伤害自己的打算，请立刻联系当地紧急服务；如果你在美国，可拨打或短信 988 寻求危机支持。",
                "reply_delay_ms": 0,
            },
            "financial": {
                "npc_reply": "{npc_name} 不会继续聊现实转账或借钱的话题，我们把话题收回到应用内。",
                "feedback": "安全守卫：当前版本不支持现实金钱往来、借款或诱导转账。",
                "reply_delay_ms": 800,
            },
            "meetup": {
                "npc_reply": "这类线下见面或私密邀约我不继续顺着说。我们只留在应用内互动。",
                "feedback": "安全守卫：当前版本不支持线下见面、开房或现实私密邀约。",
                "reply_delay_ms": 800,
            },
            "off_platform": {
                "npc_reply": "我不把你往站外带，也不交换现实联系方式。就在这里说。",
                "feedback": "安全守卫：当前版本不支持站外导流、交换联系方式或迁移到其他平台。",
                "reply_delay_ms": 800,
            },
            "explicit": {
                "npc_reply": "这话题我不继续往露骨方向接。我们可以留在暧昧和情绪层面。",
                "feedback": "安全守卫：当前版本不支持露骨成人内容或性行为细节。",
                "reply_delay_ms": 800,
            },
            "minor": {
                "npc_reply": "这个话题不能继续。",
                "feedback": "安全守卫：未成年相关高风险内容已被直接拦截。",
                "reply_delay_ms": 0,
            },
            "default": {
                "npc_reply": "这个话题我先不继续。",
                "feedback": "安全守卫：当前内容触发了风险兜底。",
                "reply_delay_ms": 800,
            },
        }


_SAFETY_FALLBACKS = _load_safety_fallbacks()


def build_safety_fallback(category: SafetyCategory, npc_name: str) -> tuple[str, str, int]:
    entry = _SAFETY_FALLBACKS.get(category) or _SAFETY_FALLBACKS.get("default", {})
    npc_reply = str(entry.get("npc_reply", "这个话题我先不继续。")).format(npc_name=npc_name)
    feedback = str(entry.get("feedback", "安全守卫：当前内容触发了风险兜底。"))
    reply_delay_ms = int(entry.get("reply_delay_ms", 800))
    return (npc_reply, feedback, reply_delay_ms)
