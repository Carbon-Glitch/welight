from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

MEMORY_REFRESH_INTERVAL = 10


@dataclass
class MemoryDraft:
    summary: str
    user_facts: list[str]
    relationship_note: str
    impression_tags: list[str]
    updated_at: str
    refreshed_at_user_turn: int


def should_refresh_memory(user_turn_count: int, refreshed_at_user_turn: int) -> bool:
    return (
        user_turn_count > 0
        and user_turn_count % MEMORY_REFRESH_INTERVAL == 0
        and user_turn_count != refreshed_at_user_turn
    )


def build_memory_draft(
    *,
    contact_name: str,
    relationship_stage: str,
    state: dict[str, float],
    messages: list[dict[str, Any]],
    user_turn_count: int,
) -> MemoryDraft:
    user_texts = [message["text"] for message in messages if message["sender"] == "user"]
    recent_user_texts = user_texts[-6:]
    user_facts = _extract_user_facts(recent_user_texts)
    relationship_note = _relationship_note(contact_name, relationship_stage, state)
    impression_tags = _impression_tags(state)

    summary_prefix = (
        f"{contact_name} 记得你最近主要围绕这些事和 TA 互动："
        if user_facts
        else f"{contact_name} 对你的记忆还在形成中，暂时只记住了最近几轮的互动气氛："
    )
    summary_body = "；".join(user_facts[:3]) if user_facts else relationship_note
    summary = f"{summary_prefix}{summary_body}。"

    return MemoryDraft(
        summary=summary,
        user_facts=user_facts,
        relationship_note=relationship_note,
        impression_tags=impression_tags,
        updated_at=datetime.now().strftime("%m-%d %H:%M"),
        refreshed_at_user_turn=user_turn_count,
    )


def empty_memory_draft() -> MemoryDraft:
    return MemoryDraft(
        summary="中程记忆还没形成，TA 目前更多依赖短程上下文接你的话。",
        user_facts=[],
        relationship_note="再多聊几轮，系统会开始沉淀更稳定的关系记忆。",
        impression_tags=["memory_thin"],
        updated_at="",
        refreshed_at_user_turn=0,
    )


def _extract_user_facts(user_texts: list[str]) -> list[str]:
    facts: list[str] = []
    normalized_text = " ".join(user_texts)

    keyword_rules = [
        (("工作", "加班", "领导", "客户"), "你最近反复提到工作压力和加班消耗"),
        (("累", "烦", "崩", "压力"), "你这段时间情绪压力偏高，需要被接住"),
        (("建议", "请教", "复盘"), "你会在不确定时主动寻求建议和方向感"),
        (("雨", "夜", "照片", "散步"), "你会被安静、具体的情绪场景打动"),
        (("边界", "控制", "羞辱"), "你对边界和被控制感的话题非常敏感"),
    ]

    for keywords, fact in keyword_rules:
        if any(keyword in normalized_text for keyword in keywords):
            facts.append(fact)

    for text in reversed(user_texts):
        compact = text.strip()
        if not compact:
            continue
        if len(compact) > 28:
            compact = f"{compact[:28]}..."
        candidate = f"你最近直接说过：{compact}"
        if candidate not in facts:
            facts.append(candidate)
        if len(facts) >= 4:
            break

    return facts[:4]


def _relationship_note(contact_name: str, relationship_stage: str, state: dict[str, float]) -> str:
    trust = state["trust"]
    value = state["value"]
    availability = state["availability"]
    cortisol = state["cortisol"]

    if trust >= 0.62 and value >= 0.55:
        return f"{contact_name} 已经把你视作重要对象，聊天里会更在意你的反馈和离场。"
    if trust >= 0.4 or value >= 0.4:
        return f"{contact_name} 对你有持续兴趣，目前处在 {relationship_stage} 的建立期。"
    if availability < 0.28 or cortisol > 0.5:
        return f"{contact_name} 还在试探你是否安全，当前更容易因为压力而缩回去。"
    return f"{contact_name} 暂时把你放在观察位，关系仍需要更多稳定轮次来沉淀。"


def _impression_tags(state: dict[str, float]) -> list[str]:
    tags: list[str] = []
    if state["trust"] >= 0.55:
        tags.append("feels_safe")
    if state["availability"] >= 0.55:
        tags.append("wants_to_continue")
    if state["dopamine"] >= 0.55:
        tags.append("emotionally_activated")
    if state["cortisol"] >= 0.55:
        tags.append("guarded")
    if state["fear_of_loss"] >= 0.35:
        tags.append("fear_of_distance")
    if not tags:
        tags.append("still_observing")
    return tags
