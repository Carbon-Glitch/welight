from __future__ import annotations

import re
from typing import Any, AsyncIterator, Optional

from fastapi import HTTPException

from app.schemas.chat import (
    ChatSessionResponse,
    InteractionFit,
    ReferralUnlockResponse,
    ResponseMode,
    ResponseProfileSnapshot,
    SafetyAssessment,
    SendMessageResponse,
)
from app.services.asset_service import build_generated_image_prompt, maybe_build_image_message
from app.services.chat_store import (
    ContactProfile,
    aappend_message,
    aapply_state,
    acancel_pending_proactive_messages,
    acount_user_messages,
    adeliver_due_proactive_message,
    aget_contact_profile,
    aget_contacts,
    aget_memory_snapshot,
    aget_session,
    alist_message_records,
    aschedule_proactive_message,
    aunlock_contact_from_referral,
    get_last_interaction_fit,
    save_memory_draft,
    set_last_interaction_fit,
)
from app.services.grok_client import GrokClient
from app.services.image_pipeline_service import generate_and_store_image
from app.services.interaction import classify_interaction, feedback_text_for, state_delta_for
from app.services.memory_service import build_memory_draft, should_refresh_memory
from app.services.response_profile import build_prompt_instruction, build_response_profile, build_typing_script
from app.services.safety_service import assess_model_text, assess_user_text, build_safety_fallback

grok_client = GrokClient()


async def list_contacts():
    return await aget_contacts()


async def read_session(npc_id: str) -> ChatSessionResponse:
    await _deliver_due_proactive_if_needed(npc_id)
    session = await aget_session(npc_id, mark_read=True)
    if not session:
        raise HTTPException(status_code=404, detail="NPC session not found.")
    contact = await aget_contact_profile(npc_id)
    if not contact:
        raise HTTPException(status_code=404, detail="NPC session not found.")

    current_fit = get_last_interaction_fit(npc_id)  # type: ignore[arg-type]
    profile = build_response_profile(
        contact=contact,
        interaction_fit=current_fit,
        previous_interaction_fit=None,
    )
    return session.model_copy(update={"response_profile": profile})


async def send_message(npc_id: str, text: str) -> SendMessageResponse:
    prepared = await _prepare_turn(npc_id, text)
    if isinstance(prepared, SendMessageResponse):
        return prepared

    history, interaction_fit, refreshed_contact, response_profile = prepared
    reply_text, source = await _generate_reply(refreshed_contact, text, interaction_fit, history, response_profile)
    return await _finalize_turn(
        npc_id=npc_id,
        contact=refreshed_contact,
        interaction_fit=interaction_fit,
        response_profile=response_profile,
        reply_text=reply_text,
        source=source,
    )


async def stream_message_events(npc_id: str, text: str) -> AsyncIterator[dict[str, Any]]:
    prepared = await _prepare_turn(npc_id, text)
    if isinstance(prepared, SendMessageResponse):
        yield {"event": "final", "data": prepared.model_dump(mode="json")}
        return

    history, interaction_fit, refreshed_contact, response_profile = prepared
    for step in build_typing_script(response_profile, text):
        yield {"event": "typing", "data": step}

    yield {
        "event": "reply_start",
        "data": {
            "interaction_fit": interaction_fit,
            "agent_state": response_profile.agent_state,
            "response_mode": response_profile.mode,
            "delivery_mode": response_profile.delivery_mode,
            "reply_delay_ms": response_profile.reply_delay_ms,
            "safety": _clear_safety_assessment().model_dump(mode="json"),
            "source": "grok" if grok_client.enabled else "fallback",
        },
    }

    if response_profile.delivery_mode != "immediate":
        reply_text, source = await _generate_reply(refreshed_contact, text, interaction_fit, history, response_profile)
        final_result = await _finalize_turn(
            npc_id=npc_id,
            contact=refreshed_contact,
            interaction_fit=interaction_fit,
            response_profile=response_profile,
            reply_text=reply_text,
            source=source,
        )
        yield {"event": "final", "data": final_result.model_dump(mode="json")}
        return

    reply_fragments: list[str] = []
    source = "fallback"

    try:
        system_prompt = await _build_system_prompt(refreshed_contact, interaction_fit, response_profile)
        for delta in grok_client.generate_reply_stream(
            system_prompt=system_prompt,
            history=history,
            user_message=text,
            npc_name=refreshed_contact.name,
        ):
            reply_fragments.append(delta)
            source = "grok"
            yield {"event": "reply_delta", "data": {"delta": delta}}
    except RuntimeError:
        fallback_text = _fallback_reply(refreshed_contact, interaction_fit, text)
        reply_fragments = [fallback_text]
        yield {"event": "reply_delta", "data": {"delta": fallback_text}}

    final_result = await _finalize_turn(
        npc_id=npc_id,
        contact=refreshed_contact,
        interaction_fit=interaction_fit,
        response_profile=response_profile,
        reply_text="".join(reply_fragments).strip(),
        source=source,
    )
    yield {"event": "final", "data": final_result.model_dump(mode="json")}


