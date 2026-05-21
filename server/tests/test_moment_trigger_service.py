from __future__ import annotations

import sys
import types
import unittest
from importlib.machinery import ModuleSpec
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.services.chat_runtime_types import GeneratedTurn  # noqa: E402
from app.services.moment_trigger_service import maybe_schedule_moment_from_chat  # noqa: E402
from app.services.llm_adapter import LLMTextResult  # noqa: E402


class MomentTriggerServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_chat_moment_trigger_can_schedule_moment_task(self) -> None:
        session = SimpleNamespace(
            current_time="2026/05/18 周一 20:00",
            relationship=SimpleNamespace(stage_label="特别关注", summary="summary", last_breakpoint_summary="breakpoint"),
            memory=SimpleNamespace(
                summary="memory summary",
                ta_perception="ta perception",
                memory_entries=["entry-1", "entry-2"],
            ),
            messages=[SimpleNamespace(sender="user", text="你周末过得怎么样", content_type="text", time="刚刚")],
        )
        contact = SimpleNamespace(id="sunian", name="苏念", role="大学损友", social_presence="朋友圈和公共场域都偏安静。", interaction_style="自然聊天")
        turn = GeneratedTurn(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text="我还行。",
            used_tools=[],
            metadata={"moment_triggers": [{"moment_hint": "周末碎片"}]},
        )

        with patch("app.services.moment_trigger_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.moment_trigger_service.build_session", new=AsyncMock(return_value=session)
        ), patch(
            "app.services.moment_trigger_service.llm_adapter.agenerate_reply",
            new=AsyncMock(
                return_value=LLMTextResult(
                    text="",
                    provider="openrouter",
                    model="deepseek/deepseek-v4-flash",
                    tool_calls=[
                        {
                            "function": {
                                "name": "schedule_moment_task",
                                "arguments": {
                                    "trigger_event": "用户要求看朋友圈，聊天模型给出触发器后再根据当前上下文创建任务。",
                                    "posting_goal": "保留轻微回应感但不直接点破。",
                                    "content_background": {"scene": "周末碎片", "avoid": ["点名用户"]},
                                    "publish_window_minutes": [10, 45],
                                    "priority": 0.7,
                                    "cooldown_key": "chat_requested_moment",
                                },
                            }
                        }
                    ],
                )
            ),
        ) as llm_call, patch(
            "app.services.moment_trigger_service.execute_tool_calls",
            new=AsyncMock(return_value=SimpleNamespace(used_tools=["schedule_moment_task"], metadata={"moment_task": {"task_id": "task-1"}})),
        ) as execute_tools:
            await maybe_schedule_moment_from_chat("sunian", "你周末过得怎么样", turn)

        llm_call.assert_awaited_once()
        self.assertIn('"moment_trigger": {"moment_hint": "周末碎片"}', llm_call.await_args.kwargs["user_message"])
        execute_tools.assert_awaited_once()

    async def test_turn_without_moment_trigger_skips_background_model(self) -> None:
        turn = GeneratedTurn(provider="doubao", model="doubao-seed-2-0-pro-260215", text="嗯。", used_tools=[])
        with patch("app.services.moment_trigger_service.llm_adapter.agenerate_reply", new=AsyncMock()) as llm_call:
            await maybe_schedule_moment_from_chat("sunian", "你好", turn)
        llm_call.assert_not_awaited()
