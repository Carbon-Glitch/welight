from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from app.schemas.chat import AgentState, DeliveryMode, InteractionFit, ResponseMode, ResponseProfileSnapshot

if TYPE_CHECKING:
    from app.services.chat_store import ContactProfile


TypingPhase = Literal["reading", "thinking", "typing", "paused"]


@dataclass(frozen=True)
class PersonalityTuning:
    warmth_bias: float = 0.0
    guard_bias: float = 0.0
    burst_bias: float = 0.0
    delay_bias_seconds: int = 0
    silent_bias: float = 0.0
    active_hours: tuple[int, int] = (10, 23)
    recovery_guard_bonus: float = 0.0


NPC_TUNING: dict[str, PersonalityTuning] = {
    "chenpi": PersonalityTuning(
        warmth_bias=0.1,
        burst_bias=0.08,
        delay_bias_seconds=-4,
        active_hours=(19, 2),
        recovery_guard_bonus=0.03,
    ),
    "linyue": PersonalityTuning(
        guard_bias=0.08,
        delay_bias_seconds=8,
        silent_bias=0.04,
        active_hours=(20, 24),
        recovery_guard_bonus=0.08,
    ),
    "zhouyuan": PersonalityTuning(
        guard_bias=0.05,
        delay_bias_seconds=12,
        silent_bias=0.02,
        active_hours=(9, 22),
        recovery_guard_bonus=0.06,
    ),
    "tangning": PersonalityTuning(
        warmth_bias=0.02,
        guard_bias=0.04,
        burst_bias=0.03,
        delay_bias_seconds=4,
        active_hours=(22, 3),
        recovery_guard_bonus=0.04,
    ),
    "suhe": PersonalityTuning(
        guard_bias=0.06,
        delay_bias_seconds=10,
        silent_bias=0.02,
        active_hours=(21, 1),
        recovery_guard_bonus=0.05,
    ),
}


def build_reply_agent_decision(
    contact: ContactProfile,
    interaction_fit: InteractionFit,
    *,
    previous_interaction_fit: InteractionFit | None = None,
) -> ResponseProfileSnapshot:
    tuning = NPC_TUNING.get(contact.id, PersonalityTuning())
    state = contact.state
    current_hour = datetime.now().hour
    is_active_window = _is_within_active_hours(current_hour, tuning.active_hours)
    off_hours_penalty = 0.0 if is_active_window else 0.08
    time_delay_bonus = 0 if is_active_window else 12
    carryover = _carryover_guard(previous_interaction_fit, interaction_fit, tuning.recovery_guard_bonus)

    openness = (
        state.availability * 0.38
        + state.trust * 0.24
        + state.value * 0.16
        + state.dopamine * 0.14
        + state.oxytocin * 0.08
        + tuning.warmth_bias
        - off_hours_penalty
        - carryover["openness_penalty"]
    )
    caution = (
        state.cortisol * 0.42
        + max(0.0, 0.45 - state.availability) * 0.32
        + max(0.0, 0.38 - state.trust) * 0.18
        + tuning.guard_bias
        + off_hours_penalty
        + carryover["guard_bonus"]
    )

    if interaction_fit == "GOOD":
        openness += 0.16 + tuning.burst_bias
        caution -= 0.1
    elif interaction_fit == "OFF":
        openness -= 0.08
        caution += 0.12
    elif interaction_fit == "TRIGGER":
        openness -= 0.22
        caution += 0.24 + tuning.silent_bias

    if interaction_fit == "TRIGGER" and (
        caution >= 0.7 or state.availability <= 0.14 or state.trust <= 0.12 + tuning.silent_bias
    ):
        return ResponseProfileSnapshot(
            agent_state="WITHDRAWN",
            mode="IGNORE",
            delivery_mode="silent",
            reply_delay_ms=max(75000, (82 + tuning.delay_bias_seconds + time_delay_bonus) * 1000),
            reply_style="明显抽离这轮对话，可能完全不回，也可能过很久才留下一句边界式回应。",
            length_hint="short",
            follow_up_probability=0.01,
            rationale=(
                f"{contact.name} 的防御已经被明显拉高，这轮更像是在收回情绪和注意力。"
                f"人物基调仍保持“{contact.preferred_style}”，但会优先退出而不是继续接话。"
            ),
        )

    if interaction_fit == "TRIGGER":
        return ResponseProfileSnapshot(
            agent_state="WITHDRAWN",
            mode="IGNORE",
            delivery_mode="delayed",
            reply_delay_ms=max(60000, (70 + tuning.delay_bias_seconds + time_delay_bonus) * 1000),
            reply_style="不会立刻回复，通常会隔很久才给一句止损式短回应。",
            length_hint="short",
            follow_up_probability=0.02,
            rationale=(
                f"{contact.name} 觉得边界被碰了，会先退开，等情绪下去后再决定要不要回。"
                f"{_time_window_note(contact.name, is_active_window)}"
            ),
        )

    if interaction_fit == "OFF" or caution >= 0.6:
        delay_seconds = 18 if contact.id == "chenpi" else 24
        delay_seconds = max(delay_seconds, 18 + tuning.delay_bias_seconds + time_delay_bonus)
        return ResponseProfileSnapshot(
            agent_state="GUARDED",
            mode="COLD",
            delivery_mode="delayed",
            reply_delay_ms=delay_seconds * 1000,
            reply_style="会明显收短回复，也更像真人那样先晾一下，再决定要不要接这句。",
            length_hint="short",
            follow_up_probability=0.1,
            rationale=(
                f"{contact.name} 这轮没有被真正带进去，更倾向于保留边界和聊天体力。"
                f"{_carryover_note(previous_interaction_fit)}{_time_window_note(contact.name, is_active_window)}"
            ),
        )

    if interaction_fit == "GOOD" and openness >= 0.56 and caution <= 0.42:
        return ResponseProfileSnapshot(
            agent_state="ENGAGED",
            mode="BURST",
            delivery_mode="immediate",
            reply_delay_ms=max(700, (900 + tuning.delay_bias_seconds * 80)),
            reply_style="兴趣被带起来了，像真人聊天一样容易连续发两到三条，把情绪和追问一起抛出来。",
            length_hint="long",
            follow_up_probability=0.78,
            rationale=(
                f"{contact.name} 这轮被聊进去了，既契合 ta 的性格偏好，也命中了当前更愿意靠近的状态。"
                f"{_time_window_note(contact.name, is_active_window)}"
            ),
        )

    delivery_mode: DeliveryMode = "immediate" if is_active_window or interaction_fit == "GOOD" else "delayed"
    reply_delay_ms = 1600 if interaction_fit == "GOOD" else 3500
    if delivery_mode == "delayed":
        reply_delay_ms = max(9000, reply_delay_ms + (time_delay_bonus + max(0, tuning.delay_bias_seconds)) * 1000)

    return ResponseProfileSnapshot(
        agent_state="OPEN",
        mode="NORMAL",
        delivery_mode=delivery_mode,
        reply_delay_ms=reply_delay_ms,
        reply_style="维持自然聊天节奏，通常会正常接一句，偶尔再顺手补一句。",
        length_hint="medium",
        follow_up_probability=0.42 if interaction_fit == "GOOD" else 0.24,
        rationale=(
            f"{contact.name} 目前处在可继续聊天但还没完全上头的状态，会按“{contact.preferred_style}”来接话。"
            f"{_carryover_note(previous_interaction_fit)}{_time_window_note(contact.name, is_active_window)}"
        ),
    )


