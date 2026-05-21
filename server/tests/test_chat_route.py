from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.api.routes.chat import buffer_red_packet, poll_session, send_red_packet, session
from app.schemas.chat import ChatSessionResponse, ContactSummary, MemorySnapshot, RelationshipSnapshot, SecretStateSnapshot


def _session_stub() -> ChatSessionResponse:
    return ChatSessionResponse(
        contact=ContactSummary(
            id="chenpi",
            name="陈皮",
            role="大学损友",
            unread=0,
            relationship_label="熟人区的护短损友",
            relationship_stage_code="steady_friend",
            online_status="夜里更容易在线",
        ),
        current_time="2026/05/13 周三 22:48",
        messages=[],
        relationship=RelationshipSnapshot(
            stage_code="steady_friend",
            stage_label="熟人区的护短损友",
            summary="你们已经在熟人区里。",
        ),
        memory=MemorySnapshot(summary="TA 记得你最近带着工作压力来找他。"),
        secret_state=SecretStateSnapshot(active_hints=[], revealed_secrets=[]),
    )


class ChatRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_session_defaults_to_mark_read(self) -> None:
        with patch("app.api.routes.chat.read_session", new=AsyncMock(return_value=_session_stub())) as mock_read_session:
            result = await session("chenpi")

        self.assertEqual(result.contact.id, "chenpi")
        mock_read_session.assert_awaited_once_with("chenpi", mark_read=True)

    async def test_session_allows_passive_sync_without_mark_read(self) -> None:
        with patch("app.api.routes.chat.read_session", new=AsyncMock(return_value=_session_stub())) as mock_read_session:
            result = await session("chenpi", mark_read=False)

        self.assertEqual(result.contact.id, "chenpi")
        mock_read_session.assert_awaited_once_with("chenpi", mark_read=False)

    async def test_poll_route_forwards_mark_read_flag(self) -> None:
        with patch("app.api.routes.chat.read_session", new=AsyncMock(return_value=_session_stub())) as mock_read_session:
            result = await poll_session("chenpi", mark_read=False)

        self.assertEqual(result.contact.id, "chenpi")
        mock_read_session.assert_awaited_once_with("chenpi", mark_read=False)

    async def test_red_packet_route_triggers_npc_reply_generation(self) -> None:
        response = {"message": {"id": "rp1"}, "balance_after": 777.0, "session": _session_stub().model_dump(mode="json")}
        with patch("app.api.routes.chat.send_red_packet_message", new=AsyncMock(return_value=response)) as send_packet:
            result = await send_red_packet("chenpi", type("Payload", (), {"amount": 20, "blessing": "收着"})())

        self.assertEqual(result["balance_after"], 777.0)
        send_packet.assert_awaited_once_with("chenpi", amount=20, blessing="收着")
        self.assertIn("session", result)

    async def test_buffer_red_packet_route_does_not_trigger_npc_reply_generation(self) -> None:
        response = {"message": {"id": "rp1"}, "balance_after": 777.0, "session": _session_stub().model_dump(mode="json")}
        with patch("app.api.routes.chat.buffer_red_packet_message", new=AsyncMock(return_value=response)) as buffer_packet:
            result = await buffer_red_packet("chenpi", type("Payload", (), {"amount": 20, "blessing": "收着"})())

        self.assertEqual(result["balance_after"], 777.0)
        self.assertIn("session", result)
        buffer_packet.assert_awaited_once_with("chenpi", amount=20, blessing="收着")
