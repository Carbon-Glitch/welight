from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.chat import ContactSummary, ProactiveSnapshot  # noqa: E402
from app.services.initiative_service import check_initiative_threads  # noqa: E402


class InitiativeServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_check_initiative_threads_filters_to_pending_or_unread(self) -> None:
        contacts = [
            ContactSummary(
                id="chenpi",
                name="陈皮",
                role="大学损友",
                mood="🔥",
                avatar_url="",
                unread=0,
                relationship_label="熟人区的护短损友",
                relationship_stage_code="steady_friend",
                relationship_stage="熟人区的护短损友",
                last_message="",
                online_status="在线",
                response_hint="",
            ),
            ContactSummary(
                id="linyue",
                name="林悦",
                role="大学暧昧",
                mood="☁️",
                avatar_url="",
                unread=2,
                relationship_label="克制慢热的暧昧对象",
                relationship_stage_code="careful_flirt",
                relationship_stage="克制慢热的暧昧对象",
                last_message="",
                online_status="在线",
                response_hint="",
            ),
        ]

        async def proactive_side_effect(npc_id: str) -> ProactiveSnapshot:
            if npc_id == "chenpi":
                return ProactiveSnapshot(
                    mode="PROACTIVE",
                    has_pending=True,
                    next_message_preview="回来聊聊",
                    next_due_in_seconds=120,
                    scheduled_at="2026-05-12T12:00:00+08:00",
                    delivered_count=0,
                )
            return ProactiveSnapshot(mode="IDLE", has_pending=False, delivered_count=0)

        with patch("app.services.initiative_service.list_contacts", new=AsyncMock(return_value=contacts)), patch(
            "app.services.initiative_service.get_proactive_snapshot",
            new=AsyncMock(side_effect=proactive_side_effect),
        ):
            result = await check_initiative_threads()

        self.assertEqual(result.total_threads, 2)
        self.assertEqual(result.pending_threads, 1)
        self.assertEqual(result.unread_threads, 1)
        self.assertEqual(result.threads[0].contact.id, "chenpi")