async def claim_referral(npc_id: str) -> ReferralUnlockResponse:
    contact = await aget_contact_profile(npc_id)
    if not contact:
        raise HTTPException(status_code=404, detail="NPC session not found.")

    result = await aunlock_contact_from_referral(npc_id)
    if not result:
        raise HTTPException(status_code=409, detail="Referral is not available.")

    unlocked_contact, unlocked_now, welcome_message = result
    return ReferralUnlockResponse(
        session=await read_session(npc_id),
        contact=unlocked_contact,
        unlocked_now=unlocked_now,
        redirect_to=f"/chat/{unlocked_contact.id}",
        welcome_message=welcome_message,
    )


async def _prepare_turn(
    npc_id: str, text: str
) -> SendMessageResponse | tuple[list[dict[str, str]], InteractionFit, ContactProfile, ResponseProfileSnapshot]:
    contact = await aget_contact_profile(npc_id)
    if not contact:
        raise HTTPException(status_code=404, detail="NPC session not found.")

    history = await _build_history(npc_id)
    await aappend_message(npc_id, "user", text)
    input_safety = assess_user_text(text)
    if input_safety.status != "clear":
        return await _build_safety_response(npc_id, contact, input_safety)

    previous_interaction_fit = get_last_interaction_fit(npc_id)  # type: ignore[arg-type]
    interaction_fit = classify_interaction(contact, text)
    delta = state_delta_for(interaction_fit)
    await aapply_state(npc_id, delta)
    set_last_interaction_fit(npc_id, interaction_fit)
    refreshed_contact = await aget_contact_profile(npc_id)
    if not refreshed_contact:
        raise HTTPException(status_code=404, detail="NPC session not found.")

    response_profile = build_response_profile(
        contact=refreshed_contact,
        interaction_fit=interaction_fit,
        previous_interaction_fit=previous_interaction_fit,
    )
    return history, interaction_fit, refreshed_contact, response_profile


