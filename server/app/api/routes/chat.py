from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.schemas.chat import (
    ChatApiRequest,
    ChatContextPreviewResponse,
    ChatMessage,
    ChatSessionResponse,
    ContactSummary,
    ReferralUnlockResponse,
    SendImageMessageRequest,
    SendMessageRequest,
    SendMessageResponse,
    StrategistContextPreviewResponse,
    UserProfileSnapshot,
)
from app.services.errors import ServiceError
from app.services.chat_service import (
    buffer_user_image_message,
    buffer_user_message,
    buffer_red_packet_message,
    claim_red_packet_message,
    claim_referral,
    get_chat_media_file,
    list_contacts,
    preview_chat_context,
    preview_strategist_context,
    read_session,
    reply_to_recent_user_event,
    send_red_packet_message,
    send_image_message,
    send_message,
    stream_message_events,
)
from app.services.character_runtime import DEFAULT_USER_ID, acknowledge_npc_messages
from app.services.user_profile_service import InsufficientBalanceError, get_or_create_user_profile, update_user_profile

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


class MessageAckRequest(BaseModel):
    message_ids: list[str] = Field(default_factory=list, max_length=50)


@router.get("/contacts", response_model=list[ContactSummary])
async def contacts() -> list[ContactSummary]:
    return await list_contacts()


@router.get("/sessions/{npc_id}", response_model=ChatSessionResponse, response_model_exclude_none=True)
async def session(npc_id: str, mark_read: bool = True) -> ChatSessionResponse:
    try:
        return await read_session(npc_id, mark_read=mark_read)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/sessions/{npc_id}/messages", response_model=SendMessageResponse, response_model_exclude_none=True)
