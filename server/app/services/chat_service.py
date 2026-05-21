from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from collections.abc import Coroutine
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from pydantic import ValidationError
from sqlalchemy import select

from app.core import db as db_core
from app.models import ConversationMessage, RedPacketClaimRecord
from app.schemas.chat import ChatSessionResponse, ReferralUnlockResponse, SafetyAssessment, SendMessageResponse, StrategistContextPreviewResponse
from app.schemas.chat import ChatContextPreviewResponse
from app.schemas.single_agent import SingleAgentTurnPlan
from app.services.character_runtime import (
    DEFAULT_USER_ID,
    append_npc_message,
    append_system_message,
    append_user_image_message,
    append_user_message,
    append_user_red_packet_message_with_session,
    build_session,
    claim_referral_unlock,
    get_contact,
    list_contacts as list_runtime_contacts,
    refresh_memory,
)
from app.services.character_tools import (
    SEND_CHAT_MESSAGE_TOOL_NAME,
    ToolDispatch,
    build_send_chat_message_tool_definition,
    execute_tool_calls,
    is_final_chat_tool_call,
    is_valid_send_chat_message_tool_call,
)
from app.services.chat_media_service import decode_chat_image_base64, load_chat_image, store_chat_image
from app.services.chat_mode import chat_agent_mode as _chat_agent_mode, is_single_agent_mode as _is_single_agent_mode
from app.services.chat_multimodal_service import build_turn_messages, summarize_message_for_text_context
from app.services.chat_runtime_types import GeneratedTurn
from app.services.context_builder import build_character_system_prompt
from app.services.dual_agent_runtime import (
    NEXT_STEP_SYSTEM_PREFIX,
    build_dual_agent_preview,
    build_dual_agent_request,
    build_strategist_preview,
    generate_and_store_next_step_advice_for_turn as _generate_and_store_next_step_advice_for_turn,
    next_step_advice_for_context as _next_step_advice_for_context,
    next_step_prompt_for_npc as _next_step_prompt_for_npc,
)
from app.services.errors import ConflictError, NotFoundError
from app.services.llm_adapter import LLMTextResult, llm_adapter
from app.services.moment_trigger_service import maybe_schedule_moment_from_chat
from app.services.moment_opportunity_service import maybe_schedule_moment_from_opportunity
from app.services.prompt_loader import load_prompt
from app.services.proactive_message_service import maybe_schedule_proactive_message
from app.services.safety_service import assess_model_text, assess_user_text, build_safety_fallback
from app.services.single_agent_runtime import build_single_agent_preview, build_single_agent_request
from app.services.user_profile_service import (
    InsufficientBalanceError,
    add_red_packet_balance_with_session,
    deduct_red_packet_balance_with_session,
)

logger = logging.getLogger(__name__)


TYPING_SECONDS_PER_CHAR = 0.15
MIN_TYPING_SECONDS = 0.6
MAX_TYPING_SECONDS = 5.0
TYPING_RANDOM_JITTER_SECONDS = 0.35
INTER_BUBBLE_MIN_SECONDS = 0.5
INTER_BUBBLE_MAX_SECONDS = 1.5
MAX_PLANNED_BUBBLE_DELAY_MS = 15000
SINGLE_AGENT_STRUCTURED_RETRY_LIMIT = 1
PENDING_TOOL_CONTENT_TYPE = "_pending_tool"
PLANNED_TOOL_ACTIONS = {
    "generate_chat_image",
    "send_sticker",
    "send_red_packet",
    "share_contact_card",
    "share_post",
    "unlock_referral_contact",
}
_BUFFERED_REPLY_LOCKS: dict[str, asyncio.Lock] = {}


def _spawn_background_task(
    coro: Coroutine[Any, Any, Any],
    *,
    task_name: str,
    npc_id: str,
) -> None:
    task = asyncio.create_task(coro)

    def _consume_result(done: asyncio.Task[Any]) -> None:
        try:
            done.result()
        except asyncio.CancelledError:
            logger.debug("[POST_TURN] [DEBUG] background_cancelled task=%s npc_id=%s", task_name, npc_id)
        except Exception:
            logger.exception("[POST_TURN] [ERROR] background_failed task=%s npc_id=%s", task_name, npc_id)

    task.add_done_callback(_consume_result)


def _schedule_post_turn_tasks(npc_id: str, user_text: str, npc_text: str) -> None:
    """Fire-and-forget memory refresh in the background.

    Relationship progression is intentionally not re-judged every turn; the
    surfaced archive should lean on memory and TA perception instead.
    """
    _ = (user_text, npc_text)

    async def _background() -> None:
        try:
            await refresh_memory(npc_id)
        except Exception:
            logger.exception("[POST_TURN] [ERROR] memory_refresh npc_id=%s", npc_id)

    _spawn_background_task(_background(), task_name="memory_refresh", npc_id=npc_id)


async def list_contacts():
    return await list_runtime_contacts()


async def read_session(npc_id: str, *, mark_read: bool = True) -> ChatSessionResponse:
    return await build_session(npc_id, mark_read=mark_read)


async def get_chat_media_file(message_id: str):
    factory = db_core.get_session_factory()
    async with factory() as session:
        message = await session.scalar(select(ConversationMessage).where(ConversationMessage.id == message_id))
        if message is None:
            raise NotFoundError("图片消息不存在")
        if message.content_type != "image":
            raise ValueError("该消息不包含图片")
        payload = dict(message.media_payload_json or {})
    content_type, _, file_path = load_chat_image(payload)
    return content_type, file_path, str(payload.get("original_file_name", "")) or file_path.name


async def send_red_packet_message(npc_id: str, *, amount: float, blessing: str) -> dict[str, Any]:
    result = await buffer_red_packet_message(npc_id, amount=amount, blessing=blessing)
    session_after_red_packet = await build_session(npc_id, mark_read=False)
    reply = await reply_to_recent_user_event(
        npc_id,
        f"[用户动作] 聊天对象给你发了一个红包，金额 ¥{amount:.2f}，祝福语：{blessing}",
        session=session_after_red_packet,
    )
    return {
        **result,
        "session": reply.session.model_dump(mode="json"),
    }


async def buffer_red_packet_message(npc_id: str, *, amount: float, blessing: str) -> dict[str, Any]:
    if amount <= 0:
        raise ValueError("Amount must be positive")
    await get_contact(npc_id)
    factory = db_core.get_session_factory()
    async with factory() as session:
        balance_after = await deduct_red_packet_balance_with_session(session, DEFAULT_USER_ID, amount)
        message = await append_user_red_packet_message_with_session(
            session,
            npc_id=npc_id,
            amount=amount,
            blessing=blessing,
        )
        await session.commit()
    session_after_red_packet = await build_session(npc_id, mark_read=False)
    return {
        "message": _chat_message_to_payload(message),
        "balance_after": balance_after,
        "session": session_after_red_packet.model_dump(mode="json"),
    }


