from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.services.analytics_service import track_event


class AnalyticsServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_track_event_returns_event_id_when_repository_succeeds(self) -> None:
        with patch(
            "app.services.analytics_service.analytics_repository.record_analytics_event",
            new=AsyncMock(return_value="evt-1"),
        ), patch(
            "app.services.analytics_service.update_recommendation_feedback", new=AsyncMock()
        ):
            result = await track_event(
                event_type="channel_view",
                npc_id="linyue",
                session_id="sess-1",
                payload={"duration_ms": 3200},
            )

        self.assertTrue(result.accepted)
        self.assertEqual(result.event_id, "evt-1")

    async def test_track_event_updates_recommendation_feedback_for_positive_event(self) -> None:
        with patch(
            "app.services.analytics_service.analytics_repository.record_analytics_event",
            new=AsyncMock(return_value="evt-2"),
        ), patch(
            "app.services.analytics_service.update_recommendation_feedback", new=AsyncMock()
        ) as update_feedback:
            result = await track_event(
                event_type="shake_greet",
                npc_id="suhe",
                session_id="sess-2",
                payload={"recommendation_log_id": "rec-1"},
            )

        self.assertTrue(result.accepted)
        update_feedback.assert_awaited_once_with(
            log_id="rec-1",
            user_id="guest-local",
            npc_id="suhe",
            feedback_status="positive",
        )

    async def test_track_event_is_best_effort_when_repository_fails(self) -> None:
        with patch(
            "app.services.analytics_service.analytics_repository.record_analytics_event",
            new=AsyncMock(side_effect=RuntimeError("db down")),
        ), patch(
            "app.services.analytics_service.update_recommendation_feedback", new=AsyncMock()
        ):
            result = await track_event(
                event_type="channel_view",
                npc_id="linyue",
                session_id="sess-1",
                payload={"duration_ms": 3200},
            )

        self.assertFalse(result.accepted)
        self.assertEqual(result.event_id, "")
