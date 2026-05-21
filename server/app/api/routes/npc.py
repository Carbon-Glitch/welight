from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.chat import ContactSummary
from app.schemas.npc import NpcProfileResponse, NpcRelationshipProfileResponse
from app.services.errors import ServiceError
from app.services.npc_service import get_npc_detail, get_npc_relationship_profile, list_unlocked_npcs

router = APIRouter(prefix="/npcs", tags=["npcs"])


@router.get("", response_model=list[ContactSummary])
async def list_npcs() -> list[ContactSummary]:
    return await list_unlocked_npcs()


@router.get("/{npc_id}", response_model=NpcProfileResponse, response_model_exclude_none=True)
async def npc_detail(npc_id: str) -> NpcProfileResponse:
    try:
        return await get_npc_detail(npc_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


@router.get("/{npc_id}/profile", response_model=NpcRelationshipProfileResponse, response_model_exclude_none=True)
async def npc_profile(npc_id: str) -> NpcRelationshipProfileResponse:
    try:
        return await get_npc_relationship_profile(npc_id)
    except ServiceError as exc:
        raise _to_http_exception(exc) from exc


def _to_http_exception(error: ServiceError) -> HTTPException:
    return HTTPException(status_code=error.status_code, detail=error.detail)
