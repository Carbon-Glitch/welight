from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.core.config import get_settings
from app.schemas.chat import ChatSessionResponse, ContactSummary, MemorySnapshot, RelationshipSnapshot, SecretStateSnapshot
from app.services.chat_service import GeneratedTurn, send_message


class ChatServiceV2Tests(unittest.IsolatedAsyncioTestCase):
    async def test_send_message_returns_new_contract_without_legacy_modes(self) -> None:
        session = ChatSessionResponse(
            contact=ContactSummary(
                id="chenpi",
                name="陈皮",
                role="大学损友",
                unread=0,
                relationship_label="熟人区的护短损友",
                relationship_stage_code="steady_friend",
                last_message="行啊，那你先讲讲今天到底被谁气到了。",
                online_status="夜里更容易在线",
            ),
            current_time="2026/05/11 周一 22:48",
            messages=[],
            relationship=RelationshipSnapshot(
                stage_code="steady_friend",
                stage_label="熟人区的护短损友",
                summary="你们已经在熟人区里。",
            ),
            memory=MemorySnapshot(summary="TA 记得你最近带着工作压力来找他。"),
            secret_state=SecretStateSnapshot(active_hints=[], revealed_secrets=[]),
        )
        with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
            "app.services.chat_service.append_user_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(return_value=GeneratedTurn(provider="doubao", model="doubao-seed-character-251128", text="行，你先把最烦那段说清楚。", used_tools=["send_sticker"])),
        ), patch(
            "app.services.chat_service.refresh_memory",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service.maybe_schedule_proactive_message",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service._generate_and_store_next_step_advice_for_turn",
            new=AsyncMock(return_value=None),
        ), patch(
            "app.services.chat_service._schedule_post_turn_tasks",
        ), patch(
            "app.services.chat_service.append_npc_message",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service.build_session",
            new=AsyncMock(return_value=session),
        ):
            result = await send_message("chenpi", "我今天真的有点烦。")

        self.assertEqual(result.source, "doubao")
        self.assertEqual(result.model, "doubao-seed-character-251128")
        self.assertEqual(result.used_tools, ["send_sticker"])
        self.assertEqual(result.session.relationship.stage_label, "熟人区的护短损友")
        self.assertFalse(hasattr(result, "response_mode"))

    async def test_single_agent_mode_skips_strategist(self) -> None:
        settings = get_settings()
        snapshot = settings.chat_agent_mode
        settings.chat_agent_mode = "single"
        session = ChatSessionResponse(
            contact=ContactSummary(
                id="chenpi",
                name="陈皮",
                role="大学损友",
                unread=0,
                relationship_label="熟人区的护短损友",
                relationship_stage_code="steady_friend",
                last_message="行啊，那你先讲讲今天到底被谁气到了。",
                online_status="夜里更容易在线",
            ),
            current_time="2026/05/11 周一 22:48",
            messages=[],
            relationship=RelationshipSnapshot(
                stage_code="steady_friend",
                stage_label="熟人区的护短损友",
                summary="你们已经在熟人区里。",
            ),
            memory=MemorySnapshot(summary="TA 记得你最近带着工作压力来找他。"),
            secret_state=SecretStateSnapshot(active_hints=[], revealed_secrets=[]),
        )
        try:
            with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
                "app.services.chat_service.append_user_message", new=AsyncMock()
            ), patch(
                "app.services.chat_service._prepare_turn_generation",
                new=AsyncMock(return_value=GeneratedTurn(provider="openrouter", model="deepseek/deepseek-v4-pro", text="先把最烦的那段说完。\n我在。", used_tools=[])),
            ) as prepare_turn, patch(
                "app.services.chat_service._generate_and_store_next_step_advice_for_turn",
                new=AsyncMock(),
            ) as strategist, patch(
                "app.services.chat_service.refresh_memory",
                new=AsyncMock(),
            ), patch(
                "app.services.chat_service.maybe_schedule_proactive_message",
                new=AsyncMock(),
            ), patch(
                "app.services.chat_service._schedule_post_turn_tasks",
            ), patch(
                "app.services.chat_service.append_npc_message",
                new=AsyncMock(),
            ), patch(
                "app.services.chat_service.build_session",
                new=AsyncMock(return_value=session),
            ):
                result = await send_message("chenpi", "我今天真的有点烦。")
        finally:
            settings.chat_agent_mode = snapshot

        strategist.assert_not_called()
        self.assertEqual(result.source, "openrouter")
        self.assertEqual(result.model, "deepseek/deepseek-v4-pro")
        self.assertEqual(prepare_turn.await_args.kwargs["next_step_advice"], None)