def build_prompt_instruction(profile: ResponseProfileSnapshot) -> str:
    burst_hint = (
        "如果情绪被明显带动，可以像即时聊天一样连续发 2 到 3 条消息，消息之间空一行分隔。"
        if profile.mode == "BURST"
        else "默认只发 1 条消息，除非非常自然地想再补一句。"
    )
    return (
        f"当前 agent 状态：{profile.agent_state}。"
        f"本轮回复模式：{profile.mode}。"
        f"投递策略：{profile.delivery_mode}。"
        f"节奏要求：{profile.reply_style}"
        f"建议延迟感：约 {round(profile.reply_delay_ms / 1000, 1)} 秒。"
        f"长度要求：{profile.length_hint}。"
        f"主动追问概率约 {profile.follow_up_probability:.0%}。"
        f"{burst_hint}"
    )


def build_typing_script(profile: ResponseProfileSnapshot, user_text: str) -> list[dict[str, int | TypingPhase]]:
    if profile.delivery_mode != "immediate":
        return []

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


def _is_within_active_hours(current_hour: int, active_hours: tuple[int, int]) -> bool:
    start, end = active_hours
    if start < end:
        return start <= current_hour < end
    return current_hour >= start or current_hour < end


def _carryover_guard(
    previous_interaction_fit: InteractionFit | None, current_interaction_fit: InteractionFit, recovery_guard_bonus: float
) -> dict[str, float]:
    if previous_interaction_fit == "TRIGGER" and current_interaction_fit != "GOOD":
        return {"guard_bonus": 0.11 + recovery_guard_bonus, "openness_penalty": 0.07}
    if previous_interaction_fit == "OFF" and current_interaction_fit == "NEUTRAL":
        return {"guard_bonus": 0.05 + recovery_guard_bonus * 0.5, "openness_penalty": 0.03}
    if previous_interaction_fit == "GOOD" and current_interaction_fit == "GOOD":
        return {"guard_bonus": -0.03, "openness_penalty": -0.04}
    return {"guard_bonus": 0.0, "openness_penalty": 0.0}


def _carryover_note(previous_interaction_fit: InteractionFit | None) -> str:
    if previous_interaction_fit == "TRIGGER":
        return " 上一轮的刺还没完全退掉，所以这次即使没继续踩线，也会先防一手。"
    if previous_interaction_fit == "OFF":
        return " 上一轮聊得不算顺，这轮会先观察你是不是重新找回频道。"
    if previous_interaction_fit == "GOOD":
        return " 上一轮留下的好感还在，所以这轮更容易接得顺。"
    return ""


def _time_window_note(contact_name: str, is_active_window: bool) -> str:
    if is_active_window:
        return f" 这也刚好落在 {contact_name} 更愿意聊天的时段。"
    return f" 但这会儿不算 {contact_name} 的高活跃时段，所以回复意愿和速度都会更保守。"