async def claim_red_packet_message(npc_id: str, message_id: str) -> dict[str, Any]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        message = await session.scalar(
            select(ConversationMessage)
            .where(
                ConversationMessage.id == message_id,
                ConversationMessage.session_id == npc_id,
            )
            .with_for_update()
        )
        if message is None or message.content_type != "red_packet":
            raise NotFoundError("红包不存在")
        claim = await session.scalar(
            select(RedPacketClaimRecord)
            .where(
                RedPacketClaimRecord.message_id == message_id,
                RedPacketClaimRecord.sender_type == "npc",
            )
            .with_for_update()
        )
        if claim is None:
            raise NotFoundError("红包不存在")
        if claim.status != "unclaimed":
            raise ConflictError("红包已被领取")

        balance_after = await add_red_packet_balance_with_session(session, DEFAULT_USER_ID, claim.amount)
        claim.status = "claimed"
        claim.claimed_at = datetime.now(timezone.utc)
        await session.commit()
        logger.info(
            "[RED_PACKET] [INFO] action=claimed | message_id=%s | amount=%.2f | balance_after=%.2f",
            message_id,
            claim.amount,
            balance_after,
        )
        return {
            "claimed": True,
            "amount": claim.amount,
            "balance_after": balance_after,
            "blessing": claim.blessing,
        }


def _chat_message_to_payload(message) -> dict[str, Any]:
    return {
        "id": message.id,
        "sender": message.sender_type,
        "content_type": message.content_type,
        "text": message.text,
        "time": "刚刚",
        "payload": dict(message.media_payload_json or {}),
    }


async def _prepare_runtime_turn_inputs(
    *,
    npc_id: str,
    contact: object,
    session: ChatSessionResponse,
    aggregated_text: str,
) -> tuple[str, ChatSessionResponse, str | None]:
    if _is_single_agent_mode():
        session = await build_session(npc_id, mark_read=False)
        return _aggregate_latest_user_text(session, fallback=aggregated_text), session, None
    next_step_advice = await _generate_and_store_next_step_advice_for_turn(
        npc_id=npc_id,
        latest_chat_partner_message=aggregated_text,
        contact=contact,
        session=session,
    )
    session = await build_session(npc_id, mark_read=False)
    latest_aggregated_text = _aggregate_latest_user_text(session, fallback=aggregated_text)
    if latest_aggregated_text != aggregated_text:
        aggregated_text = latest_aggregated_text
        next_step_advice = await _generate_and_store_next_step_advice_for_turn(
            npc_id=npc_id,
            latest_chat_partner_message=aggregated_text,
            contact=contact,
            session=session,
        )
        session = await build_session(npc_id, mark_read=False)
    else:
        aggregated_text = latest_aggregated_text
    return aggregated_text, session, next_step_advice


async def preview_chat_context(npc_id: str) -> ChatContextPreviewResponse:
    contact = await get_contact(npc_id)
    session = await build_session(npc_id, mark_read=False)
    aggregated_text = _aggregate_latest_user_text(session, fallback="")
    if _is_single_agent_mode():
        return build_single_agent_preview(
            contact=contact,
            session=session,
            aggregated_text=aggregated_text,
        )
    return build_dual_agent_preview(
        contact=contact,
        session=session,
    )


async def preview_strategist_context(npc_id: str) -> StrategistContextPreviewResponse:
    contact = await get_contact(npc_id)
    session = await build_session(npc_id, mark_read=False)
    return await build_strategist_preview(
        npc_id=npc_id,
        contact=contact,
        session=session,
    )


async def send_message(
    npc_id: str,
    text: str,
    *,
    topic_post_id: str = "",
    topic_anchor_id: str = "",
) -> SendMessageResponse:
    contact = await get_contact(npc_id)
    input_safety = assess_user_text(text)
    await append_user_message(npc_id, text)
    if input_safety.status != "clear":
        return await _build_safety_response(npc_id, input_safety)
    focus_post_id = (topic_post_id or "").strip()
    if not focus_post_id and topic_anchor_id.strip():
        focus_post_id = _topic_post_id_from_anchor(topic_anchor_id)
    session = await build_session(
        npc_id,
        mark_read=False,
        topic_post_id=focus_post_id,
        current_chat_text=text,
    )
    aggregated_text = _aggregate_latest_user_text(session, fallback=text)
    aggregated_text, session, next_step_advice = await _prepare_runtime_turn_inputs(
        npc_id=npc_id,
        contact=contact,
        session=session,
        aggregated_text=aggregated_text,
    )

    turn = await _prepare_turn_generation(npc_id, aggregated_text, session=session, next_step_advice=next_step_advice)
    output_safety = assess_model_text(turn.text + turn.reaction_text)
    if output_safety.status != "clear":
        return await _build_safety_response(npc_id, output_safety)

    await _persist_turn(npc_id, turn)
    _schedule_post_turn_tasks(npc_id, aggregated_text, turn.text or turn.reaction_text)
    _spawn_background_task(
        maybe_schedule_moment_from_chat(npc_id, aggregated_text, turn),
        task_name="moment_trigger",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_moment_from_opportunity(npc_id, aggregated_text, turn),
        task_name="moment_opportunity",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_proactive_message(npc_id),
        task_name="proactive_message",
        npc_id=npc_id,
    )
    return SendMessageResponse(
        session=await build_session(
            npc_id,
            mark_read=False,
            topic_post_id=focus_post_id,
            current_chat_text=text,
        ),
        source=turn.provider,  # type: ignore[arg-type]
        model=turn.model,
        used_tools=turn.used_tools,
        safety=_clear_safety_assessment(),
        state_changes=None,
    )


def _topic_post_id_from_anchor(topic_anchor_id: str) -> str:
    anchor = (topic_anchor_id or "").strip()
    if ":" in anchor:
        return anchor.split(":", 1)[0]
    return ""


async def send_image_message(
    npc_id: str,
    *,
    caption: str,
    image_base64: str,
    image_content_type: str,
    file_name: str = "",
) -> SendMessageResponse:
    contact = await get_contact(npc_id)
    image_bytes = decode_chat_image_base64(
        image_base64=image_base64,
        image_content_type=image_content_type,
    )
    payload = store_chat_image(
        image_bytes=image_bytes,
        image_content_type=image_content_type,
        original_file_name=file_name,
    )
    await append_user_image_message(npc_id, caption=caption.strip(), payload=payload)
    session = await build_session(npc_id, mark_read=False)
    aggregated_text = _aggregate_latest_user_text(session, fallback=caption.strip() or "[图片] 聊天对象发来了一张图片。")
    aggregated_text, session, next_step_advice = await _prepare_runtime_turn_inputs(
        npc_id=npc_id,
        contact=contact,
        session=session,
        aggregated_text=aggregated_text,
    )

    turn = await _prepare_turn_generation(npc_id, aggregated_text, session=session, next_step_advice=next_step_advice)
    output_safety = assess_model_text(turn.text + turn.reaction_text)
    if output_safety.status != "clear":
        return await _build_safety_response(npc_id, output_safety)

    await _persist_turn(npc_id, turn)
    _schedule_post_turn_tasks(npc_id, aggregated_text, turn.text or turn.reaction_text)
    _spawn_background_task(
        maybe_schedule_moment_from_chat(npc_id, aggregated_text, turn),
        task_name="moment_trigger",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_moment_from_opportunity(npc_id, aggregated_text, turn),
        task_name="moment_opportunity",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_proactive_message(npc_id),
        task_name="proactive_message",
        npc_id=npc_id,
    )
    return SendMessageResponse(
        session=await build_session(npc_id, mark_read=False),
        source=turn.provider,  # type: ignore[arg-type]
        model=turn.model,
        used_tools=turn.used_tools,
        safety=_clear_safety_assessment(),
        state_changes=None,
    )


