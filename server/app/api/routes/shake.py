from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.shake import ShakeGreetRequest, ShakeGreetResponse, ShakeMatchResponse, ShakeSkipRequest
from app.services.errors import ServiceError
from app.services.shake_service import greet_shake_npc, match_shake_npc, skip_shake_npc

router = APIRouter(prefix="/shake", tags=["shake"])


@router.post("/match", response_model=ShakeMatchResponse)
async def match() -> ShakeMatchResponse:
    try:
        return await match_shake_npc()
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/skip", response_model=ShakeMatchResponse)
async def skip(payload: ShakeSkipRequest) -> ShakeMatchResponse:
    try:
        return await skip_shake_npc(payload.previous_npc_id.strip())
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.post("/greet", response_model=ShakeGreetResponse)
async def greet(payload: ShakeGreetRequest) -> ShakeGreetResponse:
    try:
        return await greet_shake_npc(payload.npc_id.strip())
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


def _to_http_exception(error: ServiceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.detail)
