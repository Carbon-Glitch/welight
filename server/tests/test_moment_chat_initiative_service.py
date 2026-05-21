from __future__ import annotations

import tests.conftest  # noqa: F401

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.schemas.social_memory import ChatInitiativeResult
from app.services.moment_chat_initiative_service import (
    _evaluate_chat_initiative,
    schedule_user_post_chat_initiatives,
)


class MomentChatInitiativeServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_evaluate_declines_when_llm_says_no(self) -> None:
        with patch(
            "app.services.moment_chat_initiative_service.llm_adapter.agenerate_structured_json",
            new=AsyncMock(return_value={"should_open_chat": False, "reason": "不熟"}),
        ):
            decision = await _evaluate_chat_initiative(
                npc_id="linwan",
                npc_name="林晚",
                user_nickname="我",
                post_content="海边日落",
                location_hint="",
                relationship_stage="初识",
                relationship_summary="",
            )
        self.assertFalse(decision.should_open_chat)

    async def test_evaluate_accepts_structured_result(self) -> None:
        payload = ChatInitiativeResult(
            should_open_chat=True,
            reason="动态有共鸣",
            opener_hint="你那张海边的照片，光线好温柔",
            delay_minutes=5,
        ).model_dump()
        with patch(
            "app.services.moment_chat_initiative_service.llm_adapter.agenerate_structured_json",
            new=AsyncMock(return_value=payload),
        ):
            decision = await _evaluate_chat_initiative(
                npc_id="linwan",
                npc_name="林晚",
                user_nickname="我",
                post_content="海边日落",
                location_hint="厦门",
                relationship_stage="暧昧",
                relationship_summary="常聊展览",
            )
        self.assertTrue(decision.should_open_chat)
        self.assertIn("海边", decision.opener_hint)

    async def test_schedule_skips_when_post_missing(self) -> None:
        session = AsyncMock()
        session.scalar = AsyncMock(return_value=None)
        session_cm = MagicMock()
        session_cm.__aenter__ = AsyncMock(return_value=session)
        session_cm.__aexit__ = AsyncMock(return_value=None)
        factory = MagicMock(return_value=session_cm)
        with patch(
            "app.services.moment_chat_initiative_service.db_core.get_session_factory",
            return_value=factory,
        ):
            await schedule_user_post_chat_initiatives("missing-post")
        session.scalar.assert_awaited()


if __name__ == "__main__":
    unittest.main()
