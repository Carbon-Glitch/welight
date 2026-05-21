from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.services.prompt_loader import load_prompt

MEMORY_REFRESH_INTERVAL = 10
MAX_MEMORY_ENTRIES = 10


MEMORY_REFRESH_TEMPLATE = load_prompt(
    "memory/refresh_summary.txt",
    fallback=(
        "你是 EgoSandbox 的关系记忆整理器。\n"
        "输出必须是 JSON 对象，不要添加代码块，不要解释。\n"
    ),
)


@dataclass
class MemoryDraft:
    summary: str
    user_facts: list[str]
    relationship_note: str
    impression_tags: list[str]
    updated_at: str
    refreshed_at_user_turn: int
    ta_perception: str = ""
    memory_entries: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class MemoryReflection:
    summary: str
    user_facts: list[str]
    relationship_note: str
    impression_tags: list[str]
    ta_perception: str
    memory_entry: str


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
    existing_memory_entries: list[str] | None = None,
    reflection: MemoryReflection | None = None,
) -> MemoryDraft:
    existing_entries = list(existing_memory_entries or [])
    if reflection is not None:
        new_entry = reflection.memory_entry or reflection.summary or _default_memory_entry(contact_name, relationship_stage, state, messages)
        memory_entries = _merge_memory_entries(existing_entries, new_entry)
        summary = memory_entries[-1] if memory_entries else new_entry
        return MemoryDraft(
            summary=summary,
            user_facts=reflection.user_facts or _extract_user_facts(_recent_user_texts(messages)),
            relationship_note=reflection.relationship_note or _relationship_note(contact_name, relationship_stage, state),
            impression_tags=reflection.impression_tags or _impression_tags(state),
            updated_at=datetime.now().strftime("%m-%d %H:%M"),
            refreshed_at_user_turn=user_turn_count,
            ta_perception=reflection.ta_perception,
            memory_entries=memory_entries,
        )

    user_texts = _recent_user_texts(messages)
    user_facts = _extract_user_facts(user_texts)
    relationship_note = _relationship_note(contact_name, relationship_stage, state)
    impression_tags = _impression_tags(state)
    if existing_entries:
        memory_entries = existing_entries[-MAX_MEMORY_ENTRIES:]
    else:
        memory_entries = [_default_memory_entry(contact_name, relationship_stage, state, messages, user_facts=user_facts, relationship_note=relationship_note)]
    summary = memory_entries[-1]

    return MemoryDraft(
        summary=summary,
        user_facts=user_facts,
        relationship_note=relationship_note,
        impression_tags=impression_tags,
        updated_at=datetime.now().strftime("%m-%d %H:%M"),
        refreshed_at_user_turn=user_turn_count,
        ta_perception=_fallback_ta_perception(contact_name, relationship_stage, state, user_facts),
        memory_entries=memory_entries,
    )


def empty_memory_draft() -> MemoryDraft:
    initial_memory = "刚认识时，TA 只记住了你们最表面的聊天气口，还没有形成稳定判断。"
    return MemoryDraft(
        summary=initial_memory,
        user_facts=[],
        relationship_note="再多聊几轮，系统会开始沉淀更稳定的关系记忆。",
        impression_tags=["memory_thin"],
        updated_at="",
        refreshed_at_user_turn=0,
        ta_perception="TA 还没有对你形成稳定印象。",
        memory_entries=[initial_memory],
    )