async def stream_message_events(
    npc_id: str,
    text: str,
    *,
    topic_post_id: str = "",
    topic_anchor_id: str = "",
) -> AsyncIterator[dict[str, Any]]:
    contact = await get_contact(npc_id)
    yield {"event": "ack", "data": {"npc_id": npc_id, "text": text}}

    input_safety = assess_user_text(text)
    await append_user_message(npc_id, text)
    if input_safety.status != "clear":
        response = await _build_safety_response(npc_id, input_safety)
        yield {"event": "final", "data": response.model_dump(mode="json")}
        return

    focus_post_id = (topic_post_id or "").strip()
    if not focus_post_id and topic_anchor_id.strip():
        focus_post_id = _topic_post_id_from_anchor(topic_anchor_id)
    session = await build_session(
        npc_id,
        mark_read=False,
        topic_post_id=focus_post_id,
        current_chat_text=text,
    )
    delay_estimate = _estimate_typing_delay(text, session.relationship)
    yield {
        "event": "typing_start",
        "data": {"duration_estimate": round(delay_estimate, 1)},
    }
    aggregated_text = _aggregate_latest_user_text(session, fallback=text)
    aggregated_text, session, next_step_advice = await _prepare_runtime_turn_inputs(
        npc_id=npc_id,
        contact=contact,
        session=session,
        aggregated_text=aggregated_text,
    )
    turn = await _prepare_turn_generation(npc_id, aggregated_text, session=session, next_step_advice=next_step_advice)
    output_safety = assess_model_text(turn.text + turn.reaction_text)
    if output_safety.status != "clear":
        response = await _build_safety_response(npc_id, output_safety)
        yield {"event": "typing_stop", "data": {}}
        yield {"event": "final", "data": response.model_dump(mode="json")}
        return

    yield {"event": "typing_stop", "data": {}}

    yield {
        "event": "reply_start",
        "data": {
            "source": turn.provider,
            "model": turn.model,
            "used_tools": turn.used_tools,
            "safety": _clear_safety_assessment().model_dump(mode="json"),
        },
    }

    has_visible_bubble = False
    if _metadata_ordered_plan(turn.metadata):
        delays_ms = _metadata_ordered_dispatch_delays_ms(turn.metadata)
        tool_tasks = _start_ordered_tool_tasks(npc_id, turn.dispatches)
        try:
            for i, dispatch in enumerate(turn.dispatches):
                if i > 0:
                    pause = delays_ms[i] / 1000 if i < len(delays_ms) else random.uniform(INTER_BUBBLE_MIN_SECONDS, INTER_BUBBLE_MAX_SECONDS)
                    yield {"event": "typing_start", "data": {"duration_estimate": round(pause, 1)}}
                    await asyncio.sleep(pause)
                    yield {"event": "typing_stop", "data": {}}
                resolved_dispatches = await _resolve_stream_dispatch(npc_id, dispatch, tool_tasks.get(i))
                for resolved_dispatch in resolved_dispatches:
                    async for event in _stream_dispatch_event(npc_id, resolved_dispatch, is_new_bubble=has_visible_bubble):
                        yield event
                    has_visible_bubble = True
        finally:
            for task in tool_tasks.values():
                if not task.done():
                    task.cancel()
    else:
        bubbles = _turn_text_bubbles(turn)
        for i, bubble in enumerate(bubbles):
            if i > 0:
                pause = _turn_bubble_delay_seconds(turn, i)
                yield {"event": "typing_start", "data": {"duration_estimate": round(pause, 1)}}
                await asyncio.sleep(pause)
                yield {"event": "typing_stop", "data": {}}
            persisted = await append_npc_message(
                npc_id,
                content_type="text",
                text=bubble,
                payload={},
                count_as_unread=True,
                visible_to_npc=False,
                delivery_status="delivering",
            )
            chunks = _chunk_text(bubble)
            for j, chunk in enumerate(chunks):
                yield {
                    "event": "reply_delta",
                    "data": {
                        "id": persisted.id,
                        "delta": chunk,
                        "is_new_bubble": i > 0 and j == 0,
                        "is_final_chunk": j == len(chunks) - 1,
                    },
                }

        has_visible_bubble = bool(bubbles)
        for dispatch in turn.dispatches:
            if dispatch.content_type == "text":
                continue
            pause = random.uniform(INTER_BUBBLE_MIN_SECONDS, INTER_BUBBLE_MAX_SECONDS)
            yield {"event": "typing_start", "data": {"duration_estimate": round(pause, 1)}}
            await asyncio.sleep(pause)
            yield {"event": "typing_stop", "data": {}}
            persisted = await append_npc_message(
                npc_id,
                content_type=dispatch.content_type,
                text=dispatch.text,
                payload=dispatch.payload,
                count_as_unread=True,
                visible_to_npc=False,
                delivery_status="delivering",
            )
            yield {
                "event": "reply_message",
                "data": {
                    "id": persisted.id,
                    "sender": "npc",
                    "content_type": dispatch.content_type,
                    "text": dispatch.text,
                    "time": "刚刚",
                    "payload": dispatch.payload,
                    "asset_emoji": str(dispatch.payload.get("asset_emoji", "")),
                    "asset_label": str(dispatch.payload.get("asset_label", "")),
                    "asset_tone": str(dispatch.payload.get("asset_tone", "")),
                    "image_url": str(dispatch.payload.get("image_url", "")),
                    "image_prompt": str(dispatch.payload.get("image_prompt", "")),
                    "is_new_bubble": has_visible_bubble,
                },
            }
            has_visible_bubble = True

    reaction_bubbles = _split_message_bubbles(turn.reaction_text)
    for i, bubble in enumerate(reaction_bubbles):
        is_new_bubble = has_visible_bubble or i > 0
        if is_new_bubble:
            pause = random.uniform(INTER_BUBBLE_MIN_SECONDS, INTER_BUBBLE_MAX_SECONDS)
            yield {"event": "typing_start", "data": {"duration_estimate": round(pause, 1)}}
            await asyncio.sleep(pause)
            yield {"event": "typing_stop", "data": {}}
        persisted = await append_npc_message(
            npc_id,
            content_type="text",
            text=bubble,
            payload={},
            count_as_unread=True,
            visible_to_npc=False,
            delivery_status="delivering",
        )
        chunks = _chunk_text(bubble)
        for j, chunk in enumerate(chunks):
            yield {
                "event": "reply_delta",
                "data": {
                    "id": persisted.id,
                    "delta": chunk,
                    "is_new_bubble": is_new_bubble and j == 0,
                    "is_final_chunk": j == len(chunks) - 1,
                },
            }
        has_visible_bubble = True

    if turn.metadata and turn.metadata.get("referral"):
        referral = turn.metadata["referral"]
        note = str(referral.get("starter_message", "")).strip()
        if note:
            await append_system_message(npc_id, f"联系人已解锁：{referral['contact']['name']}")

    _schedule_post_turn_tasks(npc_id, aggregated_text, turn.text or turn.reaction_text)
    _spawn_background_task(
        maybe_schedule_moment_from_chat(npc_id, aggregated_text, turn),
        task_name="moment_trigger",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_moment_from_opportunity(npc_id, aggregated_text, turn),
        task_name="moment_opportunity",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_proactive_message(npc_id),
        task_name="proactive_message",
        npc_id=npc_id,
    )
    response = SendMessageResponse(
        session=await build_session(
            npc_id,
            mark_read=False,
            topic_post_id=focus_post_id,
            current_chat_text=text,
        ),
        source=turn.provider,  # type: ignore[arg-type]
        model=turn.model,
        used_tools=turn.used_tools,
        safety=_clear_safety_assessment(),
        state_changes=None,
    )
    yield {"event": "final", "data": response.model_dump(mode="json")}


