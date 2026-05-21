from __future__ import annotations

import sys
import types
import unittest
from datetime import datetime, timezone
from importlib.machinery import ModuleSpec
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)


def _close_background_task(coro):
    coro.close()
    return MagicMock()


from app.schemas.channel import ChannelPostCreateRequest, ChannelPostImageInput  # noqa: E402
from app.services.channel_post_mapper import build_visible_signal_summary, is_user_post  # noqa: E402
from app.services.channel_user_post_service import create_user_channel_post, pick_unlocked_relationships_for_reaction  # noqa: E402
from app.services.errors import ConflictError  # noqa: E402


class UserChannelPostTests(unittest.IsolatedAsyncioTestCase):
    def test_is_user_post_detects_author(self) -> None:
        record = SimpleNamespace(
            author_npc_id="user",
            npc_id="user",
            source="user_post",
            payload_json={"author_type": "user"},
            content="今天天气不错",
            image_url="",
        )
        self.assertTrue(is_user_post(record))

    def test_visible_signal_summary_prefixes_user_post(self) -> None:
        record = SimpleNamespace(
            author_npc_id="user",
            npc_id="user",
            source="user_post",
            payload_json={"location_hint": "厦门"},
            content="海边散步",
            image_url="",
        )
        summary = build_visible_signal_summary(record, user_nickname="小明")
        self.assertIn("【用户朋友圈】", summary)
        self.assertIn("海边散步", summary)

    async def test_create_user_post_rejects_empty_payload(self) -> None:
        with self.assertRaises(ValueError):
            await create_user_channel_post(ChannelPostCreateRequest(content="", images=[]))

    async def test_create_user_post_persists_and_returns_nickname(self) -> None:
        record = SimpleNamespace(
            id="post-1",
            user_id="guest-local",
            npc_id="user",
            author_npc_id="user",
            source="user_post",
            visibility="public",
            emotion="",
            content="测试文案",
            content_type="text",
            teaser="",
            asset_emoji="",
            asset_label="",
            asset_tone="",
            image_url="",
            image_prompt="",
            unlock_npc_id="",
            reactions_json=[],
            payload_json={"author_type": "user", "comments": [], "image_urls": []},
            published_at=datetime(2026, 5, 19, 12, 0, tzinfo=timezone.utc),
            created_at=datetime(2026, 5, 19, 12, 0, tzinfo=timezone.utc),
        )
        mock_session = MagicMock()
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()

        mock_factory = MagicMock()
        mock_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_factory.return_value.__aexit__ = AsyncMock(return_value=None)

        with patch("app.services.channel_user_post_service.db_core.get_session_factory", return_value=mock_factory), patch(
            "app.services.channel_user_post_service.get_or_create_user_profile",
            new=AsyncMock(return_value={"nickname": "测试用户", "gender": "男"}),
        ), patch(
            "app.services.channel_user_post_service.store_feed_images",
            return_value=[],
        ), patch(
            "app.services.channel_user_post_service.cleanup_feed_images",
        ), patch(
            "app.services.channel_user_post_service.asyncio.create_task",
            side_effect=_close_background_task,
        ) as create_task, patch(
            "app.services.channel_feed_service.feed_post_record_to_response",
            new=AsyncMock(
                return_value=SimpleNamespace(
                    id="post-1",
                    author="测试用户",
                    author_npc_id="user",
                    greet_label="",
                )
            ),
        ) as to_response:
            result = await create_user_channel_post(ChannelPostCreateRequest(content="测试文案", images=[]))

        self.assertEqual(result.author, "测试用户")
        self.assertEqual(create_task.call_count, 3)
        scheduled_coroutines = {
            getattr(call.args[0], "cr_code").co_name
            for call in create_task.call_args_list
            if call.args and getattr(call.args[0], "cr_code", None) is not None
        }
        self.assertEqual(
            scheduled_coroutines,
            {
                "_schedule_user_post_npc_reactions",
                "schedule_post_ingest",
                "schedule_user_post_chat_initiatives",
            },
        )
        to_response.assert_awaited_once()

    async def test_greet_user_post_raises_conflict(self) -> None:
        from app.services.character_runtime import greet_from_channel_post  # noqa: E402

        user_record = SimpleNamespace(
            id="u-post",
            user_id="guest-local",
            npc_id="user",
            author_npc_id="user",
            unlock_npc_id="",
            source="user_post",
            payload_json={"author_type": "user"},
        )
        mock_session = MagicMock()
        mock_session.scalar = AsyncMock(return_value=user_record)
        mock_factory = MagicMock()
        mock_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_factory.return_value.__aexit__ = AsyncMock(return_value=None)

        with patch("app.services.character_runtime.db_core.get_session_factory", return_value=mock_factory):
            with self.assertRaises(ConflictError):
                await greet_from_channel_post("u-post")

    async def test_pick_unlocked_relationships_orders_by_affinity(self) -> None:
        rel_a = SimpleNamespace(npc_id="a", relationship_stage_code="early", affinity=0.9, trust=0.5)
        rel_b = SimpleNamespace(npc_id="b", relationship_stage_code="early", affinity=0.3, trust=0.9)
        mock_session = MagicMock()
        mock_session.scalars = AsyncMock(return_value=SimpleNamespace(all=lambda: [rel_a, rel_b]))
        mock_factory = MagicMock()
        mock_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
        mock_factory.return_value.__aexit__ = AsyncMock(return_value=None)

        with patch("app.services.channel_user_post_service.db_core.get_session_factory", return_value=mock_factory):
            picked = await pick_unlocked_relationships_for_reaction(limit=2)

        self.assertEqual(picked[0].npc_id, "a")