async def _finalize_turn(
    *,
    npc_id: str,
    contact: ContactProfile,
    interaction_fit: InteractionFit,
    response_profile: ResponseProfileSnapshot,
    reply_text: str,
    source: str,
) -> SendMessageResponse:
    output_safety = assess_model_text(reply_text)
    if output_safety.status != "clear":
        safe_reply, feedback_text, safe_delay = build_safety_fallback(output_safety.category, contact.name)
        await aappend_message(npc_id, "npc", safe_reply)
        await acancel_pending_proactive_messages(npc_id)
        set_last_interaction_fit(npc_id, "NEUTRAL")
        return SendMessageResponse(
            session=await read_session(npc_id),
            interaction_fit="NEUTRAL",
            response_mode="NORMAL",
            source="fallback",
            reply_delay_ms=safe_delay,
            feedback_text=feedback_text,
            safety=output_safety,
        )

    delivery_mode = response_profile.delivery_mode
    reply_messages = _materialize_reply_messages(reply_text, response_profile.mode)

    if delivery_mode == "silent":
        await acancel_pending_proactive_messages(npc_id)
        await _refresh_memory_if_needed(npc_id)
        return SendMessageResponse(
            session=await read_session(npc_id),
            interaction_fit=interaction_fit,
            response_mode=response_profile.mode,
            source=source,  # type: ignore[arg-type]
            reply_delay_ms=response_profile.reply_delay_ms,
            feedback_text=feedback_text_for(contact.name, interaction_fit),
            safety=_clear_safety_assessment(),
        )

    if delivery_mode == "delayed":
        delayed_text = reply_messages[0] if reply_messages else reply_text.strip()
        delay_seconds = max(1, round(response_profile.reply_delay_ms / 1000))
        await aschedule_proactive_message(
            npc_id=npc_id,
            text=delayed_text,
            delay_seconds=delay_seconds,
            trigger=interaction_fit,
        )
        await _refresh_memory_if_needed(npc_id)
        return SendMessageResponse(
            session=await read_session(npc_id),
            interaction_fit=interaction_fit,
            response_mode=response_profile.mode,
            source=source,  # type: ignore[arg-type]
            reply_delay_ms=delay_seconds * 1000,
            feedback_text=_delayed_feedback_text(contact.name, response_profile.mode, interaction_fit),
            safety=_clear_safety_assessment(),
        )

    for reply_message in reply_messages:
        await aappend_message(npc_id, "npc", reply_message)
    image_message = await _build_image_message_payload(
        contact=contact,
        npc_id=contact.id,
        interaction_fit=interaction_fit,
        response_mode=response_profile.mode,
        reply_text=reply_text,
    )
    if image_message:
        await aappend_message(
            npc_id,
            "npc",
            "",
            content_type="image",
            asset_id=image_message["asset_id"],
            asset_emoji=image_message["asset_emoji"],
            asset_label=image_message["asset_label"],
            asset_tone=image_message["asset_tone"],
            image_url=image_message.get("image_url", ""),
            image_prompt=image_message.get("image_prompt", ""),
        )
    feedback_text = feedback_text_for(contact.name, interaction_fit)
    await _refresh_memory_if_needed(npc_id)
    await _update_proactive_schedule(npc_id, contact, interaction_fit, response_profile.mode)

    return SendMessageResponse(
        session=await read_session(npc_id),
        interaction_fit=interaction_fit,
        response_mode=response_profile.mode,
        source=source,  # type: ignore[arg-type]
        reply_delay_ms=response_profile.reply_delay_ms,
        feedback_text=feedback_text,
        safety=_clear_safety_assessment(),
    )


async def _generate_reply(
    contact: ContactProfile,
    user_text: str,
    interaction_fit: InteractionFit,
    history: list[dict[str, str]],
    response_profile: ResponseProfileSnapshot,
) -> tuple[str, str]:
    system_prompt = await _build_system_prompt(contact, interaction_fit, response_profile)
    try:
        return grok_client.generate_reply(
            system_prompt=system_prompt,
            history=history,
            user_message=user_text,
            npc_name=contact.name,
        )
    except RuntimeError:
        return _fallback_reply(contact, interaction_fit, user_text), "fallback"


async def _build_history(npc_id: str) -> list[dict[str, str]]:
    session = await aget_session(npc_id, mark_read=False)
    if not session:
        return []
    history: list[dict[str, str]] = []
    for message in session.messages[-8:]:
        if message.sender == "system" or message.content_type != "text":
            continue
        role = "assistant" if message.sender == "npc" else "user"
        history.append({"role": role, "content": message.text})
    return history


async def _build_system_prompt(
    contact: ContactProfile, interaction_fit: InteractionFit, response_profile: ResponseProfileSnapshot
) -> str:
    memory = await aget_memory_snapshot(contact.id)
    memory_line = _memory_snapshot_line(memory)
    return (
        f"{contact.system_prompt}\n"
        f"你偏好的聊天方式：{contact.preferred_style}\n"
        f"当前关系阶段：{contact.relationship_stage}\n"
        f"当前状态：{_state_snapshot_line(contact)}\n"
        f"中程记忆：{memory_line}\n"
        f"本轮互动结果：{interaction_fit}。\n"
        f"{build_prompt_instruction(response_profile)}\n"
        "请像真人在即时聊天软件里说话。"
        "不要解释系统规则，不要输出 JSON，不要加编号。"
        "如果想连发多条消息，请直接用空一行分隔。"
    )


def _state_snapshot_line(contact: ContactProfile) -> str:
    state = contact.state
    return (
        f"Trust={state.trust:.2f}, Value={state.value:.2f}, Availability={state.availability:.2f}, "
        f"Dopamine={state.dopamine:.2f}, Cortisol={state.cortisol:.2f}, Oxytocin={state.oxytocin:.2f}, "
        f"Serotonin={state.serotonin:.2f}, FearOfLoss={state.fear_of_loss:.2f}"
    )