def _start_ordered_tool_tasks(npc_id: str, dispatches: tuple[ToolDispatch, ...]) -> dict[int, asyncio.Task[object]]:
    tasks: dict[int, asyncio.Task[object]] = {}
    for index, dispatch in enumerate(dispatches):
        if not _is_pending_tool_dispatch(dispatch):
            continue
        if dispatch.payload.get("planned_content_type") != "image":
            continue
        tool_call = dispatch.payload.get("tool_call")
        if isinstance(tool_call, dict):
            tasks[index] = asyncio.create_task(execute_tool_calls(npc_id, [tool_call]))
    return tasks


async def _resolve_stream_dispatch(
    npc_id: str,
    dispatch: ToolDispatch,
    task: asyncio.Task[object] | None = None,
) -> list[ToolDispatch]:
    if not _is_pending_tool_dispatch(dispatch):
        return [dispatch]
    tool_call = dispatch.payload.get("tool_call")
    if not isinstance(tool_call, dict):
        return []
    try:
        executed = await task if task is not None else await execute_tool_calls(npc_id, [tool_call])
    except Exception:
        logger.exception("[CHAT] [ERROR] action=execute_stream_tool | npc_id=%s tool=%s", npc_id, _pending_tool_name(dispatch))
        return []
    if not hasattr(executed, "dispatches"):
        return []
    return list(executed.dispatches)


async def _stream_dispatch_event(
    npc_id: str,
    dispatch: ToolDispatch,
    *,
    is_new_bubble: bool,
) -> AsyncIterator[dict[str, Any]]:
    if dispatch.content_type == "text":
        if not dispatch.text:
            return
        persisted = await append_npc_message(
            npc_id,
            content_type="text",
            text=dispatch.text,
            payload={},
            count_as_unread=True,
            visible_to_npc=False,
            delivery_status="delivering",
        )
        chunks = _chunk_text(dispatch.text)
        for j, chunk in enumerate(chunks):
            yield {
                "event": "reply_delta",
                "data": {
                    "id": persisted.id,
                    "delta": chunk,
                    "is_new_bubble": is_new_bubble and j == 0,
                    "is_final_chunk": j == len(chunks) - 1,
                },
            }
        return

    persisted = await append_npc_message(
        npc_id,
        content_type=dispatch.content_type,
        text=dispatch.text,
        payload=dispatch.payload,
        count_as_unread=True,
        visible_to_npc=False,
        delivery_status="delivering",
    )
    yield {
        "event": "reply_message",
        "data": {
            "id": persisted.id,
            "sender": "npc",
            "content_type": dispatch.content_type,
            "text": dispatch.text,
            "time": "刚刚",
            "payload": dispatch.payload,
            "asset_emoji": str(dispatch.payload.get("asset_emoji", "")),
            "asset_label": str(dispatch.payload.get("asset_label", "")),
            "asset_tone": str(dispatch.payload.get("asset_tone", "")),
            "image_url": str(dispatch.payload.get("image_url", "")),
            "image_prompt": str(dispatch.payload.get("image_prompt", "")),
            "is_new_bubble": is_new_bubble,
        },
    }


async def claim_referral(npc_id: str) -> ReferralUnlockResponse:
    contact, unlocked_now, welcome_message = await claim_referral_unlock(npc_id)
    return ReferralUnlockResponse(
        session=await build_session(npc_id, mark_read=False),
        contact=contact,
        unlocked_now=unlocked_now,
        redirect_to=f"/chat/{contact.id}",
        welcome_message=welcome_message,
    )


async def buffer_user_message(npc_id: str, text: str) -> ChatSessionResponse:
    await get_contact(npc_id)
    safety = assess_user_text(text)
    if safety.status != "clear":
        return await build_session(npc_id, mark_read=False)
    await append_user_message(npc_id, text)
    return await build_session(npc_id, mark_read=False)


async def buffer_user_image_message(
    npc_id: str,
    *,
    caption: str,
    image_base64: str,
    image_content_type: str,
    file_name: str = "",
) -> ChatSessionResponse:
    await get_contact(npc_id)
    image_bytes = decode_chat_image_base64(
        image_base64=image_base64,
        image_content_type=image_content_type,
    )
    payload = store_chat_image(
        image_bytes=image_bytes,
        image_content_type=image_content_type,
        original_file_name=file_name,
    )
    await append_user_image_message(npc_id, caption=caption.strip(), payload=payload)
    return await build_session(npc_id, mark_read=False)


async def buffer_user_image_message(
    npc_id: str,
    *,
    caption: str,
    image_base64: str,
    image_content_type: str,
    file_name: str = "",
) -> ChatSessionResponse:
    await get_contact(npc_id)
    image_bytes = decode_chat_image_base64(
        image_base64=image_base64,
        image_content_type=image_content_type,
    )
    payload = store_chat_image(
        image_bytes=image_bytes,
        image_content_type=image_content_type,
        original_file_name=file_name,
    )
    await append_user_image_message(npc_id, caption=caption.strip(), payload=payload)
    return await build_session(npc_id, mark_read=False)


async def reply_to_recent_user_event(
    npc_id: str,
    event_text: str,
    *,
    session: ChatSessionResponse | None = None,
) -> SendMessageResponse:
    async with _buffered_reply_lock(npc_id):
        return await _reply_to_recent_user_event_locked(npc_id, event_text, session=session)


async def _reply_to_recent_user_event_locked(
    npc_id: str,
    event_text: str,
    *,
    session: ChatSessionResponse | None = None,
) -> SendMessageResponse:
    contact = await get_contact(npc_id)
    if session is None or not _session_has_unanswered_user_turn(session):
        session = await build_session(npc_id, mark_read=False)
    if not _session_has_unanswered_user_turn(session):
        logger.info("[CHAT] [INFO] action=reply_recent_noop | npc_id=%s reason=no_unanswered_user_message", npc_id)
        return SendMessageResponse(
            session=session,
            source="fallback",
            model="no-pending-user-message",
            used_tools=[],
            safety=_clear_safety_assessment(),
            state_changes=None,
        )

    event_text, session, next_step_advice = await _prepare_runtime_turn_inputs(
        npc_id=npc_id,
        contact=contact,
        session=session,
        aggregated_text=event_text,
    )

    turn = await _prepare_turn_generation(npc_id, event_text, session=session, next_step_advice=next_step_advice)
    output_safety = assess_model_text(turn.text + turn.reaction_text)
    if output_safety.status != "clear":
        return await _build_safety_response(npc_id, output_safety)

    await _persist_turn(npc_id, turn)
    _schedule_post_turn_tasks(npc_id, event_text, turn.text or turn.reaction_text)
    _spawn_background_task(
        maybe_schedule_moment_from_chat(npc_id, event_text, turn),
        task_name="moment_trigger",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_moment_from_opportunity(npc_id, event_text, turn),
        task_name="moment_opportunity",
        npc_id=npc_id,
    )
    _spawn_background_task(
        maybe_schedule_proactive_message(npc_id),
        task_name="proactive_message",
        npc_id=npc_id,
    )
    return SendMessageResponse(
        session=await build_session(npc_id, mark_read=False),
        source=turn.provider,  # type: ignore[arg-type]
        model=turn.model,
        used_tools=turn.used_tools,
        safety=_clear_safety_assessment(),
        state_changes=None,
    )


def _buffered_reply_lock(npc_id: str) -> asyncio.Lock:
    lock = _BUFFERED_REPLY_LOCKS.get(npc_id)
    if lock is None:
        lock = asyncio.Lock()
        _BUFFERED_REPLY_LOCKS[npc_id] = lock
    return lock


