from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.chat import ProactiveSnapshot
from app.schemas.initiative import InitiativeCheckResponse, InitiativeThreadResponse
from app.services.character_runtime import list_contacts
from app.services.scheduled_action_repository import delivered_proactive_action_count, get_pending_proactive_action


async def check_initiative_threads() -> InitiativeCheckResponse:
    contacts = await list_contacts()
    threads: list[InitiativeThreadResponse] = []
    pending_threads = 0
    unread_threads = 0

    for contact in contacts:
        proactive = await get_proactive_snapshot(contact.id)
        if not proactive.has_pending and contact.unread <= 0:
            continue
        if proactive.has_pending:
            pending_threads += 1
        if contact.unread > 0:
            unread_threads += 1
        threads.append(
            InitiativeThreadResponse(
                contact=contact,
                proactive=proactive,
                redirect_to=f"/chat/{contact.id}",
                unread_count=contact.unread,
            )
        )

    threads.sort(key=lambda item: (not item.proactive.has_pending, -item.unread_count, item.contact.name))
    return InitiativeCheckResponse(
        total_threads=len(threads),
        pending_threads=pending_threads,
        unread_threads=unread_threads,
        threads=threads,
    )


async def get_proactive_snapshot(npc_id: str) -> ProactiveSnapshot:
    pending = await get_pending_proactive_action(npc_id)
    delivered_count = await delivered_proactive_action_count(npc_id)
    if pending is None:
        return ProactiveSnapshot(
            mode="IDLE",
            has_pending=False,
            next_message_preview="",
            next_due_in_seconds=None,
            scheduled_at="",
            delivered_count=delivered_count,
        )

    scheduled_for = pending["scheduled_for"]
    now = datetime.now(timezone.utc)
    next_due_in_seconds = max(0, int((scheduled_for - now).total_seconds()))
    return ProactiveSnapshot(
        mode="PROACTIVE",
        has_pending=True,
        next_message_preview=str(pending.get("preview_text", "")),
        next_due_in_seconds=next_due_in_seconds,
        scheduled_at=scheduled_for.isoformat(),
        delivered_count=delivered_count,
    )
