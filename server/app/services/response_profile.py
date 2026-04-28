from __future__ import annotations

from typing import Literal, Mapping

from app.schemas.chat import InteractionFit, ResponseProfileSnapshot


ResponseMode = Literal["NORMAL", "COLD", "BURST", "IGNORE"]
TypingPhase = Literal["reading", "thinking", "typing", "paused"]


def build_response_profile(
    *,
    state: Mapping[str, float],
    interaction_fit: InteractionFit,
    preferred_style: str,
) -> ResponseProfileSnapshot:
    mode = response_mode_for(state=state, interaction_fit=interaction_fit)

    if mode == "BURST":
        return ResponseProfileSnapshot(
            mode=mode,
            reply_delay_ms=900,
            reply_style="会更快、更长，也更容易主动追问一句。",
            length_hint="long",
            follow_up_probability=0.78,
            rationale=f"当前可接近性和正向情绪都比较高，适合沿着“{preferred_style}”的方向热络展开。",
        )

    if mode == "COLD":
        return ResponseProfileSnapshot(
            mode=mode,
            reply_delay_ms=12000 if interaction_fit == "OFF" else 9000,
            reply_style="会压缩成短句，减少情绪暴露，尽量不展开。",
            length_hint="short",
            follow_up_probability=0.12,
            rationale=f"当前状态偏防守，说明对方更想守住边界，只会保留最低限度回应。{preferred_style}",
        )

    if mode == "IGNORE":
        return ResponseProfileSnapshot(
            mode=mode,
            reply_delay_ms=45000,
            reply_style="可能延迟很久才回，甚至只丢下一句止损式回应。",
            length_hint="short",
            follow_up_probability=0.02,
            rationale="当前互动被判定为明显踩边界或高压状态，对方会优先抽离而不是继续对话。",
        )

    reply_delay_ms = 1600 if interaction_fit == "GOOD" else 3500
    follow_up_probability = 0.42 if interaction_fit == "GOOD" else 0.24
    rationale = (
        f"当前状态允许继续正常聊天，会按“{preferred_style}”的方式稳定接话。"
        if interaction_fit == "GOOD"
        else "当前关系没有明显升温或降温，维持普通聊天节奏。"
    )
    return ResponseProfileSnapshot(
        mode=mode,
        reply_delay_ms=reply_delay_ms,
        reply_style="回复节奏自然，长度中等，偶尔会顺着话题多接一句。",
        length_hint="medium",
        follow_up_probability=follow_up_probability,
        rationale=rationale,
    )


def response_mode_for(*, state: Mapping[str, float], interaction_fit: InteractionFit) -> ResponseMode:
    availability = state["availability"]
    trust = state["trust"]
    dopamine = state["dopamine"]
    cortisol = state["cortisol"]
    value = state["value"]

    if interaction_fit == "TRIGGER":
        if cortisol >= 0.45 or availability <= 0.24:
            return "IGNORE"
        return "COLD"

    if interaction_fit == "OFF":
        return "COLD"

    if interaction_fit == "GOOD":
        if availability >= 0.52 and (trust >= 0.42 or dopamine >= 0.52 or value >= 0.48):
            return "BURST"
        return "NORMAL"

    if availability <= 0.2 or cortisol >= 0.58:
        return "COLD"

    return "NORMAL"


def build_prompt_instruction(profile: ResponseProfileSnapshot) -> str:
    return (
        f"本轮回复模式：{profile.mode}。"
        f"节奏要求：{profile.reply_style}"
        f"建议延迟感：约 {round(profile.reply_delay_ms / 1000, 1)} 秒。"
        f"长度要求：{profile.length_hint}。"
        f"主动追问概率约 {profile.follow_up_probability:.0%}。"
    )


def build_typing_script(profile: ResponseProfileSnapshot, user_text: str) -> list[dict[str, int | TypingPhase]]:
    text_weight = min(700, max(180, len(user_text) * 28))

    if profile.mode == "BURST":
        return [
            {"phase": "reading", "wait_ms": 260},
            {"phase": "typing", "wait_ms": max(420, min(900, int(profile.reply_delay_ms * 0.55)))},
        ]

    if profile.mode == "COLD":
        return [
            {"phase": "reading", "wait_ms": 520},
            {"phase": "thinking", "wait_ms": max(1200, min(2600, int(profile.reply_delay_ms * 0.48)))},
            {"phase": "paused", "wait_ms": max(900, min(2400, int(profile.reply_delay_ms * 0.22)))},
            {"phase": "typing", "wait_ms": max(520, min(1100, int(profile.reply_delay_ms * 0.12)))},
        ]

    if profile.mode == "IGNORE":
        return [
            {"phase": "reading", "wait_ms": 880},
            {"phase": "paused", "wait_ms": max(1800, min(4200, int(profile.reply_delay_ms * 0.12)))},
            {"phase": "typing", "wait_ms": 420},
        ]

    return [
        {"phase": "reading", "wait_ms": max(220, min(520, int(text_weight * 0.6)))},
        {"phase": "thinking", "wait_ms": max(420, min(1200, int(profile.reply_delay_ms * 0.45)))},
        {"phase": "typing", "wait_ms": max(420, min(900, int(profile.reply_delay_ms * 0.18)))},
    ]