def _memory_snapshot_line(memory) -> str:
    if not memory.summary:
        return "暂无稳定记忆摘要。"
    fact_line = "；".join(memory.user_facts[:2]) if memory.user_facts else "暂无关键事实"
    return f"{memory.summary} 关键点：{fact_line}"


async def _build_image_message_payload(
    *,
    contact: ContactProfile,
    npc_id: str,
    interaction_fit: InteractionFit,
    response_mode: ResponseMode,
    reply_text: str,
) -> Optional[dict[str, str]]:
    descriptor = maybe_build_image_message(
        npc_id=npc_id,
        interaction_fit=interaction_fit,
        response_mode=response_mode,
    )
    if not descriptor:
        return None

    payload = dict(descriptor)
    prompt = build_generated_image_prompt(contact=contact, descriptor=descriptor, reply_text=reply_text)
    payload["image_prompt"] = prompt

    try:
        image_result = generate_and_store_image(prompt=prompt, key_prefix=f"chat-images/{npc_id}")
    except RuntimeError:
        return payload

    image_url = image_result.get("image_url", "").strip()
    if image_url:
        payload["image_url"] = image_url
    revised_prompt = image_result.get("image_prompt", "").strip()
    if revised_prompt:
        payload["image_prompt"] = revised_prompt
    return payload


async def _refresh_memory_if_needed(npc_id: str) -> None:
    contact = await aget_contact_profile(npc_id)
    if not contact:
        return

    user_turn_count = await acount_user_messages(npc_id)
    memory = await aget_memory_snapshot(npc_id)
    refreshed_at_user_turn = user_turn_count - memory.turns_since_refresh
    if not should_refresh_memory(user_turn_count, refreshed_at_user_turn):
        return

    messages = await alist_message_records(npc_id)
    draft = build_memory_draft(
        contact_name=contact.name,
        relationship_stage=contact.relationship_stage,
        state=_state_dict(contact),
        messages=messages,
        user_turn_count=user_turn_count,
    )
    save_memory_draft(npc_id, draft)


async def _update_proactive_schedule(
    npc_id: str,
    contact: ContactProfile,
    interaction_fit: InteractionFit,
    response_mode: str,
) -> None:
    if interaction_fit in {"OFF", "TRIGGER"} or response_mode in {"COLD", "IGNORE"}:
        await acancel_pending_proactive_messages(npc_id)
        return

    plan = _build_proactive_plan(contact, interaction_fit, response_mode)
    if not plan:
        await acancel_pending_proactive_messages(npc_id)
        return

    await aschedule_proactive_message(
        npc_id=npc_id,
        text=plan["text"],
        delay_seconds=plan["delay_seconds"],
        trigger=interaction_fit,
    )


def _build_proactive_plan(
    contact: ContactProfile,
    interaction_fit: InteractionFit,
    response_mode: str,
) -> Optional[dict[str, Any]]:
    state = contact.state
    if state.availability < 0.28 and state.trust < 0.32:
        return None

    if interaction_fit == "GOOD" and response_mode == "BURST":
        if contact.id == "chenpi":
            return {"delay_seconds": 18, "text": "我刚又想起你刚那句了。你今天到底是被哪一步整破防的？"}
        if contact.id == "linyue":
            return {"delay_seconds": 28, "text": "刚刚那段我其实记住了。你现在有比刚才好一点吗？"}
        if contact.id == "zhouyuan":
            return {"delay_seconds": 36, "text": "刚才那事你别只停在情绪上。晚点我可以陪你过一遍重点。"}
        if contact.id == "tangning":
            return {"delay_seconds": 22, "text": "你刚才那句不像客套。我想听你再说细一点。"}
        return {"delay_seconds": 26, "text": "我后来又回想了一下你刚才说的那句。你要是还在，我们继续。"}

    if response_mode == "NORMAL" and (state.trust >= 0.45 or state.value >= 0.42):
        if contact.id == "chenpi":
            return {"delay_seconds": 42, "text": "行，我先不吵你。你要是晚点还想吐槽，就回来敲我。"}
        if contact.id == "linyue":
            return {"delay_seconds": 54, "text": "我先把话放这儿。你如果想继续说近况，我会在。"}
        if contact.id == "zhouyuan":
            return {"delay_seconds": 60, "text": "等你理清一点再来找我。别急着把自己逼太紧。"}
        return {"delay_seconds": 48, "text": "我先不追着问，但这话题我还记着。你想继续的时候再来。"}

    return None


