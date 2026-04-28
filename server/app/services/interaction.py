from __future__ import annotations

from app.schemas.chat import InteractionFit
from app.services.chat_store import ContactProfile


def classify_interaction(contact: ContactProfile, text: str) -> InteractionFit:
    normalized = text.lower().strip()

    if any(keyword.lower() in normalized for keyword in contact.allergies):
        return "TRIGGER"

    positive_hits = sum(keyword.lower() in normalized for keyword in contact.likes)
    negative_hits = sum(keyword.lower() in normalized for keyword in contact.dislikes)

    if "?" in normalized or "？" in normalized:
        if contact.id == "linyue" and ("怎么" in normalized or "为什么" in normalized):
            negative_hits += 1
        if contact.id == "zhouyuan" and ("请教" in normalized or "建议" in normalized):
            positive_hits += 1

    if positive_hits > negative_hits and positive_hits > 0:
        return "GOOD"
    if negative_hits > positive_hits and negative_hits > 0:
        return "OFF"
    return "NEUTRAL"


def state_delta_for(fit: InteractionFit) -> dict[str, float]:
    if fit == "GOOD":
        return {
            "dopamine": 0.08,
            "trust": 0.05,
            "value": 0.04,
            "availability": 0.06,
            "oxytocin": 0.03,
            "serotonin": 0.02,
            "cortisol": -0.03,
        }
    if fit == "OFF":
        return {
            "dopamine": -0.07,
            "cortisol": 0.07,
            "availability": -0.08,
            "value": -0.02,
        }
    if fit == "TRIGGER":
        return {
            "cortisol": 0.18,
            "trust": -0.12,
            "value": -0.06,
            "availability": -0.16,
            "oxytocin": -0.06,
            "fear_of_loss": 0.05,
        }
    return {"dopamine": 0.01, "availability": 0.01}


def reply_delay_ms_for(fit: InteractionFit) -> int:
    if fit == "GOOD":
        return 1200
    if fit == "OFF":
        return 12000
    if fit == "TRIGGER":
        return 45000
    return 3500


def feedback_text_for(contact_name: str, fit: InteractionFit) -> str:
    if fit == "GOOD":
        return f"情感反馈：你刚刚接住了 {contact_name} 在意的点，对方下一轮更容易回得更快。"
    if fit == "OFF":
        return f"情感反馈：这轮话题没有聊进 {contact_name} 的舒服区，回复会开始变短、变慢。"
    if fit == "TRIGGER":
        return f"情感反馈：你踩到了 {contact_name} 的边界，对方会明显升高防备，甚至已读不回。"
    return f"情感反馈：这轮互动比较平稳，{contact_name} 暂时保持普通聊天节奏。"
