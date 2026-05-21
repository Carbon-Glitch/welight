from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.channel import ChannelPostResponse  # noqa: E402
from app.services.admin_channel_service import _FROZEN_CHANNEL_NPC_IDS, list_admin_npc_rows, list_channel_posts, set_channel_npc_frozen  # noqa: E402


class ChannelAdminBehaviorTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        _FROZEN_CHANNEL_NPC_IDS.clear()

    async def test_list_channel_posts_returns_runtime_posts(self) -> None:
        runtime_post = ChannelPostResponse(
            id="feed-1",
            author="陈皮",
            author_npc_id="chenpi",
            emotion="🔥",
            time="刚刚",
            created_at="2026-05-08T11:00:00+00:00",
            content="测试动态",
            content_type="text",
            teaser="测试提示",
            reactions=[],
            is_contact_unlocked=True,
            greet_label="去私聊",
        )

        with patch(
            "app.services.admin_channel_service.list_runtime_channel_posts",
            new=AsyncMock(return_value=[runtime_post]),
        ):
            posts = await list_channel_posts()

        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].id, "feed-1")

    async def test_list_admin_npc_rows_exposes_management_flags(self) -> None:
        definition = {
            "id": "chenpi",
            "name": "陈皮",
            "occupation": "大学损友",
            "asset_profile_json": {"mood": "🔥", "response_hint": "接得住吐槽时会明显变得话多"},
            "availability_profile_json": {"reply_windows": [{"start": "19:00", "end": "02:00"}]},
            "metadata_json": {"generated_by": "admin"},
        }
        contact = types.SimpleNamespace(
            id="chenpi",
            name="陈皮",
            role="大学损友",
            avatar_url="",
            social_presence="嘴硬心软，吐槽里带点护短",
            interaction_style="先接情绪，再轻松回应。",
        )
        session = types.SimpleNamespace(
            relationship=types.SimpleNamespace(last_visible_status="在线"),
            contact=types.SimpleNamespace(last_message="行啊，那你先讲讲今天到底被谁气到了。"),
        )

        with patch("app.services.admin_channel_service.list_npc_definitions", new=AsyncMock(return_value=[definition])), patch(
            "app.services.admin_channel_service.list_contacts",
            new=AsyncMock(return_value=[types.SimpleNamespace(id="chenpi")]),
        ), patch(
            "app.services.admin_channel_service.get_contact",
            new=AsyncMock(return_value=contact),
        ), patch(
            "app.services.admin_channel_service.build_session",
            new=AsyncMock(return_value=session),
        ), patch(
            "app.services.admin_channel_service.list_channel_posts",
            new=AsyncMock(return_value=[]),
        ):
            await set_channel_npc_frozen("chenpi", True)
            rows = await list_admin_npc_rows()

        row = rows[0]
        self.assertTrue(row["is_unlocked"])
        self.assertTrue(row["is_generated"])
        self.assertTrue(row["is_channel_frozen"])
