from __future__ import annotations

from fastapi import APIRouter

from app.schemas.initiative import InitiativeCheckResponse
from app.services.initiative_service import check_initiative_threads

router = APIRouter(prefix="/initiative", tags=["initiative"])


@router.get("/check", response_model=InitiativeCheckResponse)
async def check() -> InitiativeCheckResponse:
    return await check_initiative_threads()