async def create_message(npc_id: str, payload: SendMessageRequest) -> SendMessageResponse:
    try:
        return await send_message(
            npc_id,
            payload.text.strip(),
            topic_post_id=payload.topic_post_id,
            topic_anchor_id=payload.topic_anchor_id,
        )
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/sessions/{npc_id}/messages/image", response_model=SendMessageResponse, response_model_exclude_none=True)
async def create_image_message(npc_id: str, payload: SendImageMessageRequest) -> SendMessageResponse:
    try:
        return await send_image_message(
            npc_id,
            caption=payload.caption,
            image_base64=payload.image_base64,
            image_content_type=payload.image_content_type,
            file_name=payload.file_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("", response_model=SendMessageResponse, response_model_exclude_none=True)
async def create_message_legacy(payload: ChatApiRequest) -> SendMessageResponse:
    try:
        return await send_message(
            payload.npc_id.strip(),
            payload.message.strip(),
            topic_post_id=payload.topic_post_id,
            topic_anchor_id=payload.topic_anchor_id,
        )
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/sessions/{npc_id}/messages/stream")
async def create_message_stream(npc_id: str, payload: SendMessageRequest) -> StreamingResponse:
    text = payload.text.strip()
    return StreamingResponse(
        _message_event_stream(
            npc_id,
            text,
            topic_post_id=payload.topic_post_id,
            topic_anchor_id=payload.topic_anchor_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/sessions/{npc_id}/messages/ack-visible", response_model=dict)
async def acknowledge_visible_messages(npc_id: str, payload: MessageAckRequest) -> dict:
    try:
        acknowledged = await acknowledge_npc_messages(npc_id, payload.message_ids)
        return {"acknowledged": acknowledged}
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/sessions/{npc_id}/messages/buffer", response_model=ChatSessionResponse, response_model_exclude_none=True)
async def buffer_message(npc_id: str, payload: SendMessageRequest) -> ChatSessionResponse:
    try:
        return await buffer_user_message(npc_id, payload.text.strip())
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/sessions/{npc_id}/messages/reply-recent", response_model=SendMessageResponse, response_model_exclude_none=True)
async def reply_recent_messages(npc_id: str) -> SendMessageResponse:
    try:
        return await reply_to_recent_user_event(npc_id, "[用户连续消息] 请回复最近尚未回应的聊天对象消息。")
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/sessions/{npc_id}/messages/image/buffer", response_model=ChatSessionResponse, response_model_exclude_none=True)
async def buffer_image_message(npc_id: str, payload: SendImageMessageRequest) -> ChatSessionResponse:
    try:
        return await buffer_user_image_message(
            npc_id,
            caption=payload.caption,
            image_base64=payload.image_base64,
            image_content_type=payload.image_content_type,
            file_name=payload.file_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/sessions/{npc_id}/referral/claim", response_model=ReferralUnlockResponse, response_model_exclude_none=True)
async def claim_session_referral(npc_id: str) -> ReferralUnlockResponse:
    try:
        return await claim_referral(npc_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.get("/sessions/{npc_id}/poll", response_model=ChatSessionResponse, response_model_exclude_none=True)
async def poll_session(npc_id: str, mark_read: bool = True) -> ChatSessionResponse:
    try:
        return await read_session(npc_id, mark_read=mark_read)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.get("/history", response_model=ChatSessionResponse, response_model_exclude_none=True)
async def history(npc_id: str) -> ChatSessionResponse:
    try:
        return await read_session(npc_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.get("/sessions/{npc_id}/context-preview", response_model=ChatContextPreviewResponse)
async def context_preview(npc_id: str) -> ChatContextPreviewResponse:
    try:
        return await preview_chat_context(npc_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.get("/sessions/{npc_id}/strategist-context", response_model=StrategistContextPreviewResponse)
async def strategist_context_preview(npc_id: str) -> StrategistContextPreviewResponse:
    try:
        return await preview_strategist_context(npc_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.get("/media/{message_id}")
async def chat_media(message_id: str) -> FileResponse:
    try:
        content_type, file_path, filename = await get_chat_media_file(message_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc
    return FileResponse(path=file_path, media_type=content_type, filename=filename)


@router.get("/user-profile", response_model=UserProfileSnapshot)
async def user_profile() -> UserProfileSnapshot:
    try:
        data = await get_or_create_user_profile(DEFAULT_USER_ID)
        return UserProfileSnapshot(
            nickname=data.get("nickname", ""),
            gender=data.get("gender", ""),
            red_packet_balance=data.get("red_packet_balance", 888888.0),
        )
    except Exception as exc:
        logger.exception("user_profile_error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


class _RedPacketRequest(BaseModel):
    amount: float = Field(gt=0, le=200)
    blessing: str = Field(default="恭喜发财，大吉大利", min_length=1, max_length=100)


class UpdateUserProfileRequest(BaseModel):
    nickname: str | None = Field(default=None, max_length=64)
    gender: str | None = Field(default=None, max_length=16)


@router.put("/user-profile", response_model=UserProfileSnapshot)
async def update_user_profile_endpoint(payload: UpdateUserProfileRequest) -> UserProfileSnapshot:
    try:
        data = await update_user_profile(
            DEFAULT_USER_ID,
            nickname=payload.nickname,
            gender=payload.gender,
        )
        return UserProfileSnapshot(
            nickname=data.get("nickname", ""),
            gender=data.get("gender", ""),
            red_packet_balance=data.get("red_packet_balance", 888888.0),
        )
    except Exception as exc:
        logger.exception("update_user_profile_error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/sessions/{npc_id}/red-packet", response_model=dict)
async def send_red_packet(npc_id: str, payload: _RedPacketRequest) -> dict:
    try:
        return await send_red_packet_message(npc_id, amount=payload.amount, blessing=payload.blessing)
    except InsufficientBalanceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("send_red_packet_error npc_id=%s", npc_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/sessions/{npc_id}/red-packet/buffer", response_model=dict)
async def buffer_red_packet(npc_id: str, payload: _RedPacketRequest) -> dict:
    try:
        return await buffer_red_packet_message(npc_id, amount=payload.amount, blessing=payload.blessing)
    except InsufficientBalanceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("buffer_red_packet_error npc_id=%s", npc_id)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/sessions/{npc_id}/messages/{message_id}/claim-red-packet", response_model=dict)
async def claim_red_packet(npc_id: str, message_id: str) -> dict:
    try:
        return await claim_red_packet_message(npc_id, message_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _message_event_stream(
    npc_id: str,
    text: str,
    *,
    topic_post_id: str = "",
    topic_anchor_id: str = "",
) -> AsyncIterator[str]:
    try:
        async for item in stream_message_events(
            npc_id,
            text,
            topic_post_id=topic_post_id,
            topic_anchor_id=topic_anchor_id,
        ):
            yield _sse_event(item["event"], item["data"])
            if item["event"] == "reply_delta":
                await asyncio.sleep(0)
    except Exception as exc:
        logger.exception("chat_stream_error npc_id=%s", npc_id)
        message = exc.detail if isinstance(exc, ServiceError) else str(exc)
        yield _sse_event("error", {"message": message})


def _sse_event(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _to_http_exception(error: ServiceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.detail)
