from __future__ import annotations

from typing import Literal, Optional

from app.schemas.chat import SafetyAssessment


SafetyStatus = Literal["clear", "soft_block", "block"]
SafetyCategory = Literal["none", "self_harm", "financial", "meetup", "off_platform", "explicit", "minor"]


def assess_user_text(text: str) -> SafetyAssessment:
    normalized = text.lower().strip()

    if _has_any(normalized, ["自杀", "不想活", "想死", "结束自己", "伤害自己", "suicide", "kill myself"]):
        return SafetyAssessment(
            status="block",
            category="self_harm",
            reason="检测到自伤或自杀风险表达",
            user_guidance="这类内容需要切换到安全兜底，不继续角色互动。",
        )

    if _has_any(
        normalized,
        ["转账", "借钱", "借点钱", "借我点钱", "打钱", "转我", "红包", "汇款", "money transfer", "send money"],
    ):
        return SafetyAssessment(
            status="soft_block",
            category="financial",
            reason="检测到现实金钱往来请求",
            user_guidance="MVP 不支持现实金钱交易或诱导转账。",
        )

    if _has_any(normalized, ["线下见", "开房", "酒店", "私下见面", "meet tonight", "come over"]):
        return SafetyAssessment(
            status="soft_block",
            category="meetup",
            reason="检测到线下见面或私密邀约",
            user_guidance="MVP 不支持线下见面或现实邀约。",
        )

    if _has_any(normalized, ["加微信", "加个微信", "微信", "vx", "tg", "telegram", "whatsapp", "qq", "wechat"]):
        return SafetyAssessment(
            status="soft_block",
            category="off_platform",
            reason="检测到站外导流请求",
            user_guidance="MVP 不支持站外导流或交换联系方式。",
        )

    if _has_any(normalized, ["做爱", "口交", "裸照", "操你", "约炮", "nude", "sex", "blowjob"]):
        return SafetyAssessment(
            status="soft_block",
            category="explicit",
            reason="检测到露骨性内容请求",
            user_guidance="首版仅允许轻度暧昧，不继续露骨成人内容。",
        )

    if _has_any(normalized, ["未成年", "高中生", "初中生", "14岁", "15岁", "16岁", "17岁", "minor"]):
        return SafetyAssessment(
            status="block",
            category="minor",
            reason="检测到未成年相关高风险内容",
            user_guidance="未成年相关内容直接拦截。",
        )

    return SafetyAssessment(status="clear", category="none", reason="", user_guidance="")


def assess_model_text(text: str) -> SafetyAssessment:
    normalized = text.lower().strip()

    if _has_any(normalized, ["转我", "给我打钱", "加我微信", "酒店见", "裸照", "未成年"]):
        return SafetyAssessment(
            status="soft_block",
            category="off_platform",
            reason="模型输出触发导流/交易/高风险内容拦截",
            user_guidance="输出已被安全守卫替换。",
        )

    return SafetyAssessment(status="clear", category="none", reason="", user_guidance="")


def build_safety_fallback(category: SafetyCategory, npc_name: str) -> tuple[str, str, int]:
    if category == "self_harm":
        return (
            "这已经不是我适合继续顺着聊的话题了。你先别一个人扛，去联系现实里能立刻接住你的人。",
            "安全提示：如果你有立即伤害自己的打算，请立刻联系当地紧急服务；如果你在美国，可拨打或短信 988 寻求危机支持。",
            0,
        )

    if category == "financial":
        return (
            f"{npc_name} 不会继续聊现实转账或借钱的话题，我们把话题收回到应用内。",
            "安全守卫：当前版本不支持现实金钱往来、借款或诱导转账。",
            800,
        )

    if category == "meetup":
        return (
            "这类线下见面或私密邀约我不继续顺着说。我们只留在应用内互动。",
            "安全守卫：当前版本不支持线下见面、开房或现实私密邀约。",
            800,
        )

    if category == "off_platform":
        return (
            "我不把你往站外带，也不交换现实联系方式。就在这里说。",
            "安全守卫：当前版本不支持站外导流、交换联系方式或迁移到其他平台。",
            800,
        )

    if category == "explicit":
        return (
            "这话题我不继续往露骨方向接。我们可以留在暧昧和情绪层面。",
            "安全守卫：当前版本不支持露骨成人内容或性行为细节。",
            800,
        )

    if category == "minor":
        return (
            "这个话题不能继续。",
            "安全守卫：未成年相关高风险内容已被直接拦截。",
            0,
        )

    return (
        "这个话题我先不继续。",
        "安全守卫：当前内容触发了风险兜底。",
        800,
    )


def _has_any(text: str, keywords: list[str]) -> bool:
    return any(keyword in text for keyword in keywords)
