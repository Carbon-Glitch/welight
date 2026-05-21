from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.admin import (
    AdminFeedBatchResponse,
    AdminNpcDashboardResponse,
    AdminNpcOverview,
    AdminNpcRow,
    AdminRecommendationExecutionResponse,
    BackfillNpcAvatarsRequest,
    GenerateNpcRequest,
    ToggleNpcChannelRequest,
)
from app.schemas.channel import ChannelPostResponse
from app.services.admin_channel_service import (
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
from app.services.channel_feed_service import queue_daily_feed_batch
from app.services.recommendation_execution_service import execute_recommendation_flow

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/npc-dashboard", response_model=AdminNpcDashboardResponse)
async def npc_dashboard() -> AdminNpcDashboardResponse:
    return await _build_dashboard_response()


@router.post("/npcs/generate", response_model=AdminNpcDashboardResponse)
async def generate_npcs(payload: GenerateNpcRequest) -> AdminNpcDashboardResponse:
    await generate_admin_npcs(payload.count)
    return await _build_dashboard_response()


@router.post("/npcs/avatars/backfill", response_model=AdminNpcDashboardResponse)
async def backfill_npc_avatars(payload: BackfillNpcAvatarsRequest) -> AdminNpcDashboardResponse:
    await backfill_all_npc_avatars(only_missing=payload.only_missing)
    return await _build_dashboard_response()


@router.post("/channel/refresh", response_model=list[ChannelPostResponse])
async def refresh_channel_posts() -> list[ChannelPostResponse]:
    return await refresh_admin_channel_posts()


@router.post("/channel/feed-batch", response_model=AdminFeedBatchResponse)
async def queue_feed_batch() -> AdminFeedBatchResponse:
    queue_ids = await queue_daily_feed_batch()
    return AdminFeedBatchResponse(queued_count=len(queue_ids), queue_ids=queue_ids)


@router.post("/recommendations/execute", response_model=AdminRecommendationExecutionResponse)
async def run_recommendation_flow() -> AdminRecommendationExecutionResponse:
    result = await execute_recommendation_flow()
    return AdminRecommendationExecutionResponse(
        npc_id=result.recommendation.decision.npc_id,
        strategy=result.recommendation.strategy,
        teaser_queue_id=result.teaser_queue_id,
        contact_queue_id=result.contact_queue_id,
        teaser_scheduled_for=result.teaser_scheduled_for,
        contact_scheduled_for=result.contact_scheduled_for,
    )


@router.post("/npcs/{npc_id}/channel-freeze", response_model=AdminNpcRow)
async def toggle_npc_channel(npc_id: str, payload: ToggleNpcChannelRequest) -> AdminNpcRow:
    try:
        await set_channel_npc_frozen(npc_id, payload.frozen)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="NPC not found.") from exc

    row = next((item for item in await list_admin_npc_rows() if item["id"] == npc_id), None)
    if row is None:
        raise HTTPException(status_code=404, detail="NPC not found.")
    return AdminNpcRow(**row)


async def _build_dashboard_response() -> AdminNpcDashboardResponse:
    return AdminNpcDashboardResponse(
        overview=AdminNpcOverview(
            total_npcs=await total_contacts_count(),
            generated_npcs=await generated_contacts_count(),
            unlocked_npcs=await unlocked_contacts_count(),
            frozen_channel_npcs=frozen_channel_npcs_count(),
            total_channel_posts=await total_channel_posts_count(),
        ),
        npcs=[AdminNpcRow(**row) for row in await list_admin_npc_rows()],
        recent_posts=(await list_channel_posts())[:8],
    )