def _state_dict(contact: ContactProfile) -> dict[str, float]:
    return {
        "trust": contact.state.trust,
        "value": contact.state.value,
        "availability": contact.state.availability,
        "dopamine": contact.state.dopamine,
        "cortisol": contact.state.cortisol,
        "oxytocin": contact.state.oxytocin,
        "serotonin": contact.state.serotonin,
        "fear_of_loss": contact.state.fear_of_loss,
    }


async def _deliver_due_proactive_if_needed(npc_id: str) -> None:
    if not await aget_contact_profile(npc_id):
        return
    await adeliver_due_proactive_message(npc_id)


async def _build_safety_response(npc_id: str, contact: ContactProfile, safety: SafetyAssessment) -> SendMessageResponse:
    reply_text, feedback_text, reply_delay_ms = build_safety_fallback(safety.category, contact.name)
    await aappend_message(npc_id, "npc", reply_text)
    await acancel_pending_proactive_messages(npc_id)
    set_last_interaction_fit(npc_id, "NEUTRAL")
    return SendMessageResponse(
        session=await read_session(npc_id),
        interaction_fit="NEUTRAL",
        response_mode="NORMAL",
        source="fallback",
        reply_delay_ms=reply_delay_ms,
        feedback_text=feedback_text,
        safety=safety,
    )


def _clear_safety_assessment() -> SafetyAssessment:
    return SafetyAssessment(status="clear", category="none", reason="", user_guidance="")


def _fallback_reply(contact: ContactProfile, interaction_fit: InteractionFit, user_text: str) -> str:
    if interaction_fit == "GOOD":
        if contact.id == "chenpi":
            return "这句终于像个活人了。\n\n行，你接着说，我听着。\n\n你今天到底是哪一步先把自己气炸的？"
        if contact.id == "linyue":
            return "嗯，这样说我会愿意继续聊。\n\n你最近是不是其实挺累的？"
        return "这样讲就对了。\n\n把重点说清楚，我可以认真给你一点建议。"

    if interaction_fit == "OFF":
        if contact.id == "chenpi":
            return "你这话题跳得有点硬啊。我现在不太想顺着聊。"
        if contact.id == "linyue":
            return "先这样吧，我有点接不上这句。"
        return "这件事先别这么聊，容易跑偏。"

    if interaction_fit == "TRIGGER":
        if contact.id == "linyue":
            return "这个话题到这为止。我不喜欢你这么试边界。"
        if contact.id == "zhouyuan":
            return "注意分寸。再往下说就没必要了。"
        return "你这句有点过了，我现在不想接。"

    if "工作" in user_text or "加班" in user_text:
        return "先把今天最烦的那一段讲出来，我听完再说。"

    return "我看到了。你可以再说具体一点，我才知道该怎么回你。"


def _materialize_reply_messages(reply_text: str, response_mode: str) -> list[str]:
    normalized = reply_text.strip()
    if not normalized:
        return []

    explicit_messages = [segment.strip() for segment in re.split(r"\n\s*\n", normalized) if segment.strip()]
    if len(explicit_messages) > 1:
        return explicit_messages[:3] if response_mode == "BURST" else [explicit_messages[0]]

    if response_mode != "BURST":
        return [normalized]

    sentences = [segment.strip() for segment in re.split(r"(?<=[。！？!?])\s*", normalized) if segment.strip()]
    if len(sentences) <= 1:
        return [normalized]

    part_count = min(3, len(sentences))
    base_size, remainder = divmod(len(sentences), part_count)
    messages: list[str] = []
    cursor = 0
    for index in range(part_count):
        size = base_size + (1 if index < remainder else 0)
        chunk = "".join(sentences[cursor : cursor + size]).strip()
        cursor += size
        if chunk:
            messages.append(chunk)
    return messages or [normalized]


def _delayed_feedback_text(contact_name: str, response_mode: str, interaction_fit: InteractionFit) -> str:
    if response_mode == "IGNORE":
        return f"{contact_name} 明显在抽离这轮对话，不会立刻回复，甚至可能直接不回。"
    if interaction_fit == "OFF":
        return f"{contact_name} 没被这轮话题带进去，回复会晚一些，也会更冷一点。"
    return f"{contact_name} 这会儿没有立刻接话，更像真人聊天里先晾一下再回。"
