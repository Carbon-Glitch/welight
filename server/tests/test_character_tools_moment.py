from __future__ import annotations

import json
import sys
import types
import unittest
from importlib.machinery import ModuleSpec
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.chat import ToolCapability  # noqa: E402
from app.services.character_tools import build_send_chat_message_tool_definition, build_tool_definitions, execute_tool_calls, is_valid_send_chat_message_tool_call  # noqa: E402


class CharacterToolsMomentTests(unittest.IsolatedAsyncioTestCase):
    def test_build_tool_definitions_includes_schedule_moment_task(self) -> None:
        defs = build_tool_definitions([ToolCapability(name="schedule_moment_task", label="安排朋友圈")])
        self.assertEqual(defs[0]["function"]["name"], "schedule_moment_task")

    def test_build_send_chat_message_tool_definition(self) -> None:
        definition = build_send_chat_message_tool_definition()

        self.assertEqual(definition["function"]["name"], "send_chat_message")
        self.assertIn("content_parts", definition["function"]["parameters"]["required"])

    def test_validates_send_chat_message_tool_call_arguments(self) -> None:
        valid_call = {
            "function": {
                "name": "send_chat_message",
                "arguments": json.dumps(
                    {
                        "content_parts": [{"type": "text", "text": "在。"}],
                        "delivery": {"mode": "immediate", "delay_seconds": 0, "reason": "reply"},
                        "intent": "answer",
                        "tone": "calm",
                        "state_delta_hint": "",
                    },
                    ensure_ascii=False,
                ),
            }
        }
        invalid_call = {
            "function": {
                "name": "send_chat_message",
                "arguments": json.dumps(
                    {
                        "content_parts": [{"type": "text", "text": "   "}],
                        "delivery": {"mode": "immediate", "delay_seconds": 0, "reason": "reply"},
                        "intent": "answer",
                        "tone": "calm",
                        "state_delta_hint": "",
                    },
                    ensure_ascii=False,
                ),
            }
        }

        self.assertTrue(is_valid_send_chat_message_tool_call(valid_call))
        self.assertFalse(is_valid_send_chat_message_tool_call(invalid_call))

    async def test_execute_tool_calls_schedules_moment_task(self) -> None:
        tool_calls = [
            {
                "function": {
                    "name": "schedule_moment_task",
                    "arguments": json.dumps(
                        {
                            "trigger_event": "用户表白后适合安排朋友圈任务",
                            "posting_goal": "展示克制心动",
                            "content_background": {"scene": "夜路", "subtext": "被触动但没点破"},
                            "publish_window_minutes": [30, 60],
                            "priority": 0.8,
                            "cooldown_key": "relationship_high_value_post",
                            "optional_background": ["夏天", "夜晚"],
                        },
                        ensure_ascii=False,
                    ),
                }
            }
        ]

        with patch("app.services.character_tools.schedule_moment_task", new=AsyncMock(return_value="task-1")):
            result = await execute_tool_calls("npc-1", tool_calls)

        self.assertIn("schedule_moment_task", result.used_tools)
        self.assertEqual(result.metadata["moment_task"]["task_id"], "task-1")

    async def test_execute_tool_calls_materializes_send_chat_message_text_parts(self) -> None:
        tool_calls = [
            {
                "function": {
                    "name": "send_chat_message",
                    "arguments": json.dumps(
                        {
                            "content_parts": [
                                {"type": "text", "text": "在。", "delay_ms": 0},
                                {"type": "text", "text": "你继续说。", "delay_ms": 700},
                            ],
                            "delivery": {"mode": "immediate", "delay_seconds": 0, "reason": "reply"},
                            "intent": "answer",
                            "tone": "calm",
                            "state_delta_hint": "user continues topic",
                        },
                        ensure_ascii=False,
                    ),
                }
            }
        ]

        result = await execute_tool_calls("npc-1", tool_calls)

        self.assertEqual(result.used_tools, ["send_chat_message"])
        self.assertEqual([dispatch.text for dispatch in result.dispatches], ["在。", "你继续说。"])
        self.assertTrue(result.metadata["ordered_plan"])
        self.assertEqual(result.metadata["ordered_dispatch_delays_ms"], [0, 700])
        self.assertEqual(result.metadata["chat_action"]["intent"], "answer")

    async def test_execute_tool_calls_searches_moments(self) -> None:
        post = types.SimpleNamespace(
            id="post-1",
            author="陈皮",
            author_npc_id="chenpi",
            content="昨晚出去吹了会儿风。",
            teaser="夜风",
            time="刚刚",
            created_at="2026-05-18T12:00:00+00:00",
            content_type="image",
            location_hint="码头",
            event_summary="夜晚散步",
            image_url="https://example.test/moment.jpg",
            image_urls=["https://example.test/moment.jpg", "https://example.test/moment-2.jpg"],
            image_prompt="海边码头夜色，风很大，手机随手拍",
            asset_label="夜色照片",
            asset_tone="quiet",
            payload={"image_prompts": ["海浪旁边的路灯和背影"]},
        )
        tool_calls = [
            {
                "id": "call_search",
                "function": {
                    "name": "search_moments",
                    "arguments": json.dumps(
                        {"query": "码头", "scope": "all_visible", "limit": 3, "reason": "用户问到朋友圈图片"},
                        ensure_ascii=False,
                    ),
                },
            }
        ]

        with patch("app.services.character_tools.list_channel_feed", new=AsyncMock(return_value=[post])):
            result = await execute_tool_calls("npc-1", tool_calls)

        self.assertEqual(result.used_tools, ["search_moments"])
        payload = json.loads(result.metadata["tool_results"][0]["content"])
        self.assertEqual(payload["moments"][0]["post_id"], "post-1")
        self.assertEqual(payload["moments"][0]["created_at"], "2026-05-18T12:00:00+00:00")
        self.assertIn("2026/05/18", payload["moments"][0]["time_context"])
        self.assertEqual(payload["moments"][0]["content_type"], "image")
        self.assertEqual(payload["moments"][0]["image_count"], 2)
        self.assertEqual(payload["moments"][0]["image_urls"][0], "https://example.test/moment.jpg")
        self.assertIn("海边码头夜色", payload["moments"][0]["image_prompt"])
        self.assertIn("海浪旁边的路灯", payload["moments"][0]["image_visual_summary"])
        self.assertEqual(payload["moments"][0]["asset_label"], "夜色照片")
        self.assertEqual(result.metadata["tool_results"][0]["tool_call_id"], "call_search")

    async def test_execute_tool_calls_creates_moment_post_task(self) -> None:
        tool_calls = [
            {
                "id": "call_create",
                "function": {
                    "name": "create_moment_post_task",
                    "arguments": json.dumps(
                        {
                            "topic": "雨夜加班",
                            "copy_intent": "记录一点疲惫但不卖惨",
                            "media_intent": "办公室窗外雨夜",
                            "publish_timing": "delayed",
                            "reason": "聊天后自然有发布动机",
                        },
                        ensure_ascii=False,
                    ),
                },
            }
        ]

        with patch("app.services.character_tools.schedule_moment_task", new=AsyncMock(return_value="task-1")) as schedule:
            result = await execute_tool_calls("npc-1", tool_calls)

        self.assertEqual(result.used_tools, ["create_moment_post_task"])
        self.assertEqual(result.metadata["moment_task"]["task_id"], "task-1")
        schedule.assert_awaited_once()
        payload = json.loads(result.metadata["tool_results"][0]["content"])
        self.assertTrue(payload["scheduled"])

    async def test_execute_tool_calls_skips_zero_amount_red_packet(self) -> None:
        tool_calls = [
            {
                "function": {
                    "name": "send_red_packet",
                    "arguments": json.dumps({"amount": 0, "blessing": "恭喜发财"}, ensure_ascii=False),
                }
            }
        ]

        result = await execute_tool_calls("npc-1", tool_calls)

        self.assertEqual(result.used_tools, [])
        self.assertEqual(result.dispatches, [])

    async def test_execute_tool_calls_clamps_red_packet_over_200(self) -> None:
        tool_calls = [
            {
                "function": {
                    "name": "send_red_packet",
                    "arguments": json.dumps({"amount": 500, "blessing": "恭喜发财"}, ensure_ascii=False),
                }
            }
        ]

        result = await execute_tool_calls("npc-1", tool_calls)

        self.assertIn("send_red_packet", result.used_tools)
        self.assertEqual(len(result.dispatches), 1)
        self.assertEqual(result.dispatches[0].payload["amount"], 200.0)

    async def test_execute_tool_calls_hides_failed_image_generation(self) -> None:
        tool_calls = [
            {
                "function": {
                    "name": "generate_chat_image",
                    "arguments": json.dumps(
                        {
                            "caption": "你看这里。",
                            "image_prompt": "海边礁石上放着一杯冰椰青",
                            "image_style": "candid_phone",
                        },
                        ensure_ascii=False,
                    ),
                }
            }
        ]

        with patch("app.services.character_tools.generate_and_store_image", side_effect=RuntimeError("boom")):
            result = await execute_tool_calls("npc-1", tool_calls)

        self.assertEqual(result.used_tools, ["generate_chat_image"])
        self.assertEqual(len(result.dispatches), 1)
        self.assertEqual(result.dispatches[0].content_type, "text")
        self.assertEqual(result.dispatches[0].text, "你看这里。")

    async def test_execute_tool_calls_limits_stickers_to_one_per_execution(self) -> None:
        tool_calls = [
            {"function": {"name": "send_sticker", "arguments": json.dumps({"sticker_name": "无语"})}},
            {"function": {"name": "send_sticker", "arguments": json.dumps({"sticker_name": "笑"})}},
        ]

        with patch("app.services.character_tools._has_recent_sticker_in_two_turn_window", new=AsyncMock(return_value=False)), patch(
            "app.services.character_tools.select_sticker", return_value=None
        ):
            result = await execute_tool_calls("npc-1", tool_calls)

        self.assertEqual(result.used_tools, ["send_sticker"])
        self.assertEqual(len(result.dispatches), 1)
        self.assertEqual(result.dispatches[0].content_type, "sticker")

    async def test_execute_tool_calls_skips_sticker_when_previous_turn_used_one(self) -> None:
        tool_calls = [
            {"function": {"name": "send_sticker", "arguments": json.dumps({"sticker_name": "无语"})}},
        ]

        with patch("app.services.character_tools._has_recent_sticker_in_two_turn_window", new=AsyncMock(return_value=True)):
            result = await execute_tool_calls("npc-1", tool_calls)

        self.assertEqual(result.used_tools, [])
        self.assertEqual(result.dispatches, [])

    async def test_execute_tool_calls_returns_structured_errors_on_exception(self) -> None:
        # Test image generation exception
        tool_calls_img = [
            {
                "id": "call_img",
                "function": {
                    "name": "generate_chat_image",
                    "arguments": json.dumps(
                        {
                            "image_prompt": "海边黄昏",
                            "image_style": "candid_phone",
                        },
                        ensure_ascii=False,
                    ),
                }
            }
        ]
        with patch("app.services.character_tools.generate_and_store_image", side_effect=RuntimeError("pipeline_broke")):
            res = await execute_tool_calls("npc-1", tool_calls_img)
        
        self.assertEqual(res.used_tools, ["generate_chat_image"])
        tool_results = res.metadata.get("tool_results", [])
        self.assertEqual(len(tool_results), 1)
        self.assertEqual(tool_results[0]["tool_call_id"], "call_img")
        payload = json.loads(tool_results[0]["content"])
        self.assertTrue(payload["is_error"])
        self.assertEqual(payload["error_code"], "IMAGE_PIPELINE_ERROR")
        self.assertTrue(payload["recoverable"])

    async def test_execute_tool_calls_returns_structured_errors_for_sticker_and_red_packet(self) -> None:
        # Test sticker service exception
        tool_calls_sticker = [
            {
                "id": "call_sticker",
                "function": {
                    "name": "send_sticker",
                    "arguments": json.dumps({"sticker_name": "可爱"}),
                }
            }
        ]
        with patch("app.services.character_tools._has_recent_sticker_in_two_turn_window", new=AsyncMock(return_value=False)), \
             patch("app.services.character_tools.select_sticker", side_effect=RuntimeError("sticker_engine_offline")):
            res = await execute_tool_calls("npc-1", tool_calls_sticker)
        
        self.assertEqual(res.used_tools, ["send_sticker"])
        tool_results = res.metadata.get("tool_results", [])
        self.assertEqual(len(tool_results), 1)
        self.assertEqual(tool_results[0]["tool_call_id"], "call_sticker")
        payload = json.loads(tool_results[0]["content"])
        self.assertTrue(payload["is_error"])
        self.assertEqual(payload["error_code"], "STICKER_SERVICE_ERROR")
        
        # Test red packet execution exception
        tool_calls_rp = [
            {
                "id": "call_rp",
                "function": {
                    "name": "send_red_packet",
                    "arguments": json.dumps({"amount": 50, "blessing": "吉星高照"}),
                }
            }
        ]
        with patch("app.services.character_tools.logger.info", side_effect=RuntimeError("db_write_locked")):
            res = await execute_tool_calls("npc-1", tool_calls_rp)
        
        self.assertEqual(res.used_tools, ["send_red_packet"])
        tool_results = res.metadata.get("tool_results", [])
        self.assertEqual(len(tool_results), 1)
        self.assertEqual(tool_results[0]["tool_call_id"], "call_rp")
        payload = json.loads(tool_results[0]["content"])
        self.assertTrue(payload["is_error"])
        self.assertEqual(payload["error_code"], "RED_PACKET_ERROR")
