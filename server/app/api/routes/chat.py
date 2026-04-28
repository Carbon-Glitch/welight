from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.schemas.chat import (
    ChatSessionResponse,
    ContactSummary,
    ReferralUnlockResponse,
    SendMessageRequest,
    SendMessageResponse,
)
from app.services.chat_service import claim_referral, list_contacts, read_session, send_message, stream_message_events

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/contacts", response_model=list[ContactSummary])
async def contacts() -> list[ContactSummary]:
    return await list_contacts()


@router.get("/sessions/{npc_id}", response_model=ChatSessionResponse)
async def session(npc_id: str) -> ChatSessionResponse:
    return await read_session(npc_id)


@router.post("/sessions/{npc_id}/messages", response_model=SendMessageResponse)
async def create_message(npc_id: str, payload: SendMessageRequest) -> SendMessageResponse:
    return await send_message(npc_id, payload.text.strip())


@router.post("/sessions/{npc_id}/messages/stream")
async def create_message_stream(npc_id: str, payload: SendMessageRequest) -> StreamingResponse:
    text = payload.text.strip()
    return StreamingResponse(
        _message_event_stream(npc_id, text),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/sessions/{npc_id}/referral/claim", response_model=ReferralUnlockResponse)
async def claim_session_referral(npc_id: str) -> ReferralUnlockResponse:
    return await claim_referral(npc_id)


@router.get("/sessions/{npc_id}/poll", response_model=ChatSessionResponse)
async def poll_session(npc_id: str) -> ChatSessionResponse:
    return await read_session(npc_id)


async def _message_event_stream(npc_id: str, text: str) -> AsyncIterator[str]:
    yield _sse_event("ack", {"npc_id": npc_id, "text": text})

    try:
        async for item in stream_message_events(npc_id, text):
            yield _sse_event(item["event"], item["data"])
            if item["event"] == "typing":
                wait_ms = int(item["data"].get("wait_ms", 0))
                if wait_ms > 0:
                    await asyncio.sleep(wait_ms / 1000)
            elif item["event"] == "reply_delta":
                await asyncio.sleep(0)
    except Exception as exc:
        yield _sse_event("error", {"message": str(exc)})


def _sse_event(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
