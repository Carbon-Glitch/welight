from __future__ import annotations

import tests.conftest  # noqa: F401

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.schemas.social_memory import MomentOpportunityResult
from app.services.chat_runtime_types import GeneratedTurn
from app.services.moment_opportunity_service import (
    OPPORTUNITY_CONFIDENCE_THRESHOLD,
    maybe_schedule_moment_from_opportunity,
)
from app.services.channel_feed_service import _should_notify_chat_hint


class MomentOpportunityServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_skips_when_inline_moment_trigger_present(self) -> None:
        turn = GeneratedTurn(
            text="",
            reaction_text="",
            provider="openrouter",
            model="test",
            used_tools=[],
            metadata={"moment_triggers": [{"moment_hint": "海边"}]},
        )
        with patch("app.services.moment_opportunity_service.llm_adapter.agenerate_structured_json", new=AsyncMock()) as mock_llm:
            await maybe_schedule_moment_from_opportunity("linwan", "你好", turn)
            mock_llm.assert_not_called()

    async def test_schedules_when_confident(self) -> None:
        turn = GeneratedTurn(text="嗯", reaction_text="", provider="openrouter", model="test", used_tools=[], metadata={})
        decision = MomentOpportunityResult(
            should_schedule_moment=True,
            confidence=OPPORTUNITY_CONFIDENCE_THRESHOLD + 0.1,
            moment_type="private_feeling",
            reason="聊得很投入",
            content_background={
                "source": "chat_milestone",
                "chat_summary": "展览后的安静",
                "posting_goal": "发一条不点名但能读懂的朋友圈",
                "avoid": ["直白告白"],
            },
            cooldown_key="after_exhibition",
        )
        with (
            patch("app.services.moment_opportunity_service.get_contact", new=AsyncMock(return_value=MagicMock(id="linwan", name="林晚"))),
            patch("app.services.moment_opportunity_service.build_session", new=AsyncMock(return_value=MagicMock(
                relationship=MagicMock(stage_label="暧昧", summary=""),
                memory=MagicMock(ta_perception="", memory_entries=[]),
                messages=[],
            ))),
            patch(
                "app.services.moment_opportunity_service.llm_adapter.agenerate_structured_json",
                new=AsyncMock(return_value=decision.model_dump()),
            ),
            patch(
                "app.services.moment_opportunity_service.schedule_moment_task",
                new=AsyncMock(return_value="task-1"),
            ) as schedule_mock,
        ):
            await maybe_schedule_moment_from_opportunity("linwan", "今天展览很好看", turn)
            schedule_mock.assert_awaited_once()
            self.assertEqual(schedule_mock.await_args.kwargs["source"], "chat_milestone")

    def test_notify_chat_hint_flag(self) -> None:
        self.assertTrue(
            _should_notify_chat_hint({"content_background": {"source": "chat_milestone", "chat_summary": "x"}})
        )
        self.assertFalse(_should_notify_chat_hint({"content_background": {"source": "other"}}))


if __name__ == "__main__":
    unittest.main()
