from __future__ import annotations

import sys
import types
import unittest
from datetime import datetime, timezone
from importlib.machinery import ModuleSpec
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.channel import ChannelPostResponse  # noqa: E402
from app.services.channel_feed_service import _generate_moment_payload, ensure_daily_moment_candidates, list_channel_feed, schedule_moment_task  # noqa: E402


class ChannelFeedServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_schedule_moment_task_registers_publish_job(self) -> None:
        with patch("app.services.channel_feed_service.get_contact", new=AsyncMock()), patch(
            "app.services.channel_feed_service._moment_task_schedule_allowed",
            new=AsyncMock(return_value=(True, "")),
        ), patch(
            "app.services.channel_feed_service.channel_feed_repository.enqueue_moment_task",
            new=AsyncMock(return_value="task-1"),
        ) as enqueue_task, patch(
            "app.services.channel_feed_service._enqueue_moment_publish_job",
            new=AsyncMock(),
        ) as enqueue_publish:
            task_id = await schedule_moment_task(
                npc_id="linyue",
                trigger_event="用户表白后适合安排朋友圈任务",
                publish_window_minutes=[30, 60],
            )

        self.assertEqual(task_id, "task-1")
        enqueue_task.assert_awaited_once()
        enqueue_publish.assert_awaited_once()

    async def test_schedule_moment_task_returns_empty_when_scheduler_gate_skips(self) -> None:
        with patch("app.services.channel_feed_service.get_contact", new=AsyncMock()), patch(
            "app.services.channel_feed_service._moment_task_schedule_allowed",
            new=AsyncMock(return_value=(False, "npc_cooldown")),
        ), patch(
            "app.services.channel_feed_service.channel_feed_repository.enqueue_moment_task",
            new=AsyncMock(),
        ) as enqueue_task, patch(
            "app.services.channel_feed_service._enqueue_moment_publish_job",
            new=AsyncMock(),
        ) as enqueue_publish:
            task_id = await schedule_moment_task(
                npc_id="linyue",
                trigger_event="用户表白后适合安排朋友圈任务",
                publish_window_minutes=[30, 60],
            )

        self.assertEqual(task_id, "")
        enqueue_task.assert_not_awaited()
        enqueue_publish.assert_not_awaited()

    async def test_list_channel_feed_merges_persisted_and_runtime_posts(self) -> None:
        persisted_record = SimpleNamespace(
            id="feed-1",
            user_id="guest-local",
            npc_id="linyue",
            source="recommendation_teaser",
            visibility="public",
            emotion="☁️",
            content="她像是还有一句话没说完。",
            content_type="text",
            teaser="先共情再追问",
            asset_emoji="",
            asset_label="",
            asset_tone="gentle",
            image_url="",
            image_prompt="",
            unlock_npc_id="",
            reactions_json=[],
            payload_json={},
            published_at=datetime(2026, 5, 8, 12, 0, tzinfo=timezone.utc),
            created_at=datetime(2026, 5, 8, 12, 0, tzinfo=timezone.utc),
        )
        runtime_post = ChannelPostResponse(
            id="runtime-1",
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
        persisted_response = ChannelPostResponse(
            id="feed-1",
            author="林悦",
            author_npc_id="linyue",
            emotion="☁️",
            time="05-08 20:00",
            created_at="2026-05-08T12:00:00+00:00",
            content="她像是还有一句话没说完。",
            content_type="text",
            teaser="先共情再追问",
            reactions=[],
            is_contact_unlocked=True,
            greet_label="去私聊",
        )

        with patch(
            "app.services.channel_feed_service._spawn_feed_maintenance",
        ) as spawn_maintenance, patch(
            "app.services.channel_feed_service.channel_feed_repository.list_published_feed_posts",
            new=AsyncMock(return_value=[persisted_record]),
        ), patch(
            "app.services.channel_feed_service.list_runtime_channel_posts",
            new=AsyncMock(return_value=[runtime_post]),
        ), patch(
            "app.services.channel_feed_service._feed_post_record_to_response",
            new=AsyncMock(return_value=persisted_response),
        ):
            posts = await list_channel_feed()

        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[0].id, "feed-1")
        spawn_maintenance.assert_called_once_with(user_id="guest-local")

    async def test_ensure_daily_moment_candidates_delegates_to_queue_when_missing_seed(self) -> None:
        with patch(
            "app.services.channel_feed_service._daily_moment_candidates_already_seeded",
            new=AsyncMock(return_value=False),
        ), patch(
            "app.services.channel_feed_service.queue_daily_feed_batch",
            new=AsyncMock(return_value=["task-1", "task-2"]),
        ) as queue_daily:
            task_ids = await ensure_daily_moment_candidates(user_id="guest-local")

        self.assertEqual(task_ids, ["task-1", "task-2"])
        queue_daily.assert_awaited_once()

    async def test_generate_moment_payload_raises_when_required_images_fail(self) -> None:
        contact = SimpleNamespace(
            id="chenyu",
            name="陈屿",
            role="旅行专栏作者",
            social_presence="两性社交",
            visual_impression="海边公路、旧相机",
            asset_profile={"image_tone": "gentle", "avatar_url": ""},
        )
        session = SimpleNamespace(
            memory=SimpleNamespace(
                memory_entries=["最近聊过石塘的风。"],
                summary="有轻微关系暗线。",
                ta_perception="用户会接旅行话题。",
            ),
            relationship=SimpleNamespace(
                stage_label="有轻微关系暗线",
                summary="已建立良好基础"
            )
        )
        forge_result = {
            "candidate_events": [
                {
                    "event_id": "event_1",
                    "event_summary": "准备六月行程",
                    "causal_reasoning": "准备出行前的心情",
                    "involved_people": [],
                    "place_hint": "青岛",
                    "friction_or_turn": "行程落定",
                    "observable_details": ["桌面放着旧胶片相机和海边攻略"],
                    "display_potential": "生活品质",
                    "interaction_potential": "互动",
                    "relationship_echo": "",
                    "plausibility_note": "符合旅行专栏作者人设"
                }
            ]
        }
        event_result = {
            "event_type": "daily_life",
            "event_summary": "准备六月行程",
            "posting_motivation": "记录出行前的心情",
            "emotional_tone": "期待",
            "intended_audience": "public",
            "image_count": 1,
            "image_narrative_roles": ["object"],
            "suggested_image_count": 1,
            "npc_publish_intent": {"hidden_subtext": "", "relationship_signal": ""},
        }
        content_result = {
            "moment_copy": "六月的行程落定了。",
            "location_hint": "青岛",
            "images": [
                {
                    "image_type": "object",
                    "prompt_core": "桌面放着旧胶片相机和海边攻略",
                    "suggested_aspect_ratio": "1:1",
                    "resolution": "1k",
                    "use_npc_avatar_reference": False,
                }
            ],
        }

        with patch("app.services.channel_feed_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.channel_feed_service.build_session",
            new=AsyncMock(return_value=session),
        ), patch(
            "app.services.channel_feed_service.llm_adapter.agenerate_structured_json",
            new=AsyncMock(side_effect=[forge_result, event_result, content_result]),
        ), patch(
            "app.services.channel_feed_service.generate_and_store_images_batch",
            new=AsyncMock(side_effect=RuntimeError("image failed")),
        ):
            with self.assertRaises(RuntimeError):
                await _generate_moment_payload(
                    npc_id="chenyu",
                    source="close_contact",
                    scheduled_for=datetime(2026, 5, 18, 10, 0, tzinfo=timezone.utc),
                    task_payload={"trigger_event": "聊天触发", "posting_goal": "发一条带图朋友圈"},
                )

    def test_normalize_image_configs_respects_empty_list(self) -> None:
        from app.services.channel_feed_service import _normalize_image_configs
        
        # Test 1: Explicit empty list must return an empty list (0 images supported)
        result = _normalize_image_configs({"images": []}, fallback_count=1)
        self.assertEqual(result, [])

        # Test 2: Missing images key must fall back to fallback_count (defaulting to 1 image)
        result = _normalize_image_configs({}, fallback_count=1)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["role"], "scene_establishing")

        # Test 3: Standard multiple images must be preserved
        result = _normalize_image_configs({
            "images": [
                {"image_type": "person", "prompt_core": "person details"},
                {"image_type": "object", "prompt_core": "object details"},
            ]
        }, fallback_count=1)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["role"], "self_portrait")
        self.assertEqual(result[1]["role"], "object")