async def _prepare_turn_generation(
    npc_id: str,
    user_text: str,
    session: ChatSessionResponse | None = None,
    next_step_advice: str | None = None,
) -> GeneratedTurn:
    contact = await get_contact(npc_id)
    if session is None:
        session = await build_session(npc_id, mark_read=False)
    if _is_single_agent_mode():
        request = build_single_agent_request(
            contact=contact,
            session=session,
            user_text=user_text,
        )
    else:
        request = build_dual_agent_request(
            contact=contact,
            session=session,
            next_step_advice=next_step_advice,
        )
    try:
        history_messages, user_content = build_turn_messages(
            session.messages,
            fallback_user_text=user_text,
        )
        system_prompt = request.system_prompt
        result: LLMTextResult | None = None
        retry_count = SINGLE_AGENT_STRUCTURED_RETRY_LIMIT if _is_single_agent_mode() else 0
        for attempt in range(retry_count + 1):
            if attempt > 0:
                system_prompt = _single_agent_retry_system_prompt(request.system_prompt, result.text if result else "")
            result = await llm_adapter.agenerate_reply(
                system_prompt=system_prompt,
                history=history_messages,
                user_message=user_content,
                npc_name=contact.name,
                tools=request.tools,
                tool_choice=request.tool_choice,
                response_format=request.response_format,
                temperature=request.temperature,
                top_p=request.top_p,
                reasoning_effort=request.reasoning_effort,
                parallel_tool_calls=request.parallel_tool_calls,
            )
            if _single_agent_result_needs_tool_loop(result):
                result = await _complete_single_agent_tool_loop(
                    npc_id=npc_id,
                    contact_name=contact.name,
                    system_prompt=request.system_prompt,
                    history_messages=history_messages,
                    user_content=user_content,
                    tool_result=result,
                    temperature=request.temperature,
                    top_p=request.top_p,
                    reasoning_effort=request.reasoning_effort,
                )
            if not _is_single_agent_mode() or _single_agent_result_has_valid_plan(result):
                break
            logger.warning(
                "[CHAT] [WARN] action=single_agent_structured_retry | npc_id=%s provider=%s model=%s attempt=%s text_preview=%s",
                npc_id,
                result.provider,
                result.model,
                attempt + 1,
                (result.text or "")[:80],
            )
        if result is None:
            raise RuntimeError("LLM returned no result.")
        if _is_single_agent_mode() and not _single_agent_result_has_valid_plan(result):
            logger.error(
                "[CHAT] [ERROR] action=single_agent_invalid_structured_result | npc_id=%s provider=%s model=%s text_preview=%s",
                npc_id,
                result.provider,
                result.model,
                (result.text or "")[:80],
            )
            raise RuntimeError("Single agent returned invalid structured reply.")
    except Exception:
        logger.exception("[CHAT] [ERROR] action=generate_reply_failed | npc_id=%s mode=%s", npc_id, _chat_agent_mode())
        raise
    return await _materialize_turn(npc_id, result, user_text)


def _single_agent_result_needs_tool_loop(result: LLMTextResult) -> bool:
    if not result.tool_calls:
        return False
    return any(not is_final_chat_tool_call(tool_call) for tool_call in result.tool_calls)


async def _complete_single_agent_tool_loop(
    *,
    npc_id: str,
    contact_name: str,
    system_prompt: str,
    history_messages: list[dict[str, Any]],
    user_content: Any,
    tool_result: LLMTextResult,
    temperature: float | None,
    top_p: float | None,
    reasoning_effort: str | None,
) -> LLMTextResult:
    normalized_tool_calls = _tool_calls_with_ids(tool_result.tool_calls)
    executed = await execute_tool_calls(npc_id, normalized_tool_calls)
    tool_messages = _tool_messages_from_metadata(executed.metadata)
    if not tool_messages:
        return tool_result

    assistant_message: dict[str, Any] = {
        "role": "assistant",
        "content": tool_result.text or "",
        "tool_calls": normalized_tool_calls,
    }
    if tool_result.reasoning:
        assistant_message["reasoning"] = tool_result.reasoning
        assistant_message["reasoning_content"] = tool_result.reasoning
    if tool_result.reasoning_details:
        assistant_message["reasoning_details"] = tool_result.reasoning_details

    loop_history = [
        *history_messages,
        {"role": "user", "content": user_content},
        assistant_message,
        *tool_messages,
    ]
    final_result = await llm_adapter.agenerate_reply(
        system_prompt=system_prompt,
        history=loop_history,
        user_message="根据上面的工具结果，只调用 send_chat_message 生成本轮给用户的最终回复。",
        npc_name=contact_name,
        tools=[build_send_chat_message_tool_definition()],
        tool_choice={"type": "function", "function": {"name": SEND_CHAT_MESSAGE_TOOL_NAME}},
        response_format=None,
        temperature=temperature,
        top_p=top_p,
        reasoning_effort=reasoning_effort,
        parallel_tool_calls=False,
    )
    return _merge_preexecuted_tools(final_result, executed)