def build_memory_reflection_messages(
    *,
    contact_name: str,
    relationship_stage: str,
    state: dict[str, float],
    messages: list[dict[str, Any]],
) -> list[dict[str, str]]:
    user_texts = _recent_user_texts(messages)
    conversation_excerpt = "\n".join(
        f"{message['sender']}: {str(message.get('text', '')).strip()}" for message in messages if str(message.get("text", "")).strip()
    )
    payload = {
        "contact_name": contact_name,
        "perspective_contract": {
            "npc": contact_name,
            "user": "真实用户 / 聊天对象",
            "ta_perception": f"只能描述 {contact_name} 眼中的真实用户，不能描述 {contact_name} 自己，也不能描述真实用户眼中的 {contact_name}。",
            "memory_entry": f"只能描述 {contact_name} 会留下来的关于真实用户和本段互动的记忆。",
        },
        "relationship_stage": relationship_stage,
        "recent_user_texts": user_texts,
        "conversation_excerpt": conversation_excerpt,
    }
    return [
        {"role": "system", "content": MEMORY_REFRESH_TEMPLATE},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


def build_memory_reflection_fallback(
    *,
    contact_name: str,
    relationship_stage: str,
    state: dict[str, float],
    messages: list[dict[str, Any]],
) -> MemoryReflection:
    user_texts = _recent_user_texts(messages)
    user_facts = _extract_user_facts(user_texts)
    relationship_note = _relationship_note(contact_name, relationship_stage, state)
    impression_tags = _impression_tags(state)
    summary = _default_summary(
        contact_name,
        relationship_stage,
        state,
        messages,
        user_facts=user_facts,
        relationship_note=relationship_note,
    )
    memory_entry = _default_memory_entry(
        contact_name,
        relationship_stage,
        state,
        messages,
        user_facts=user_facts,
        relationship_note=relationship_note,
    )
    return MemoryReflection(
        summary=summary,
        user_facts=user_facts,
        relationship_note=relationship_note,
        impression_tags=impression_tags,
        ta_perception=_fallback_ta_perception(contact_name, relationship_stage, state, user_facts),
        memory_entry=memory_entry,
    )


def _extract_user_facts(user_texts: list[str]) -> list[str]:
    """从用户近期文本中提取事实引用。

    仅保留用户原话的直接引用，不做关键词→性格推断。
    语义级的用户画像由 LLM memory refresh 流程负责。
    """
    facts: list[str] = []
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


def _recent_user_texts(messages: list[dict[str, Any]]) -> list[str]:
    return [str(message.get("text", "")) for message in messages if message.get("sender") == "user" and str(message.get("text", "")).strip()]


def _default_summary(
    contact_name: str,
    relationship_stage: str,
    state: dict[str, float],
    messages: list[dict[str, Any]],
    *,
    user_facts: list[str] | None = None,
    relationship_note: str | None = None,
) -> str:
    user_facts = user_facts if user_facts is not None else _extract_user_facts(_recent_user_texts(messages))
    relationship_note = relationship_note if relationship_note is not None else _relationship_note(contact_name, relationship_stage, state)
    summary_prefix = (
        f"{contact_name} 记得你最近主要围绕这些事和 TA 互动："
        if user_facts
        else f"{contact_name} 对你的记忆还在形成中，暂时只记住了最近几轮的互动气氛："
    )
    summary_body = "；".join(user_facts[:3]) if user_facts else relationship_note
    return f"{summary_prefix}{summary_body}。"


def _default_memory_entry(
    contact_name: str,
    relationship_stage: str,
    state: dict[str, float],
    messages: list[dict[str, Any]],
    *,
    user_facts: list[str] | None = None,
    relationship_note: str | None = None,
) -> str:
    summary = _default_summary(
        contact_name,
        relationship_stage,
        state,
        messages,
        user_facts=user_facts,
        relationship_note=relationship_note,
    )
    return summary.strip()


def _relationship_note(contact_name: str, relationship_stage: str, state: dict[str, float]) -> str:
    return f"{contact_name} 当前处在 {relationship_stage}，TA 会根据最近对话继续沉淀对你的自然印象。"


def _impression_tags(state: dict[str, float]) -> list[str]:
    return ["narrative_memory"]


def _fallback_ta_perception(
    contact_name: str,
    relationship_stage: str,
    state: dict[str, float],
    user_facts: list[str],
) -> str:
    """生成 ta_perception 的 fallback，明确标注为低置信度推断。"""
    if user_facts:
        return (
            f"{contact_name} 目前对你的印象还在形成中（基于 {len(user_facts)} 条近期对话）。"
            f"关系处在 {relationship_stage}，TA 还没形成稳定判断。"
        )
    return (
        f"{contact_name} 暂时还没有对你形成清晰的印象，"
        f"关系处在 {relationship_stage} 的早期观察阶段。"
    )


def _merge_memory_entries(existing_entries: list[str], new_entry: str) -> list[str]:
    entry = new_entry.strip()
    merged = [item.strip() for item in existing_entries if item and item.strip()]
    if entry and (not merged or merged[-1] != entry):
        merged.append(entry)
    return merged[-MAX_MEMORY_ENTRIES:]
