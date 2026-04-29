from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.admin import (
    AdminNpcDashboardResponse,
    AdminNpcOverview,
    AdminNpcRow,
    BackfillNpcAvatarsRequest,
    GenerateNpcRequest,
    ToggleNpcChannelRequest,
)
from app.schemas.channel import ChannelPostResponse
from app.services.chat_store import (
    backfill_all_npc_avatars,
    frozen_channel_npcs_count,
    generate_admin_npcs,
    generated_contacts_count,
    list_admin_npc_rows,
    list_channel_posts,
    refresh_admin_channel_posts,
    set_channel_npc_frozen,
    total_channel_posts_count,
    total_contacts_count,
    unlocked_contacts_count,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/npc-dashboard", response_model=AdminNpcDashboardResponse)
def npc_dashboard() -> AdminNpcDashboardResponse:
    return _build_dashboard_response()


@router.post("/npcs/generate", response_model=AdminNpcDashboardResponse)
def generate_npcs(payload: GenerateNpcRequest) -> AdminNpcDashboardResponse:
    generate_admin_npcs(payload.count)
    return _build_dashboard_response()


@router.post("/npcs/avatars/backfill", response_model=AdminNpcDashboardResponse)
def backfill_npc_avatars(payload: BackfillNpcAvatarsRequest) -> AdminNpcDashboardResponse:
    backfill_all_npc_avatars(only_missing=payload.only_missing)
    return _build_dashboard_response()


@router.post("/channel/refresh", response_model=list[ChannelPostResponse])
def refresh_channel_posts() -> list[ChannelPostResponse]:
    return refresh_admin_channel_posts()


@router.post("/npcs/{npc_id}/channel-freeze", response_model=AdminNpcRow)
def toggle_npc_channel(npc_id: str, payload: ToggleNpcChannelRequest) -> AdminNpcRow:
    try:
        set_channel_npc_frozen(npc_id, payload.frozen)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="NPC not found.") from exc

    row = next((item for item in list_admin_npc_rows() if item["id"] == npc_id), None)
    if row is None:
        raise HTTPException(status_code=404, detail="NPC not found.")
    return AdminNpcRow(**row)


def _build_dashboard_response() -> AdminNpcDashboardResponse:
    return AdminNpcDashboardResponse(
        overview=AdminNpcOverview(
            total_npcs=total_contacts_count(),
            generated_npcs=generated_contacts_count(),
            unlocked_npcs=unlocked_contacts_count(),
            frozen_channel_npcs=frozen_channel_npcs_count(),
            total_channel_posts=total_channel_posts_count(),
        ),
        npcs=[AdminNpcRow(**row) for row in list_admin_npc_rows()],
        recent_posts=list_channel_posts()[:8],
    )