def _tool_messages_from_metadata(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    raw_results = metadata.get("tool_results")
    if not isinstance(raw_results, list):
        return []
    messages: list[dict[str, Any]] = []
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content", "")).strip()
        if not content:
            continue
        messages.append(
            {
                "role": "tool",
                "tool_call_id": str(item.get("tool_call_id") or f"call_{item.get('name', 'tool')}"),
                "name": str(item.get("name", "")),
                "content": content,
            }
        )
    return messages


def _tool_calls_with_ids(tool_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, tool_call in enumerate(tool_calls):
        item = dict(tool_call)
        function = item.get("function")
        if isinstance(function, dict):
            item["function"] = dict(function)
        item.setdefault("id", f"call_{index}")
        item.setdefault("type", "function")
        normalized.append(item)
    return normalized


def _merge_preexecuted_tools(result: LLMTextResult, executed: Any) -> LLMTextResult:
    return LLMTextResult(
        text=result.text,
        provider=result.provider,
        model=result.model,
        prompt_tokens=result.prompt_tokens,
        completion_tokens=result.completion_tokens,
        tool_calls=result.tool_calls,
        preexecuted_used_tools=list(getattr(executed, "used_tools", [])),
        preexecuted_metadata=dict(getattr(executed, "metadata", {}) or {}),
    )


async def _generate_turn(npc_id: str, user_text: str) -> GeneratedTurn:
    return await _prepare_turn_generation(npc_id, user_text)


def _aggregate_latest_user_text(session: ChatSessionResponse, *, fallback: str) -> str:
    rows: list[str] = []
    for message in reversed(session.messages):
        if message.sender == "npc" and message.visible_to_npc:
            break
        if not message.visible_to_npc:
            continue
        if message.sender == "user":
            content = summarize_message_for_text_context(message)
            if content:
                rows.append(content)
    rows.reverse()
    return "\n".join(rows) or fallback


def _session_has_unanswered_user_turn(session: ChatSessionResponse) -> bool:
    for message in reversed(session.messages):
        if message.sender == "npc" and message.visible_to_npc:
            return False
        if not message.visible_to_npc:
            continue
        if message.sender == "user" and summarize_message_for_text_context(message):
            return True
    return False


def _extract_single_agent_text_plan(text: str) -> dict[str, Any] | None:
    payload = _parse_reply_plan(text)
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("items"), list):
        try:
            plan = SingleAgentTurnPlan.model_validate(payload).model_dump(mode="json", by_alias=True)
        except ValidationError:
            return None
        if _single_agent_plan_has_schema_residue(plan):
            return None
        return plan
    if isinstance(payload.get("messages"), list):
        return payload
    return None


def _single_agent_result_has_valid_plan(result: LLMTextResult) -> bool:
    if _result_has_send_chat_message_tool_call(result):
        return any(is_valid_send_chat_message_tool_call(tool_call) for tool_call in result.tool_calls)
    if result.tool_calls:
        return True
    return _extract_single_agent_text_plan(result.text) is not None


def _result_has_send_chat_message_tool_call(result: LLMTextResult) -> bool:
    for tool_call in result.tool_calls:
        function = tool_call.get("function", {})
        if isinstance(function, dict) and str(function.get("name", "")).strip() == SEND_CHAT_MESSAGE_TOOL_NAME:
            return True
    return False


def _single_agent_plan_has_schema_residue(plan: dict[str, Any]) -> bool:
    raw_items = plan.get("items")
    if not isinstance(raw_items, list):
        return False
    for item in raw_items:
        if not isinstance(item, dict) or item.get("class") != "text":
            continue
        text = _clean_reply_bubble(str(item.get("text") or ""))
        if _is_schema_residue_reply_text(text):
            return True
    return False


def _is_schema_residue_reply_text(text: str) -> bool:
    compact = text.strip()
    if not compact:
        return False
    normalized = compact.strip("*_` \t").strip("\"“”'‘’，, ").strip()
    schema_keys = (
        "items",
        "class",
        "text",
        "caption",
        "image_prompt",
        "image_style",
        "amount",
        "blessing",
        "sticker_query",
        "sticker_tone",
        "moment_hint",
        "delay_ms",
        "reply_mode",
        "tone_hint",
        "memory_hint",
        "safety_note",
    )
    return bool(re.fullmatch(rf"(?:{'|'.join(schema_keys)})[\"“”'‘’]?\s*[:：]?", normalized, flags=re.IGNORECASE))


def _single_agent_retry_system_prompt(system_prompt: str, invalid_text: str) -> str:
    preview = (invalid_text or "").strip()[:120]
    return (
        system_prompt
        + "\n\n[上次输出无效]\n"
        + "如果本轮通过 OpenRouter function call 回复，必须调用 send_chat_message，且 content_parts 至少包含一条非空 text 或有效媒体意图。"
        + "如果本轮通过结构化 JSON 回复，必须只输出一个 JSON 对象，且必须包含 `items` 数组。"
        + "不要输出纯数字、普通文本、解释、代码块或空内容。"
        + f"\n上次无效输出预览：{preview}"
    )


def _extract_plan_bubble_items(plan: dict[str, Any]) -> list[dict[str, Any]]:
    messages = plan.get("messages")
    if not isinstance(messages, list):
        return []
    items: list[dict[str, Any]] = []
    for item in messages[:5]:
        if isinstance(item, dict):
            content = str(item.get("text", "")).strip()
            delay_ms = _coerce_plan_delay_ms(item.get("delay_ms"))
        else:
            content = str(item).strip()
            delay_ms = 0
        content = _clean_reply_bubble(content)
        if content:
            items.append({"text": content, "delay_ms": delay_ms})
    return items


def _extract_plan_bubbles(plan: dict[str, Any]) -> list[str]:
    return [str(item["text"]) for item in _extract_plan_bubble_items(plan)]


def _coerce_plan_delay_ms(value: object) -> int:
    try:
        delay_ms = int(value or 0)
    except (TypeError, ValueError):
        delay_ms = 0
    return max(0, min(MAX_PLANNED_BUBBLE_DELAY_MS, delay_ms))


def _extract_planned_actions(plan: dict[str, Any]) -> list[dict[str, Any]]:
    tool_actions = plan.get("tool_actions")
    if not isinstance(tool_actions, list):
        return []
    tool_calls: list[dict[str, Any]] = []
    for action in tool_actions:
        if not isinstance(action, dict):
            continue
        name = str(action.get("tool_name", "")).strip()
        if name not in PLANNED_TOOL_ACTIONS:
            continue
        arguments = action.get("arguments")
        if not isinstance(arguments, dict):
            continue
        tool_calls.append({"function": {"name": name, "arguments": arguments}})
    return tool_calls


def _extract_moment_trigger(item: dict[str, Any]) -> dict[str, Any]:
    hint = str(item.get("moment_hint") or item.get("text") or "").strip()
    trigger: dict[str, Any] = {}
    if hint:
        trigger["moment_hint"] = hint
    delay_ms = _coerce_plan_delay_ms(item.get("delay_ms"))
    if delay_ms:
        trigger["delay_ms"] = delay_ms
    return trigger


async def _materialize_ordered_plan_items(npc_id: str, plan: dict[str, Any]) -> tuple[list[str], list[ToolDispatch], dict[str, Any]]:
    raw_items = plan.get("items")
    if not isinstance(raw_items, list):
        return [], [], {}

    used_tools: list[str] = []
    dispatches: list[ToolDispatch] = []
    delays_ms: list[int] = []
    metadata: dict[str, Any] = {"ordered_plan": True}
    moment_triggers: list[dict[str, Any]] = []

    for item in raw_items[:5]:
        if not isinstance(item, dict):
            continue
        item_class = str(item.get("class", "")).strip()
        delay_ms = _coerce_plan_delay_ms(item.get("delay_ms"))
        before_count = len(dispatches)
        if item_class == "text":
            text = _clean_reply_bubble(str(item.get("text") or ""))
            if text:
                dispatches.append(ToolDispatch(content_type="text", text=text))
        elif item_class == "image":
            image_prompt = str(item.get("image_prompt") or "").strip()
            if image_prompt:
                dispatches.append(
                    _pending_tool_dispatch(
                        "generate_chat_image",
                        {
                            "caption": str(item.get("caption") or "").strip(),
                            "image_prompt": image_prompt,
                            "image_style": str(item.get("image_style") or "").strip(),
                        },
                        planned_content_type="image",
                    )
                )
                used_tools.append("generate_chat_image")
        elif item_class == "red_packet":
            dispatches.append(
                _pending_tool_dispatch(
                    "send_red_packet",
                    {
                        "amount": item.get("amount"),
                        "blessing": str(item.get("blessing") or "").strip(),
                    },
                    planned_content_type="red_packet",
                )
            )
            used_tools.append("send_red_packet")
        elif item_class == "sticker":
            sticker_query = str(item.get("sticker_query") or "").strip()
            dispatches.append(
                _pending_tool_dispatch(
                    "send_sticker",
                    {
                        "sticker_name": sticker_query or "表情包",
                        "sticker_query": sticker_query,
                        "sticker_tone": str(item.get("sticker_tone") or "").strip(),
                        "emoji": "",
                        "caption": "",
                    },
                    planned_content_type="sticker",
                )
            )
            used_tools.append("send_sticker")
        elif item_class == "moment":
            trigger = _extract_moment_trigger(item)
            if trigger:
                moment_triggers.append(trigger)

        added = len(dispatches) - before_count
        if added > 0:
            delays_ms.extend([delay_ms] + [0] * (added - 1))

    metadata["ordered_dispatch_delays_ms"] = delays_ms
    if moment_triggers:
        metadata["moment_triggers"] = moment_triggers
    return used_tools, dispatches, metadata


def _pending_tool_dispatch(name: str, arguments: dict[str, Any], *, planned_content_type: str) -> ToolDispatch:
    return ToolDispatch(
        content_type=PENDING_TOOL_CONTENT_TYPE,
        payload={
            "planned_content_type": planned_content_type,
            "tool_call": {
                "function": {
                    "name": name,
                    "arguments": arguments,
                },
            },
        },
    )


def _is_pending_tool_dispatch(dispatch: ToolDispatch) -> bool:
    return dispatch.content_type == PENDING_TOOL_CONTENT_TYPE


def _pending_tool_name(dispatch: ToolDispatch) -> str:
    tool_call = dispatch.payload.get("tool_call")
    if not isinstance(tool_call, dict):
        return ""
    function = tool_call.get("function")
    if not isinstance(function, dict):
        return ""
    return str(function.get("name", ""))


def _metadata_ordered_plan(metadata: dict[str, Any] | None) -> bool:
    return bool(metadata and metadata.get("ordered_plan"))


def _metadata_ordered_dispatch_delays_ms(metadata: dict[str, Any] | None) -> list[int]:
    if not metadata:
        return []
    delays = metadata.get("ordered_dispatch_delays_ms")
    if not isinstance(delays, list):
        return []
    return [_coerce_plan_delay_ms(item) for item in delays]




def _metadata_planned_bubbles(metadata: dict[str, Any] | None) -> list[str]:
    if not metadata:
        return []
    bubbles = metadata.get("planned_bubbles")
    if not isinstance(bubbles, list):
        return []
    return [cleaned for item in bubbles if (cleaned := _clean_reply_bubble(str(item)))]


def _metadata_planned_bubble_delays_ms(metadata: dict[str, Any] | None) -> list[int]:
    if not metadata:
        return []
    delays = metadata.get("planned_bubble_delays_ms")
    if not isinstance(delays, list):
        return []
    return [_coerce_plan_delay_ms(item) for item in delays]


def _turn_text_bubbles(turn: GeneratedTurn) -> list[str]:
    if _metadata_ordered_plan(turn.metadata):
        return []
    planned_bubbles = _metadata_planned_bubbles(turn.metadata)
    if planned_bubbles:
        return planned_bubbles
    return _split_message_bubbles(turn.text)


def _turn_bubble_delay_seconds(turn: GeneratedTurn, bubble_index: int) -> float:
    delays_ms = _metadata_planned_bubble_delays_ms(turn.metadata)
    if delays_ms and bubble_index < len(delays_ms):
        return delays_ms[bubble_index] / 1000
    return random.uniform(INTER_BUBBLE_MIN_SECONDS, INTER_BUBBLE_MAX_SECONDS)


async def _materialize_turn(npc_id: str, result: LLMTextResult, user_text: str = "") -> GeneratedTurn:
    used_tools: list[str] = []
    final_text = _normalize_reply_plan_text(result.text)
    dispatches: list[ToolDispatch] = []
    metadata: dict[str, Any] = {}
    single_mode = _is_single_agent_mode()
    plan = _extract_single_agent_text_plan(result.text) if single_mode else None

    if plan is not None:
        if isinstance(plan.get("items"), list):
            used_tools, dispatches, metadata = await _materialize_ordered_plan_items(npc_id, plan)
            text_dispatches = [dispatch.text for dispatch in dispatches if dispatch.content_type == "text" and dispatch.text]
            final_text = "\n".join(text_dispatches)
        else:
            planned_bubble_items = _extract_plan_bubble_items(plan)
            planned_bubbles = [str(item["text"]) for item in planned_bubble_items]
            if planned_bubbles:
                final_text = "\n".join(planned_bubbles)
                metadata["planned_bubbles"] = planned_bubbles
                metadata["planned_bubble_delays_ms"] = [int(item["delay_ms"]) for item in planned_bubble_items]
            tool_calls = _extract_planned_actions(plan)
            if tool_calls:
                executed = await execute_tool_calls(npc_id, tool_calls)
                used_tools = list(executed.used_tools)
                dispatches = list(executed.dispatches)
                metadata.update(executed.metadata)
    elif result.tool_calls:
        executed = await execute_tool_calls(npc_id, result.tool_calls)
        used_tools = [*result.preexecuted_used_tools, *list(executed.used_tools)]
        dispatches = list(executed.dispatches)
        metadata = dict(result.preexecuted_metadata)
        metadata.update(executed.metadata)
        text_dispatches = [_normalize_reply_plan_text(dispatch.text) for dispatch in executed.dispatches if dispatch.content_type == "text" and dispatch.text]
        if text_dispatches:
            final_text = "\n".join(text for text in text_dispatches if text)
    elif single_mode:
        logger.warning(
            "[CHAT] [WARN] action=single_agent_missing_structured_plan | npc_id=%s provider=%s model=%s text_preview=%s",
            npc_id,
            result.provider,
            result.model,
            (result.text or "")[:120],
        )

    if single_mode and plan is None and not result.tool_calls:
        logger.warning(
            "[CHAT] [WARN] action=single_agent_invalid_structured_reply | npc_id=%s provider=%s model=%s auxiliary_tool_call_count=%s text_preview=%s",
            npc_id,
            result.provider,
            result.model,
            len(result.tool_calls),
            (result.text or "")[:120],
        )

    reaction_text = ""
    if used_tools and not final_text and dispatches:
        reaction_text = await _generate_tool_reaction(npc_id, user_text, dispatches=tuple(dispatches))

    return GeneratedTurn(
        provider=result.provider,
        model=result.model,
        text=final_text,
        used_tools=used_tools,
        reaction_text=reaction_text,
        dispatches=tuple(dispatches),
        metadata=metadata,
    )


async def _persist_turn(npc_id: str, turn: GeneratedTurn) -> None:
    if _metadata_ordered_plan(turn.metadata):
        for dispatch in turn.dispatches:
            for resolved_dispatch in await _resolve_stream_dispatch(npc_id, dispatch):
                await append_npc_message(
                    npc_id,
                    content_type=resolved_dispatch.content_type,
                    text=resolved_dispatch.text,
                    payload=resolved_dispatch.payload,
                    count_as_unread=True,
                )
        if turn.reaction_text:
            for bubble in _split_message_bubbles(turn.reaction_text):
                await append_npc_message(npc_id, content_type="text", text=bubble, payload={}, count_as_unread=True)
        return

    text_dispatches = [dispatch.text for dispatch in turn.dispatches if dispatch.content_type == "text" and dispatch.text]
    planned_bubbles = _metadata_planned_bubbles(turn.metadata)
    if planned_bubbles:
        for bubble in planned_bubbles:
            if bubble not in text_dispatches:
                await append_npc_message(npc_id, content_type="text", text=bubble, payload={}, count_as_unread=True)
    else:
        text_already_dispatched = turn.text in text_dispatches
        if turn.text and not text_already_dispatched:
            for bubble in _split_message_bubbles(turn.text):
                await append_npc_message(npc_id, content_type="text", text=bubble, payload={}, count_as_unread=True)

    for dispatch in turn.dispatches:
        if dispatch.content_type == "text" and dispatch.text in planned_bubbles:
            continue
        await append_npc_message(
            npc_id,
            content_type=dispatch.content_type,
            text=dispatch.text,
            payload=dispatch.payload,
            count_as_unread=True,
        )

    if turn.metadata and turn.metadata.get("referral"):
        referral = turn.metadata["referral"]
        note = str(referral.get("starter_message", "")).strip()
        if note:
            await append_system_message(npc_id, f"联系人已解锁：{referral['contact']['name']}")

    if turn.reaction_text:
        for bubble in _split_message_bubbles(turn.reaction_text):
            await append_npc_message(npc_id, content_type="text", text=bubble, payload={}, count_as_unread=True)


async def _generate_tool_reaction(npc_id: str, user_text: str, *, dispatches: tuple[ToolDispatch, ...] = ()) -> str:
    contact = await get_contact(npc_id)
    session = await build_session(npc_id, mark_read=False)

    recent_messages = list(session.messages)[-8:]
    recent_chat = "\n".join([
        f"{'聊天对象' if m.sender == 'user' else contact.name}：{m.text or '[非文本消息]'}"
        for m in recent_messages
    ])
    dispatched_chat = "\n".join(_format_tool_dispatch(dispatch) for dispatch in dispatches) or "无可见工具内容"

    reaction_rules = load_prompt(
        "chat/tool_reaction.txt",
        fallback=(
            "你刚刚用了一个非文本工具回应了对方，没有直接说话。\n"
            "请判断是否需要再追加一句简短的自然语言来承接上下文。\n"
            "如果需要，直接输出这句话；如果不需要，保持输出为空，不要输出“空字符串”三个字。"
        ),
    )

    system_prompt = (
        build_character_system_prompt(
            contact=contact,
            current_time=session.current_time,
            memory=session.memory,
            visible_signals=session.visible_signals,
            known_people=session.known_people,
            recent_visible_messages=session.messages,
            user_profile=session.user_profile,
            next_step_advice=None,
            social_topic_cards=session.social_topic_cards,
        )
        + "\n\n"
        + reaction_rules
    )

    user_prompt = (
        f"[最近对话]\n{recent_chat}\n\n"
        f"[你刚才已经发出的工具内容]\n{dispatched_chat}\n\n"
        f"聊天对象最新消息：{user_text}\n"
        f"如果工具内容已经接住了对方，就不要补。"
    )

    result = await llm_adapter.agenerate_reply(
        system_prompt=system_prompt,
        history=[],
        user_message=user_prompt,
        npc_name=contact.name,
        tools=None,
    )
    return result.text.strip()


def _format_tool_dispatch(dispatch: ToolDispatch) -> str:
    if dispatch.content_type == "sticker":
        return f"- [贴纸] {dispatch.payload.get('sticker_name') or dispatch.payload.get('asset_label') or '表情包'}"
    if dispatch.content_type == "image":
        label = dispatch.payload.get("asset_label") or "图片"
        prompt = dispatch.payload.get("image_prompt") or ""
        return f"- [图片] {label} {prompt}".strip()
    if dispatch.content_type == "red_packet":
        return f"- [红包] {dispatch.payload.get('blessing') or '红包'}"
    if dispatch.content_type == "contact_card":
        return f"- [名片] {dispatch.payload.get('contact_name') or '联系人'}"
    if dispatch.content_type == "shared_post":
        return f"- [分享动态] {dispatch.payload.get('title') or dispatch.payload.get('asset_label') or '动态'}"
    return f"- [{dispatch.content_type}] {dispatch.text}".strip()


async def _build_safety_response(npc_id: str, safety: SafetyAssessment) -> SendMessageResponse:
    contact = await get_contact(npc_id)
    reply_text, _, _ = build_safety_fallback(safety.category, contact.name)
    await append_npc_message(npc_id, content_type="text", text=reply_text, payload={}, count_as_unread=True)
    _spawn_background_task(refresh_memory(npc_id), task_name="memory_refresh", npc_id=npc_id)
    return SendMessageResponse(
        session=await build_session(npc_id, mark_read=False),
        source="fallback",
        model="safety-fallback",
        used_tools=[],
        safety=safety,
        state_changes=None,
    )


def _clear_safety_assessment() -> SafetyAssessment:
    return SafetyAssessment(status="clear", category="none", reason="", user_guidance="")


def _normalize_reply_plan_text(text: str) -> str:
    raw = text.strip()
    if not raw:
        return ""
    payload = _parse_reply_plan(raw)
    if payload is None:
        return raw
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return raw
    bubbles: list[str] = []
    for item in messages[:5]:
        if isinstance(item, dict):
            content = str(item.get("text", "")).strip()
        else:
            content = str(item).strip()
        content = _clean_reply_bubble(content)
        if content:
            bubbles.append(content)
    return "\n".join(bubbles) if bubbles else ""


def _parse_reply_plan(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _chunk_text(text: str, chunk_size: int = 16) -> list[str]:
    if not text:
        return []
    return [text[index : index + chunk_size] for index in range(0, len(text), chunk_size)]


def _estimate_typing_delay(text: str, relationship: object | None = None) -> float:
    visible_chars = len(re.sub(r"\s+", "", text))
    base = visible_chars * TYPING_SECONDS_PER_CHAR
    return min(MAX_TYPING_SECONDS, max(MIN_TYPING_SECONDS, base + random.uniform(0, TYPING_RANDOM_JITTER_SECONDS)))


def _clean_reply_bubble(text: str) -> str:
    cleaned = text.strip()
    cleaned = cleaned.strip("*_` \t")
    cleaned = re.sub(r"^[\"“”'‘’，,]+", "", cleaned).strip()
    cleaned = re.sub(r"^[（(][^）)]{1,80}(?:[）)]|$)\s*\**\s*", "", cleaned)
    cleaned = re.sub(r"^[^）)]{0,80}(?:对方正在输入|正在输入|消息框|收到文字|界面|上方显示)[^）)]{0,80}[）)]\s*", "", cleaned)
    cleaned = cleaned.strip("*_` \t")
    if _is_empty_text_placeholder(cleaned):
        return ""
    if _is_ui_or_stage_direction(cleaned):
        return ""
    cleaned = re.sub(r"^[。！？…~，、；：,.!?;:]+", "", cleaned).strip()
    if re.fullmatch(r"[。！？…~，、；：,.!?;:\s]+", cleaned):
        return ""
    return cleaned


def _is_empty_text_placeholder(text: str) -> bool:
    compact = re.sub(r"\s+", "", text.strip().strip("\"“”'‘’`*_"))
    return compact.lower() in {"空字符串", "空内容", "空回复", "emptystring", "null", "none", "无"}


def _is_ui_or_stage_direction(text: str) -> bool:
    compact = text.strip()
    if not compact:
        return True
    if any(token in compact for token in ("对方正在输入", "正在输入", "消息框", "收到文字", "界面", "上方显示")):
        return True
    if re.fullmatch(r"[*_`。！？…~，、；：,.!?;:\"“”'‘’（）()\s]+", compact):
        return True
    if compact.startswith(("**（", "*（", "（")) and not re.search(r"[我你他她对方聊天]", re.sub(r"[（(][^）)]*(?:[）)]|$)", "", compact)):
        return True
    return False


def _split_message_bubbles(text: str, max_chars: int = 25) -> list[str]:
    """按换行和句末标点兜底拆分消息，避免把标点切到下一条气泡。"""
    if not text:
        return []

    parts = [p.strip() for p in text.split("\n") if p.strip()]

    bubbles: list[str] = []
    for part in parts:
        part = _clean_reply_bubble(part)
        if not part:
            continue
        if len(part) <= max_chars:
            bubbles.append(part)
            continue

        sentences = re.findall(r"[^。！？…~]+[。！？…~]*", part)
        current = ""
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            test = current + sentence
            if len(test) <= max_chars:
                current = test
            else:
                if current:
                    bubbles.append(current)
                current = sentence
        if current:
            bubbles.append(current)

    return [cleaned for bubble in bubbles if (cleaned := _clean_reply_bubble(bubble))]
