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

from app.core.config import get_settings
from app.schemas.chat import ChatMessage, ChatSessionResponse, ContactSummary, MemorySnapshot, RelationshipSnapshot, SafetyAssessment, SecretStateSnapshot, SendMessageResponse, UserProfileSnapshot
from app.services.character_runtime import RuntimeContact
from app.services.character_tools import ToolDispatch, ToolExecutionResult
from app.services.chat_service import GeneratedTurn, NEXT_STEP_SYSTEM_PREFIX, _generate_and_store_next_step_advice_for_turn, _materialize_turn, _next_step_prompt_for_npc, _normalize_reply_plan_text, _persist_turn, _prepare_turn_generation, _split_message_bubbles, _turn_bubble_delay_seconds, _turn_text_bubbles, reply_to_recent_user_event, send_message, stream_message_events
from app.services.single_agent_runtime import build_single_agent_request
from app.services.llm_adapter import LLMTextResult


class ChatServiceTests(unittest.IsolatedAsyncioTestCase):
    def _session_stub(self) -> ChatSessionResponse:
        return ChatSessionResponse(
            contact=ContactSummary(
                id="chenpi",
                name="陈皮",
                role="大学损友",
                unread=0,
                relationship_label="熟人区的护短损友",
                relationship_stage_code="steady_friend",
                relationship_stage="熟人区的护短损友",
                last_message="行，你先把最烦那段说清楚。",
                online_status="夜里更容易在线",
                response_hint="先把真情绪说出来，他更容易认真接你。",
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

    def _runtime_contact_stub(self) -> RuntimeContact:
        return RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            gender="男",
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )

    async def test_send_message_returns_current_contract(self) -> None:
        with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
            "app.services.chat_service.append_user_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(
                return_value=GeneratedTurn(
                    provider="doubao",
                    model="doubao-seed-character-251128",
                    text="行，你先把最烦那段说清楚。",
                    used_tools=["send_sticker"],
                )
            ),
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
            new=AsyncMock(return_value=self._session_stub()),
        ):
            result = await send_message("chenpi", "我今天真的有点烦。")

        self.assertEqual(result.source, "doubao")
        self.assertEqual(result.model, "doubao-seed-character-251128")
        self.assertEqual(result.used_tools, ["send_sticker"])
        self.assertEqual(result.session.relationship.stage_label, "熟人区的护短损友")

    async def test_stream_message_events_emits_reply_delta_and_final(self) -> None:
        persisted_messages: list[str] = []
        persisted_visibility: list[bool | None] = []
        persisted_statuses: list[str | None] = []

        async def fake_append_npc_message(npc_id: str, *, content_type: str, text: str, payload: dict, **kwargs):
            persisted_messages.append(text)
            persisted_visibility.append(kwargs.get("visible_to_npc"))
            persisted_statuses.append(kwargs.get("delivery_status"))
            return ChatMessage(
                id=f"npc-{len(persisted_messages)}",
                sender="npc",
                content_type=content_type,
                text=text,
                time="刚刚",
                payload=payload,
            )

        with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
            "app.services.chat_service.append_user_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(
                return_value=GeneratedTurn(
                    provider="doubao",
                    model="doubao-seed-character-251128",
                    text="在的。你继续说。",
                    used_tools=[],
                )
            ),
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
            new=fake_append_npc_message,
        ), patch(
            "app.services.chat_service.asyncio.sleep",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service.build_session",
            new=AsyncMock(return_value=self._session_stub()),
        ):
            events = [item async for item in stream_message_events("chenpi", "你在吗？")]

        event_names = [item["event"] for item in events]
        self.assertIn("reply_start", event_names)
        self.assertIn("reply_delta", event_names)
        self.assertEqual(event_names[-1], "final")
        self.assertEqual(persisted_messages, ["在的。你继续说。"])
        self.assertEqual(persisted_visibility, [False])
        self.assertEqual(persisted_statuses, ["delivering"])
        first_delta = next(item for item in events if item["event"] == "reply_delta")
        self.assertEqual(first_delta["data"]["id"], "npc-1")
        self.assertTrue(first_delta["data"]["is_final_chunk"])

    async def test_stream_message_events_waits_between_bubbles(self) -> None:
        persisted_count = 0

        async def fake_append_npc_message(npc_id: str, *, content_type: str, text: str, payload: dict, **kwargs):
            nonlocal persisted_count
            persisted_count += 1
            return ChatMessage(
                id=f"npc-{persisted_count}",
                sender="npc",
                content_type=content_type,
                text=text,
                time="刚刚",
                payload=payload,
            )

        sleep = AsyncMock()
        with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
            "app.services.chat_service.append_user_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(
                return_value=GeneratedTurn(
                    provider="doubao",
                    model="doubao-seed-character-251128",
                    text="第一句。\n第二句。",
                    used_tools=[],
                    metadata={"planned_bubbles": ["第一句。", "第二句。"], "planned_bubble_delays_ms": [0, 1300]},
                )
            ),
        ), patch(
            "app.services.chat_service.maybe_schedule_proactive_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._generate_and_store_next_step_advice_for_turn", new=AsyncMock(return_value=None)
        ), patch(
            "app.services.chat_service._schedule_post_turn_tasks",
        ), patch(
            "app.services.chat_service.append_npc_message", new=fake_append_npc_message
        ), patch(
            "app.services.chat_service.asyncio.sleep", new=sleep
        ), patch(
            "app.services.chat_service.build_session", new=AsyncMock(return_value=self._session_stub())
        ):
            events = [item async for item in stream_message_events("chenpi", "你在吗？")]

        sleep.assert_awaited_once_with(1.3)
        event_names = [item["event"] for item in events]
        first_delta_index = event_names.index("reply_delta")
        typing_index = event_names.index("typing_start", first_delta_index + 1)
        second_delta_index = event_names.index("reply_delta", typing_index + 1)
        self.assertLess(first_delta_index, typing_index)
        self.assertLess(typing_index, second_delta_index)

    async def test_reply_recent_noops_when_no_unanswered_user_messages(self) -> None:
        session = self._session_stub().model_copy(
            update={
                "messages": [
                    ChatMessage(
                        id="u1",
                        sender="user",
                        content_type="text",
                        text="第一句。",
                        time="刚刚",
                    ),
                    ChatMessage(
                        id="n1",
                        sender="npc",
                        content_type="text",
                        text="我看到了。",
                        time="刚刚",
                    ),
                ]
            }
        )

        with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
            "app.services.chat_service.build_session",
            new=AsyncMock(return_value=session),
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(),
        ) as prepare_turn, patch(
            "app.services.chat_service._persist_turn",
            new=AsyncMock(),
        ) as persist_turn:
            result = await reply_to_recent_user_event("chenpi", "[用户连续消息] 请回复最近尚未回应的聊天对象消息。")

        self.assertEqual(result.model, "no-pending-user-message")
        prepare_turn.assert_not_called()
        persist_turn.assert_not_called()

    async def test_reply_recent_aggregates_buffered_user_messages_once(self) -> None:
        session = self._session_stub().model_copy(
            update={
                "messages": [
                    ChatMessage(
                        id="n0",
                        sender="npc",
                        content_type="text",
                        text="你说。",
                        time="刚刚",
                    ),
                    ChatMessage(
                        id="u1",
                        sender="user",
                        content_type="text",
                        text="第一句。",
                        time="刚刚",
                    ),
                    ChatMessage(
                        id="u2",
                        sender="user",
                        content_type="text",
                        text="第二句。",
                        time="刚刚",
                    ),
                ]
            }
        )

        with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
            "app.services.chat_service.build_session",
            new=AsyncMock(return_value=session),
        ), patch(
            "app.services.chat_service._prepare_runtime_turn_inputs",
            new=AsyncMock(return_value=("第一句。\n第二句。", session, None)),
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(return_value=GeneratedTurn(provider="doubao", model="test", text="收到。", used_tools=[])),
        ) as prepare_turn, patch(
            "app.services.chat_service._persist_turn",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service._schedule_post_turn_tasks",
        ), patch(
            "app.services.chat_service.maybe_schedule_moment_from_chat",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service.maybe_schedule_moment_from_opportunity",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service.maybe_schedule_proactive_message",
            new=AsyncMock(),
        ):
            result = await reply_to_recent_user_event("chenpi", "[用户连续消息] 请回复最近尚未回应的聊天对象消息。")

        self.assertEqual(result.model, "test")
        prepare_turn.assert_awaited_once()
        self.assertEqual(prepare_turn.await_args.args[:2], ("chenpi", "第一句。\n第二句。"))

    async def test_stream_generates_current_next_step_before_roleplay(self) -> None:
        base_session = self._session_stub().model_copy(update={"user_profile": UserProfileSnapshot(gender="女")})
        ready_session = base_session.model_copy(
            update={
                "messages": [
                    ChatMessage(
                        id="u1",
                        sender="user",
                        content_type="text",
                        text="等下我还有一句。",
                        time="刚刚",
                    ),
                    ChatMessage(
                        id="u2",
                        sender="user",
                        content_type="text",
                        text="第二句也一起看。",
                        time="刚刚",
                    ),
                    ChatMessage(
                        id="sys-next",
                        sender="system",
                        content_type="system_signal",
                        text=f"{NEXT_STEP_SYSTEM_PREFIX}\n先等对方把话说完，再接住最关键的那一句。",
                        time="刚刚",
                    )
                ]
            }
        )
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
            gender="男",
        )
        captured_prepare: dict[str, str | None] = {}
        strategist = AsyncMock(return_value="先等对方把话说完，再接住最关键的那一句。")

        async def fake_prepare_turn_generation(*args, **kwargs):
            captured_prepare["user_text"] = args[1]
            captured_prepare["next_step_advice"] = kwargs.get("next_step_advice")
            return GeneratedTurn(provider="doubao", model="doubao-seed-character-251128", text="行，你把最关键那句说完。", used_tools=[])

        with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.chat_service.append_user_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._is_single_agent_mode", return_value=False
        ), patch(
            "app.services.dual_agent_runtime.is_single_agent_mode", return_value=False
        ), patch(
            "app.services.chat_service.build_session",
            new=AsyncMock(side_effect=[base_session, ready_session, ready_session, ready_session, ready_session]),
        ), patch(
            "app.services.chat_service._generate_and_store_next_step_advice_for_turn",
            new=strategist,
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(side_effect=fake_prepare_turn_generation),
        ), patch(
            "app.services.chat_service.refresh_memory", new=AsyncMock()
        ), patch(
            "app.services.chat_service.maybe_schedule_proactive_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._schedule_post_turn_tasks",
        ), patch(
            "app.services.chat_service.append_npc_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service.asyncio.sleep", new=AsyncMock()
        ):
            events = [item async for item in stream_message_events("chenpi", "等下我还有一句。")]

        strategist.assert_awaited()
        self.assertEqual("等下我还有一句。\n第二句也一起看。", captured_prepare["user_text"])
        self.assertIn("先等对方把话说完", str(captured_prepare["next_step_advice"]))
        self.assertIn("reply_delta", [item["event"] for item in events])

    async def test_stream_writes_next_step_before_roleplay_model_call(self) -> None:
        session = self._session_stub().model_copy(
            update={
                "user_profile": UserProfileSnapshot(gender="女"),
                "messages": [
                    ChatMessage(
                        id="u1",
                        sender="user",
                        content_type="text",
                        text="我今天有点累。",
                        time="刚刚",
                    )
                ],
            }
        )
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
            gender="男",
        )
        order: list[str] = []
        captured_user_payload: dict[str, str] = {}

        def fake_generate_text_task(**kwargs):
            order.append("strategist_generated")
            captured_user_payload["value"] = kwargs["user_payload"]
            return LLMTextResult(provider="openrouter", model="deepseek/deepseek-v4-flash", text="先接住对方疲惫，再问今天哪一段最难熬。")

        async def fake_append_system(*args):
            order.append("next_step_written")

        def fake_generate_reply(**kwargs):
            order.append("roleplay_called")
            self.assertIn("先接住对方疲惫", kwargs["system_prompt"])
            return LLMTextResult(provider="doubao", model="doubao-seed-character-251128", text="先别硬撑，哪一段最累？")

        with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.chat_service.append_user_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._is_single_agent_mode", return_value=False
        ), patch(
            "app.services.dual_agent_runtime.is_single_agent_mode", return_value=False
        ), patch(
            "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
        ), patch(
            "app.services.dual_agent_runtime.list_npc_secret_layers", new=AsyncMock(return_value=[])
        ), patch(
            "app.services.chat_service.llm_adapter.generate_text_task", side_effect=fake_generate_text_task
        ), patch(
            "app.services.dual_agent_runtime.append_system_message", new=AsyncMock(side_effect=fake_append_system)
        ), patch(
            "app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply
        ), patch(
            "app.services.chat_service.refresh_memory", new=AsyncMock()
        ), patch(
            "app.services.chat_service.maybe_schedule_proactive_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._schedule_post_turn_tasks",
        ), patch(
            "app.services.chat_service.append_npc_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service.asyncio.sleep", new=AsyncMock()
        ):
            events = [item async for item in stream_message_events("chenpi", "我今天有点累。")]

        self.assertEqual(order[:3], ["strategist_generated", "next_step_written", "roleplay_called"])
        self.assertIsInstance(captured_user_payload["value"], str)
        self.assertIn("[你的完整角色卡]", captured_user_payload["value"])
        self.assertIn("[用户眼中的TA]", captured_user_payload["value"])
        self.assertIn("[TA的记忆]", captured_user_payload["value"])
        self.assertNotIn("[聊天对象刚刚说的话]", captured_user_payload["value"])
        self.assertIn("我今天有点累。", captured_user_payload["value"])
        self.assertIn("reply_delta", [item["event"] for item in events])

    def test_normalize_reply_plan_text_turns_messages_into_bubbles(self) -> None:
        text = """
        {
          "messages": [
            {"text": "好啊，那就别只说漂亮。", "intent": "接住情绪"},
            {"text": "你挑个周末，我看路。", "intent": "推进约定"}
          ],
          "typing_style": "normal"
        }
        """

        self.assertEqual(
            _normalize_reply_plan_text(text),
            "好啊，那就别只说漂亮。\n你挑个周末，我看路。",
        )

    def test_split_message_bubbles_keeps_punctuation_with_previous_sentence(self) -> None:
        text = "那时候刚入行，接了一个郊区的建筑项目，住在临时的板房里。结果赶上了连日暴雨，工地积水、电路故障，断水断电。四周荒无人烟，手机也没信号。"

        bubbles = _split_message_bubbles(text, max_chars=25)

        self.assertEqual(
            bubbles,
            [
                "那时候刚入行，接了一个郊区的建筑项目，住在临时的板房里。",
                "结果赶上了连日暴雨，工地积水、电路故障，断水断电。",
                "四周荒无人烟，手机也没信号。",
            ],
        )
        self.assertFalse(any(bubble.startswith("。") for bubble in bubbles))

    def test_reply_bubble_cleanup_removes_roleplay_action_prefix(self) -> None:
        text = """
        {
          "messages": [
            {"text": "**（拿出手机，快速翻动聊天记录）** 《Gone Girl》"},
            {"text": "。环环相扣的故事，女主角会让你从头猜到尾。"}
          ]
        }
        """

        self.assertEqual(
            _normalize_reply_plan_text(text),
            "《Gone Girl》\n环环相扣的故事，女主角会让你从头猜到尾。",
        )

    def test_reply_bubble_cleanup_drops_ui_and_markdown_fragments(self) -> None:
        text = """
        {
          "messages": [
            {"text": "**（消息框上方显示“对方正在输入..."},
            {"text": "”，过了几秒才收到文字）抱歉，我刚才有点不知道该怎么说"},
            {"text": "。**"},
            {"text": "**那我们就不去海边了，去郊区吧。**"}
          ]
        }
        """

        self.assertEqual(
            _normalize_reply_plan_text(text),
            "抱歉，我刚才有点不知道该怎么说\n那我们就不去海边了，去郊区吧。",
        )

    def test_reply_bubble_cleanup_drops_empty_string_placeholder(self) -> None:
        self.assertEqual(_split_message_bubbles("空字符串"), [])
        self.assertEqual(_normalize_reply_plan_text('{"messages":[{"text":"空字符串"}]}'), "")

    def test_turn_text_bubbles_prefers_single_agent_planned_bubbles(self) -> None:
        turn = GeneratedTurn(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text="那时候刚入行，接了一个郊区的建筑项目，住在临时的板房里。\n结果赶上了连日暴雨，工地积水、电路故障，断水断电。",
            used_tools=[],
            metadata={
                "planned_bubbles": [
                    "那时候刚入行，接了一个郊区的建筑项目，住在临时的板房里。",
                    "结果赶上了连日暴雨，工地积水、电路故障，断水断电。",
                ]
            },
        )

        self.assertEqual(
            _turn_text_bubbles(turn),
            [
                "那时候刚入行，接了一个郊区的建筑项目，住在临时的板房里。",
                "结果赶上了连日暴雨，工地积水、电路故障，断水断电。",
            ],
        )

    def test_turn_bubble_delay_prefers_single_agent_planned_delay(self) -> None:
        turn = GeneratedTurn(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text="第一条\n第二条",
            used_tools=[],
            metadata={
                "planned_bubbles": ["第一条", "第二条"],
                "planned_bubble_delays_ms": [0, 2300],
            },
        )

        self.assertEqual(_turn_bubble_delay_seconds(turn, 1), 2.3)

    def test_turn_bubble_delay_never_exceeds_fifteen_seconds(self) -> None:
        turn = GeneratedTurn(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text="第一条\n第二条",
            used_tools=[],
            metadata={
                "planned_bubbles": ["第一条", "第二条"],
                "planned_bubble_delays_ms": [0, 30000],
            },
        )

        self.assertEqual(_turn_bubble_delay_seconds(turn, 1), 15)

    async def test_current_next_step_advice_writes_direct_text(self) -> None:
        session = self._session_stub().model_copy(update={"user_profile": UserProfileSnapshot(gender="女")})
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
            gender="男",
        )

        with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.dual_agent_runtime.list_npc_secret_layers", new=AsyncMock(return_value=[])
        ), patch(
            "app.services.chat_service._is_single_agent_mode", return_value=False
        ), patch(
            "app.services.dual_agent_runtime.is_single_agent_mode", return_value=False
        ), patch(
            "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
        ), patch(
            "app.services.chat_service.llm_adapter.generate_text_task",
            return_value=LLMTextResult(provider="doubao", model="doubao-seed-2-0-pro-260215", text="先接住他的疲惫，再顺势把话题落到今天最难的那一段。"),
        ), patch(
            "app.services.dual_agent_runtime.append_system_message", new=AsyncMock()
        ) as append_system:
            advice = await _generate_and_store_next_step_advice_for_turn(
                "chenpi",
                "我今天真的很累。",
                contact=contact,
                session=session,
            )

        append_system.assert_awaited_once()
        written = append_system.await_args.args[1]
        self.assertIn("先接住他的疲惫", advice)
        self.assertTrue(written.startswith(NEXT_STEP_SYSTEM_PREFIX))
        self.assertIn("先接住他的疲惫", written)

    async def test_current_next_step_advice_uses_same_gender_director(self) -> None:
        session = self._session_stub().model_copy(update={"user_profile": UserProfileSnapshot(gender="男")})
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
            gender="男",
        )

        with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
        ), patch(
            "app.services.chat_service._is_single_agent_mode", return_value=False
        ), patch(
            "app.services.dual_agent_runtime.is_single_agent_mode", return_value=False
        ), patch(
            "app.services.dual_agent_runtime.list_npc_secret_layers", new=AsyncMock(return_value=[])
        ), patch(
            "app.services.chat_service.llm_adapter.generate_text_task",
            return_value=LLMTextResult(provider="doubao", model="doubao-seed-2-0-pro-260215", text="先把这件事变成一个有意思的小悬念。"),
        ) as strategist, patch(
            "app.services.dual_agent_runtime.append_system_message", new=AsyncMock()
        ) as append_system:
            await _generate_and_store_next_step_advice_for_turn(
                "chenpi",
                "我今天真的很累。",
                contact=contact,
                session=session,
            )

        self.assertTrue(strategist.called)
        append_system.assert_awaited_once()
        self.assertIn("小悬念", append_system.await_args.args[1])

    async def test_current_next_step_advice_skips_when_gender_unknown(self) -> None:
        session = self._session_stub().model_copy(update={"user_profile": UserProfileSnapshot(gender="")})
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
            gender="",
        )

        with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
        ), patch(
            "app.services.dual_agent_runtime.is_single_agent_mode", return_value=False
        ), patch("app.services.chat_service.llm_adapter.generate_text_task") as strategist, patch(
            "app.services.dual_agent_runtime.append_system_message", new=AsyncMock()
        ) as append_system:
            advice = await _generate_and_store_next_step_advice_for_turn(
                "chenpi",
                "我今天真的很累。",
                contact=contact,
                session=session,
            )

        self.assertIsNone(advice)
        self.assertFalse(strategist.called)
        self.assertEqual(append_system.await_count, 0)

    def test_next_step_prompt_selects_gender_positioning(self) -> None:
        male_contact = types.SimpleNamespace(public_identity="沉稳克制的男人", role_label="", role="", visual_impression="", metadata={}, asset_profile={})
        female_contact = types.SimpleNamespace(public_identity="清醒克制的女人", role_label="", role="", visual_impression="", metadata={}, asset_profile={})
        with patch("app.services.dual_agent_runtime.load_prompt", side_effect=lambda path, fallback: path):
            self.assertEqual("chat/男npc两性军师.txt", _next_step_prompt_for_npc(male_contact))
            self.assertEqual("chat/女npc两性军师.txt", _next_step_prompt_for_npc(female_contact))

    async def test_prepare_turn_uses_stored_next_step_without_calling_strategist(self) -> None:
        session = self._session_stub().model_copy(
            update={
                "user_profile": UserProfileSnapshot(gender="女"),
                "messages": [
                    ChatMessage(
                        id="sys-next",
                        sender="system",
                        content_type="system_signal",
                        text=f"{NEXT_STEP_SYSTEM_PREFIX}\n先接住对方的疲惫，不要重新分析关系状态。",
                        time="刚刚",
                    )
                ]
            }
        )
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        captured: dict[str, str] = {}

        def fake_generate_reply(**kwargs):
            captured["system_prompt"] = kwargs["system_prompt"]
            return LLMTextResult(provider="doubao", model="doubao-seed-character-251128", text="行，先说最烦的那段。")

        with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
            "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
        ), patch(
            "app.services.chat_service._is_single_agent_mode", return_value=False
        ), patch(
            "app.services.dual_agent_runtime.is_single_agent_mode", return_value=False
        ), patch("app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply), patch(
            "app.services.dual_agent_runtime._generate_next_step_advice", new=AsyncMock()
        ) as strategist:
            await _prepare_turn_generation("chenpi", "我有点烦。")

        self.assertFalse(strategist.called)
        self.assertIn("先接住对方的疲惫", captured["system_prompt"])

    async def test_prepare_turn_single_agent_uses_pydantic_response_model(self) -> None:
        settings = get_settings()
        previous_mode = settings.chat_agent_mode
        previous_chat_provider = settings.chat_provider
        previous_temperature = settings.single_agent_chat_temperature
        previous_top_p = settings.single_agent_chat_top_p
        previous_reasoning_effort = settings.single_agent_chat_reasoning_effort
        previous_doubao_chat_model = settings.doubao_chat_model
        settings.chat_agent_mode = "single"
        settings.chat_provider = "doubao"
        settings.doubao_chat_model = "doubao-seed-2-0-pro-260215"
        settings.single_agent_chat_temperature = 1.0
        settings.single_agent_chat_top_p = 0.95
        settings.single_agent_chat_reasoning_effort = "medium"
        session = self._session_stub()
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            gender="男",
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        captured: dict[str, object] = {}

        def fake_generate_reply(**kwargs):
            captured.update(kwargs)
            return LLMTextResult(
                provider="doubao",
                model="doubao-seed-2-0-pro-260215",
                text='{"messages":[{"text":"先说最烦的。"}],"reply_mode":"short"}',
            )

        try:
            with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
                "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
            ), patch("app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply):
                turn = await _prepare_turn_generation("chenpi", "我有点烦。")
        finally:
            settings.chat_agent_mode = previous_mode
            settings.chat_provider = previous_chat_provider
            settings.single_agent_chat_temperature = previous_temperature
            settings.single_agent_chat_top_p = previous_top_p
            settings.single_agent_chat_reasoning_effort = previous_reasoning_effort
            settings.doubao_chat_model = previous_doubao_chat_model

        self.assertEqual(turn.text, "先说最烦的。")
        self.assertIsNone(captured["tool_choice"])
        tool_names = [tool["function"]["name"] for tool in captured["tools"]]
        self.assertNotIn("schedule_moment_task", tool_names)
        from app.schemas.single_agent import SingleAgentTurnPlan

        self.assertIs(captured["response_format"], SingleAgentTurnPlan)
        self.assertEqual(captured["temperature"], 1.0)
        self.assertEqual(captured["top_p"], 0.95)
        self.assertEqual(captured["reasoning_effort"], "medium")
        self.assertFalse(captured["parallel_tool_calls"])

    async def test_prepare_turn_single_agent_uses_native_json_schema_for_doubao_lite(self) -> None:
        settings = get_settings()
        previous_mode = settings.chat_agent_mode
        previous_chat_provider = settings.chat_provider
        previous_doubao_chat_model = settings.doubao_chat_model
        previous_reasoning_effort = settings.single_agent_chat_reasoning_effort
        settings.chat_agent_mode = "single"
        settings.chat_provider = "doubao"
        settings.doubao_chat_model = "doubao-seed-2-0-lite-260428"
        settings.single_agent_chat_reasoning_effort = ""
        session = self._session_stub()
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            gender="男",
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        captured: dict[str, object] = {}

        def fake_generate_reply(**kwargs):
            captured.update(kwargs)
            return LLMTextResult(
                provider="doubao",
                model="doubao-seed-2-0-lite-260428",
                text='{"items":[{"class":"text","text":"先说最烦的。","delay_ms":0}]}',
            )

        try:
            with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
                "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
            ), patch("app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply):
                turn = await _prepare_turn_generation("chenpi", "我有点烦。")
        finally:
            settings.chat_agent_mode = previous_mode
            settings.chat_provider = previous_chat_provider
            settings.doubao_chat_model = previous_doubao_chat_model
            settings.single_agent_chat_reasoning_effort = previous_reasoning_effort

        self.assertEqual(turn.text, "先说最烦的。")
        self.assertEqual(captured["response_format"]["type"], "json_schema")
        self.assertEqual(captured["response_format"]["json_schema"]["name"], "single_agent_turn_plan")
        self.assertEqual(captured["tools"], [])
        self.assertIsNone(captured["reasoning_effort"])

    async def test_single_agent_uses_action_tools_for_openrouter_deepseek_flash(self) -> None:
        settings = get_settings()
        snapshot = {
            "chat_provider": settings.chat_provider,
            "openrouter_model": settings.openrouter_model,
            "single_agent_chat_reasoning_effort": settings.single_agent_chat_reasoning_effort,
        }
        settings.chat_provider = "openrouter"
        settings.openrouter_model = "deepseek/deepseek-v4-flash"
        settings.single_agent_chat_reasoning_effort = ""

        try:
            request = build_single_agent_request(
                contact=self._runtime_contact_stub(),
                session=self._session_stub(),
                user_text="我有点烦。",
            )
        finally:
            for key, value in snapshot.items():
                setattr(settings, key, value)

        self.assertIsNone(request.response_format)
        self.assertEqual(
            [tool["function"]["name"] for tool in request.tools],
            ["send_chat_message", "search_moments", "create_moment_post_task", "send_long_essay"],
        )
        self.assertEqual(request.tool_choice, "required")
        self.assertEqual(request.reasoning_effort, "")

    async def test_single_agent_items_keep_moment_trigger_without_rendering(self) -> None:
        result = LLMTextResult(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text=json.dumps(
                {
                    "items": [
                        {"class": "text", "text": "你还真不信啊。", "delay_ms": 0},
                        {"class": "moment", "moment_hint": "周末碎片", "delay_ms": 0},
                        {"class": "text", "text": "行，等会儿你自己看。", "delay_ms": 900},
                    ]
                },
                ensure_ascii=False,
            ),
            tool_calls=[],
        )

        with patch("app.services.chat_service.execute_tool_calls", new=AsyncMock()) as execute_tools:
            turn = await _materialize_turn("chenyu", result, "我不信，你发个朋友圈给我看看")

        self.assertEqual(turn.text, "你还真不信啊。\n行，等会儿你自己看。")
        self.assertEqual(turn.used_tools, [])
        self.assertEqual(turn.metadata["moment_triggers"], [{"moment_hint": "周末碎片"}])
        execute_tools.assert_not_called()

    async def test_single_agent_materializes_send_chat_message_tool_as_ordered_dispatches(self) -> None:
        result = LLMTextResult(
            provider="openrouter",
            model="deepseek/deepseek-v4-flash",
            text="",
            tool_calls=[
                {
                    "function": {
                        "name": "send_chat_message",
                        "arguments": json.dumps(
                            {
                                "content_parts": [
                                    {"type": "text", "text": "先别急。", "delay_ms": 0},
                                    {"type": "text", "text": "你把最烦那段说完。", "delay_ms": 800},
                                ],
                                "delivery": {"mode": "immediate", "delay_seconds": 0, "reason": "direct_reply"},
                                "intent": "comfort",
                                "tone": "steady",
                                "state_delta_hint": "user is frustrated; npc invites details",
                            },
                            ensure_ascii=False,
                        ),
                    }
                }
            ],
        )

        turn = await _materialize_turn("chenyu", result, "我有点烦")

        self.assertEqual(turn.text, "先别急。\n你把最烦那段说完。")
        self.assertEqual(turn.used_tools, ["send_chat_message"])
        self.assertTrue(turn.metadata["ordered_plan"])
        self.assertEqual(turn.metadata["ordered_dispatch_delays_ms"], [0, 800])
        self.assertEqual([dispatch.text for dispatch in turn.dispatches], ["先别急。", "你把最烦那段说完。"])

    async def test_single_agent_adds_deepseek_json_shape_note(self) -> None:
        settings = get_settings()
        snapshot = {
            "chat_provider": settings.chat_provider,
            "openrouter_model": settings.openrouter_model,
        }
        settings.chat_provider = "openrouter"
        settings.openrouter_model = "deepseek/deepseek-v4-pro"

        try:
            request = build_single_agent_request(
                contact=self._runtime_contact_stub(),
                session=self._session_stub(),
                user_text="我有点烦。",
            )
        finally:
            for key, value in snapshot.items():
                setattr(settings, key, value)

        self.assertIn("OpenRouter DeepSeek 结构化输出补充", request.system_prompt)
        self.assertIn('{"items":[{"class":"text","text":"在。","delay_ms":0}]}', request.system_prompt)

    async def test_prepare_turn_single_agent_retries_invalid_structured_reply(self) -> None:
        settings = get_settings()
        previous_mode = settings.chat_agent_mode
        previous_chat_provider = settings.chat_provider
        previous_doubao_chat_model = settings.doubao_chat_model
        settings.chat_agent_mode = "single"
        settings.chat_provider = "doubao"
        settings.doubao_chat_model = "doubao-seed-2-0-lite-260428"
        session = self._session_stub()
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            gender="男",
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        prompts: list[str] = []

        def fake_generate_reply(**kwargs):
            prompts.append(kwargs["system_prompt"])
            text = "0" if len(prompts) == 1 else '{"items":[{"class":"text","text":"刚刚卡了一下。","delay_ms":0}]}'
            return LLMTextResult(provider="doubao", model="doubao-seed-2-0-lite-260428", text=text)

        try:
            with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
                "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
            ), patch("app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply):
                turn = await _prepare_turn_generation("chenpi", "我有点烦。")
        finally:
            settings.chat_agent_mode = previous_mode
            settings.chat_provider = previous_chat_provider
            settings.doubao_chat_model = previous_doubao_chat_model

        self.assertEqual(turn.text, "刚刚卡了一下。")
        self.assertEqual(len(prompts), 2)
        self.assertIn("上次输出无效", prompts[1])

    async def test_prepare_turn_single_agent_retries_invalid_send_chat_tool_arguments(self) -> None:
        settings = get_settings()
        snapshot = {
            "chat_agent_mode": settings.chat_agent_mode,
            "chat_provider": settings.chat_provider,
            "openrouter_model": settings.openrouter_model,
        }
        settings.chat_agent_mode = "single"
        settings.chat_provider = "openrouter"
        settings.openrouter_model = "deepseek/deepseek-v4-flash"
        session = self._session_stub()
        contact = self._runtime_contact_stub()
        prompts: list[str] = []

        def fake_generate_reply(**kwargs):
            prompts.append(kwargs["system_prompt"])
            if len(prompts) == 1:
                return LLMTextResult(
                    provider="openrouter",
                    model="deepseek/deepseek-v4-flash",
                    text="",
                    tool_calls=[
                        {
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
                    ],
                )
            return LLMTextResult(
                provider="openrouter",
                model="deepseek/deepseek-v4-flash",
                text="",
                tool_calls=[
                    {
                        "function": {
                            "name": "send_chat_message",
                            "arguments": json.dumps(
                                {
                                    "content_parts": [{"type": "text", "text": "在，你继续说。"}],
                                    "delivery": {"mode": "immediate", "delay_seconds": 0, "reason": "reply"},
                                    "intent": "answer",
                                    "tone": "calm",
                                    "state_delta_hint": "",
                                },
                                ensure_ascii=False,
                            ),
                        }
                    }
                ],
            )

        try:
            with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
                "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
            ), patch("app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply):
                turn = await _prepare_turn_generation("chenpi", "我有点烦。")
        finally:
            for key, value in snapshot.items():
                setattr(settings, key, value)

        self.assertEqual(turn.text, "在，你继续说。")
        self.assertEqual(len(prompts), 2)
        self.assertIn("必须调用 send_chat_message", prompts[1])

    async def test_prepare_turn_single_agent_loops_moment_search_into_send_chat_message(self) -> None:
        settings = get_settings()
        snapshot = {
            "chat_agent_mode": settings.chat_agent_mode,
            "chat_provider": settings.chat_provider,
            "openrouter_model": settings.openrouter_model,
        }
        settings.chat_agent_mode = "single"
        settings.chat_provider = "openrouter"
        settings.openrouter_model = "deepseek/deepseek-v4-flash"
        session = self._session_stub()
        contact = self._runtime_contact_stub()
        calls: list[dict[str, object]] = []

        def fake_generate_reply(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                return LLMTextResult(
                    provider="openrouter",
                    model="deepseek/deepseek-v4-flash",
                    text="",
                    tool_calls=[
                        {
                            "id": "call_search",
                            "type": "function",
                            "function": {
                                "name": "search_moments",
                                "arguments": json.dumps(
                                    {"query": "海边", "scope": "all_visible", "limit": 3, "reason": "用户问到朋友圈"},
                                    ensure_ascii=False,
                                ),
                            },
                        }
                    ],
                )
            return LLMTextResult(
                provider="openrouter",
                model="deepseek/deepseek-v4-flash",
                text="",
                tool_calls=[
                    {
                        "id": "call_send",
                        "type": "function",
                        "function": {
                            "name": "send_chat_message",
                            "arguments": json.dumps(
                                {
                                    "content_parts": [{"type": "text", "text": "我刚翻到那条了，确实是海边。"}],
                                    "delivery": {"mode": "immediate", "delay_seconds": 0, "reason": "reply"},
                                    "intent": "answer_with_moment_context",
                                    "tone": "casual",
                                    "state_delta_hint": "",
                                },
                                ensure_ascii=False,
                            ),
                        },
                    }
                ],
            )

        async def fake_execute_tool_calls(npc_id: str, tool_calls: list[dict[str, object]]) -> ToolExecutionResult:
            name = tool_calls[0]["function"]["name"]  # type: ignore[index]
            if name == "search_moments":
                return ToolExecutionResult(
                    used_tools=["search_moments"],
                    metadata={
                        "tool_results": [
                            {
                                "tool_call_id": "call_search",
                                "name": "search_moments",
                                "content": json.dumps({"moments": [{"content": "海边日落"}]}, ensure_ascii=False),
                            }
                        ]
                    },
                )
            return ToolExecutionResult(
                used_tools=["send_chat_message"],
                dispatches=[ToolDispatch(content_type="text", text="我刚翻到那条了，确实是海边。")],
                metadata={"ordered_plan": True, "ordered_dispatch_delays_ms": [0]},
            )

        try:
            with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
                "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
            ), patch("app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply), patch(
                "app.services.chat_service.execute_tool_calls", new=fake_execute_tool_calls
            ):
                turn = await _prepare_turn_generation("chenpi", "你朋友圈那张海边是哪儿？")
        finally:
            for key, value in snapshot.items():
                setattr(settings, key, value)

        self.assertEqual(turn.text, "我刚翻到那条了，确实是海边。")
        self.assertEqual(turn.used_tools, ["search_moments", "send_chat_message"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["tool_choice"], "required")
        self.assertEqual(calls[1]["tool_choice"], {"type": "function", "function": {"name": "send_chat_message"}})
        self.assertTrue(any(message.get("role") == "tool" for message in calls[1]["history"]))

    async def test_prepare_turn_single_agent_retries_schema_residue_text_item(self) -> None:
        settings = get_settings()
        previous_mode = settings.chat_agent_mode
        previous_chat_provider = settings.chat_provider
        previous_openrouter_model = settings.openrouter_model
        settings.chat_agent_mode = "single"
        settings.chat_provider = "openrouter"
        settings.openrouter_model = "deepseek/deepseek-v4-flash"
        session = self._session_stub()
        contact = self._runtime_contact_stub()
        prompts: list[str] = []

        def fake_generate_reply(**kwargs):
            prompts.append(kwargs["system_prompt"])
            if len(prompts) == 1:
                text = json.dumps(
                    {
                        "items": [
                            {"class": "text", "text": "行吧", "delay_ms": 0},
                            {"class": "text", "text": "text”:", "delay_ms": 500},
                            {"class": "text", "text": "那我留着", "delay_ms": 700},
                        ]
                    },
                    ensure_ascii=False,
                )
            else:
                text = '{"items":[{"class":"text","text":"那我留着。","delay_ms":0}]}'
            return LLMTextResult(provider="openrouter", model="deepseek/deepseek-v4-flash", text=text)

        try:
            with patch("app.services.chat_service.get_contact", new=AsyncMock(return_value=contact)), patch(
                "app.services.chat_service.build_session", new=AsyncMock(return_value=session)
            ), patch("app.services.chat_service.llm_adapter.generate_reply", side_effect=fake_generate_reply):
                turn = await _prepare_turn_generation("chenpi", "不收")
        finally:
            settings.chat_agent_mode = previous_mode
            settings.chat_provider = previous_chat_provider
            settings.openrouter_model = previous_openrouter_model

        self.assertEqual(turn.text, "那我留着。")
        self.assertEqual(len(prompts), 2)
        self.assertIn("上次输出无效", prompts[1])

    async def test_tool_caption_does_not_trigger_second_reaction(self) -> None:
        result = LLMTextResult(
            provider="doubao",
            model="doubao-seed-character-251128",
            text="",
            tool_calls=[
                {
                    "function": {
                        "name": "send_sticker",
                        "arguments": '{"sticker_name":"sweat","emoji":"😅","caption":"我还没去呢，这些是之前收集的杭州照片。"}',
                    }
                }
            ],
        )

        with patch("app.services.character_tools._has_recent_sticker_in_two_turn_window", new=AsyncMock(return_value=False)), patch(
            "app.services.chat_service._generate_tool_reaction", new=AsyncMock()
        ) as reaction:
            turn = await _materialize_turn("chenyu", result, "你什么时候来的杭州？")

        self.assertEqual(turn.text, "我还没去呢，这些是之前收集的杭州照片。")
        self.assertEqual(turn.reaction_text, "")
        self.assertEqual(turn.used_tools, ["send_sticker"])
        self.assertFalse(reaction.called)

    async def test_single_agent_plan_turn_uses_messages_as_final_bubbles(self) -> None:
        result = LLMTextResult(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text=json.dumps(
                {
                    "messages": [
                        {"text": "先接住一下。", "delay_ms": 0},
                        {"text": "你把最烦的那段直接说给我。", "delay_ms": 2200},
                    ],
                    "tool_actions": [
                        {
                            "tool_name": "send_sticker",
                            "arguments": {"sticker_name": "点头", "emoji": "🙂", "caption": ""},
                        }
                    ],
                    "reply_mode": "multi_bubble",
                },
                ensure_ascii=False,
            ),
            tool_calls=[],
        )

        async def fake_execute_tool_calls(npc_id: str, tool_calls: list[dict[str, object]]) -> ToolExecutionResult:
            self.assertEqual(npc_id, "chenyu")
            self.assertEqual(tool_calls[0]["function"]["name"], "send_sticker")
            return ToolExecutionResult(
                used_tools=["send_sticker"],
                dispatches=[
                    ToolDispatch(
                        content_type="sticker",
                        payload={"sticker_name": "点头", "asset_label": "点头", "asset_emoji": "🙂"},
                    ),
                ],
            )

        with patch("app.services.chat_service.execute_tool_calls", new=fake_execute_tool_calls):
            turn = await _materialize_turn("chenyu", result, "我今天有点累。")

        self.assertEqual(turn.text, "先接住一下。\n你把最烦的那段直接说给我。")
        self.assertEqual(turn.used_tools, ["send_sticker"])
        self.assertEqual(turn.metadata["planned_bubbles"], ["先接住一下。", "你把最烦的那段直接说给我。"])
        self.assertEqual(turn.metadata["planned_bubble_delays_ms"], [0, 2200])
        self.assertEqual(turn.dispatches[0].content_type, "sticker")

    async def test_single_agent_items_keep_image_and_red_packet_order(self) -> None:
        result = LLMTextResult(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text=json.dumps(
                {
                    "items": [
                        {
                            "class": "text",
                            "text": "先给你看一眼。",
                            "caption": None,
                            "image_prompt": None,
                            "image_style": None,
                            "amount": None,
                            "blessing": None,
                            "delay_ms": 0,
                        },
                        {
                            "class": "image",
                            "text": None,
                            "caption": "",
                            "image_prompt": "废弃码头黄昏，手机随手拍",
                            "image_style": "candid_phone",
                            "amount": None,
                            "blessing": None,
                            "delay_ms": 1500,
                        },
                        {
                            "class": "text",
                            "text": "你看这张，亭子在后面。",
                            "caption": None,
                            "image_prompt": None,
                            "image_style": None,
                            "amount": None,
                            "blessing": None,
                            "delay_ms": 1200,
                        },
                        {
                            "class": "red_packet",
                            "text": None,
                            "caption": None,
                            "image_prompt": None,
                            "image_style": None,
                            "amount": 8.8,
                            "blessing": "压压惊",
                            "delay_ms": 800,
                        },
                        {
                            "class": "sticker",
                            "text": None,
                            "caption": None,
                            "image_prompt": None,
                            "image_style": None,
                            "amount": None,
                            "blessing": None,
                            "sticker_query": "无语",
                            "sticker_tone": "speechless",
                            "delay_ms": 600,
                        },
                    ]
                },
                ensure_ascii=False,
            ),
            tool_calls=[],
        )

        async def fake_execute_tool_calls(npc_id: str, tool_calls: list[dict[str, object]]) -> ToolExecutionResult:
            name = tool_calls[0]["function"]["name"]
            if name == "generate_chat_image":
                return ToolExecutionResult(
                    used_tools=["generate_chat_image"],
                    dispatches=[
                        ToolDispatch(
                            content_type="image",
                            payload={"image_url": "https://example.test/1.jpg", "image_prompt": "废弃码头黄昏，手机随手拍"},
                        )
                    ],
                )
            if name == "send_red_packet":
                return ToolExecutionResult(
                    used_tools=["send_red_packet"],
                    dispatches=[ToolDispatch(content_type="red_packet", payload={"amount": 8.8, "blessing": "压压惊"})],
                )
            if name == "send_sticker":
                return ToolExecutionResult(
                    used_tools=["send_sticker"],
                    dispatches=[ToolDispatch(content_type="sticker", payload={"sticker_url": "/stickers/test.jpg", "asset_label": "无语"})],
                )
            return ToolExecutionResult()

        with patch("app.services.chat_service.execute_tool_calls", new=AsyncMock(side_effect=fake_execute_tool_calls)) as execute_tools:
            turn = await _materialize_turn("chenyu", result, "图呢？")

        self.assertEqual([dispatch.content_type for dispatch in turn.dispatches], ["text", "_pending_tool", "text", "_pending_tool", "_pending_tool"])
        self.assertEqual([dispatch.payload.get("planned_content_type") for dispatch in turn.dispatches if dispatch.content_type == "_pending_tool"], ["image", "red_packet", "sticker"])
        self.assertEqual(turn.text, "先给你看一眼。\n你看这张，亭子在后面。")
        self.assertEqual(turn.used_tools, ["generate_chat_image", "send_red_packet", "send_sticker"])
        self.assertTrue(turn.metadata["ordered_plan"])
        self.assertEqual(turn.metadata["ordered_dispatch_delays_ms"], [0, 1500, 1200, 800, 600])
        execute_tools.assert_not_called()

    async def test_native_tool_call_can_schedule_moment_task(self) -> None:
        result = LLMTextResult(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text="",
            tool_calls=[
                {
                    "function": {
                        "name": "schedule_moment_task",
                        "arguments": {
                            "trigger_event": "用户说了一句让 NPC 被触动的话，适合稍后发一条克制的朋友圈。",
                            "posting_goal": "让用户感觉这件事留下了余温，但不公开点破。",
                            "content_background": {"scene": "夜路", "avoid": ["点名用户"]},
                            "publish_window_minutes": [30, 60],
                            "priority": 0.8,
                            "cooldown_key": "relationship_high_value_post",
                        },
                    }
                },
            ],
        )

        async def fake_execute_tool_calls(npc_id: str, tool_calls: list[dict[str, object]]) -> ToolExecutionResult:
            self.assertEqual(npc_id, "chenyu")
            self.assertEqual(tool_calls[0]["function"]["name"], "schedule_moment_task")
            return ToolExecutionResult(
                used_tools=["schedule_moment_task"],
                dispatches=[],
                metadata={"moment_task": {"task_id": "task-1"}},
            )

        with patch("app.services.chat_service._is_single_agent_mode", return_value=True), patch(
            "app.services.chat_service.execute_tool_calls", new=fake_execute_tool_calls
        ):
            turn = await _materialize_turn("chenyu", result, "我刚才那句是真心的。")

        self.assertEqual(turn.text, "")
        self.assertEqual(turn.used_tools, ["schedule_moment_task"])
        self.assertEqual(turn.dispatches, ())
        self.assertEqual(turn.metadata["moment_task"]["task_id"], "task-1")

    async def test_persist_ordered_items_uses_dispatch_order(self) -> None:
        turn = GeneratedTurn(
            provider="doubao",
            model="doubao-seed-2-0-pro-260215",
            text="先给你看一眼。\n你看这张。",
            used_tools=["generate_chat_image"],
            dispatches=(
                ToolDispatch(content_type="text", text="先给你看一眼。"),
                ToolDispatch(content_type="image", payload={"image_url": "https://example.test/1.jpg"}),
                ToolDispatch(content_type="text", text="你看这张。"),
            ),
            metadata={"ordered_plan": True, "ordered_dispatch_delays_ms": [0, 1500, 1200]},
        )

        with patch("app.services.chat_service.append_npc_message", new=AsyncMock()) as append_npc:
            await _persist_turn("chenyu", turn)

        self.assertEqual([call.kwargs["content_type"] for call in append_npc.await_args_list], ["text", "image", "text"])

    async def test_stream_message_events_checks_model_safety_before_persisting_reply(self) -> None:
        append_npc = AsyncMock()
        with patch("app.services.chat_service.get_contact", new=AsyncMock()), patch(
            "app.services.chat_service.append_user_message", new=AsyncMock()
        ), patch(
            "app.services.chat_service._prepare_turn_generation",
            new=AsyncMock(
                return_value=GeneratedTurn(
                    provider="doubao",
                    model="doubao-seed-character-251128",
                    text="不该展示的回复",
                    used_tools=[],
                )
            ),
        ), patch(
            "app.services.chat_service.assess_model_text",
            return_value=SafetyAssessment(status="block", category="explicit", reason="blocked", user_guidance=""),
        ), patch(
            "app.services.chat_service._build_safety_response",
            new=AsyncMock(
                return_value=SendMessageResponse(
                    session=self._session_stub(),
                    source="fallback",
                    model="safety-fallback",
                    used_tools=[],
                    safety=SafetyAssessment(status="block", category="explicit", reason="blocked", user_guidance=""),
                )
            ),
        ), patch(
            "app.services.chat_service.append_npc_message",
            new=append_npc,
        ), patch(
            "app.services.chat_service.asyncio.sleep",
            new=AsyncMock(),
        ), patch(
            "app.services.chat_service.build_session",
            new=AsyncMock(return_value=self._session_stub()),
        ):
            events = [item async for item in stream_message_events("chenpi", "你在吗？")]

        self.assertFalse(append_npc.called)
        event_names = [item["event"] for item in events]
        self.assertNotIn("reply_delta", event_names)
        self.assertEqual(event_names[-1], "final")

    async def test_complete_single_agent_tool_loop_preserves_reasoning(self) -> None:
        from app.services.chat_service import _complete_single_agent_tool_loop
        from app.services.llm_adapter import LLMTextResult
        from app.services.character_tools import ToolExecutionResult
        from unittest.mock import AsyncMock, patch

        tool_result = LLMTextResult(
            provider="openrouter",
            model="deepseek/deepseek-v4-flash",
            text="我将调用发送消息工具。",
            tool_calls=[{
                "id": "call_send",
                "type": "function",
                "function": {
                    "name": "send_chat_message",
                    "arguments": '{"content_parts":[{"type":"text","text":"你好！"}]}'
                }
            }],
            reasoning="Thinking process here.",
            reasoning_details=[{"type": "reasoning.text", "text": "Thinking process here."}]
        )

        captured_history = []
        async def fake_agenerate_reply(**kwargs):
            captured_history.extend(kwargs["history"])
            return LLMTextResult(provider="openrouter", model="deepseek/deepseek-v4-flash", text="最终回复")

        async def fake_execute_tool_calls(npc_id: str, tool_calls: list[dict[str, object]]) -> ToolExecutionResult:
            return ToolExecutionResult(
                used_tools=["send_chat_message"],
                metadata={
                    "tool_results": [{
                        "tool_call_id": "call_send",
                        "name": "send_chat_message",
                        "content": '{"status":"success"}'
                    }]
                }
            )

        with patch("app.services.chat_service.llm_adapter.agenerate_reply", new=fake_agenerate_reply), patch(
            "app.services.chat_service.execute_tool_calls", new=fake_execute_tool_calls
        ):
            await _complete_single_agent_tool_loop(
                npc_id="chenpi",
                contact_name="陈皮",
                system_prompt="system",
                history_messages=[],
                user_content="hello",
                tool_result=tool_result,
                temperature=0.7,
                top_p=0.9,
                reasoning_effort="medium",
            )

        # Check that reasoning and reasoning_details are in the assistant message in history
        assistant_msg = next(msg for msg in captured_history if msg["role"] == "assistant")
        self.assertEqual(assistant_msg["reasoning"], "Thinking process here.")
        self.assertEqual(assistant_msg["reasoning_content"], "Thinking process here.")
        self.assertEqual(assistant_msg["reasoning_details"], [{"type": "reasoning.text", "text": "Thinking process here."}])
