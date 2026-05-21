from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.core.config import get_settings
from app.schemas.moments import MomentTaskContent
from app.schemas.single_agent import SingleAgentTurnPlan
from app.services.doubao_client import DoubaoClient
from app.services.llm_adapter import LLMAdapter, LLMTextResult
from app.services.openrouter_client import OpenRouterClient, extract_reasoning
from app.services.structured_output import build_json_schema_response_format


class _DummyResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def __enter__(self) -> "_DummyResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

class DoubaoClientTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = get_settings()
        self.snapshot = {
            "doubao_api_key": self.settings.doubao_api_key,
            "doubao_base_url": self.settings.doubao_base_url,
            "doubao_timeout_seconds": self.settings.doubao_timeout_seconds,
            "openrouter_api_key": self.settings.openrouter_api_key,
            "openrouter_base_url": self.settings.openrouter_base_url,
            "openrouter_timeout_seconds": self.settings.openrouter_timeout_seconds,
        }

    def tearDown(self) -> None:
        for key, value in self.snapshot.items():
            setattr(self.settings, key, value)

    def test_generate_chat_includes_chat_optimization_params(self) -> None:
        self.settings.doubao_api_key = "test-key"
        client = DoubaoClient()

        with patch("app.services.doubao_client.request.urlopen", return_value=_DummyResponse({"choices": [], "usage": {}})) as urlopen:
            client.generate_chat(
                messages=[{"role": "user", "content": "hello"}],
                model="doubao-seed-2-0-pro-260215",
                temperature=0.8,
                max_output_tokens=1200,
                tools=[{"type": "function", "function": {"name": "test_tool"}}],
                tool_choice={"type": "function", "function": {"name": "test_tool"}},
                top_p=0.8,
                frequency_penalty=0.25,
                presence_penalty=0.15,
                reasoning_effort="medium",
                parallel_tool_calls=False,
                thinking="enabled",
            )

        req = urlopen.call_args.args[0]
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["max_tokens"], 1200)
        self.assertEqual(body["top_p"], 0.8)
        self.assertEqual(body["frequency_penalty"], 0.25)
        self.assertEqual(body["presence_penalty"], 0.15)
        self.assertEqual(body["reasoning_effort"], "medium")
        self.assertEqual(body["thinking"], {"type": "enabled"})
        self.assertFalse(body["parallel_tool_calls"])
        self.assertEqual(body["tool_choice"], {"type": "function", "function": {"name": "test_tool"}})

    def test_generate_chat_includes_response_format_when_provided(self) -> None:
        self.settings.doubao_api_key = "test-key"
        client = DoubaoClient()

        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": "single_agent_turn_plan",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {"messages": {"type": "array"}},
                    "required": ["messages"],
                    "additionalProperties": False,
                },
            },
        }

        with patch("app.services.doubao_client.request.urlopen", return_value=_DummyResponse({"choices": [], "usage": {}})) as urlopen:
            client.generate_chat(
                messages=[{"role": "user", "content": "hello"}],
                model="doubao-seed-2-0-pro-260215",
                temperature=0.8,
                max_output_tokens=1200,
                response_format=response_format,
            )

        req = urlopen.call_args.args[0]
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["response_format"], response_format)

    def test_openrouter_generate_chat_requires_parameters_for_structured_output(self) -> None:
        self.settings.openrouter_api_key = "test-key"
        client = OpenRouterClient()

        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": "single_agent_turn_plan",
                "strict": True,
                "schema": {"type": "object", "properties": {"items": {"type": "array"}}, "required": ["items"], "additionalProperties": False},
            },
        }

        with patch("app.services.openrouter_client.request.urlopen", return_value=_DummyResponse({"choices": [], "usage": {}})) as urlopen:
            client.generate_chat(
                messages=[{"role": "user", "content": "hello"}],
                model="deepseek/deepseek-v4-pro",
                temperature=0.6,
                max_output_tokens=800,
                response_format=response_format,
            )

        req = urlopen.call_args.args[0]
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["response_format"], response_format)
        self.assertEqual(body["provider"], {"require_parameters": True})
        self.assertNotIn("parallel_tool_calls", body)

    def test_openrouter_generate_chat_includes_parallel_tool_calls_only_with_tools(self) -> None:
        self.settings.openrouter_api_key = "test-key"
        client = OpenRouterClient()

        tools = [
            {
                "type": "function",
                "function": {
                    "name": "share_post",
                    "description": "share a post",
                    "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
                },
            }
        ]

        with patch("app.services.openrouter_client.request.urlopen", return_value=_DummyResponse({"choices": [], "usage": {}})) as urlopen:
            client.generate_chat(
                messages=[{"role": "user", "content": "hello"}],
                model="deepseek/deepseek-v4-pro",
                temperature=0.6,
                max_output_tokens=800,
                tools=tools,
                parallel_tool_calls=False,
            )

        req = urlopen.call_args.args[0]
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["tools"], tools)
        self.assertFalse(body["parallel_tool_calls"])

    def test_openrouter_generate_chat_includes_reasoning_payload(self) -> None:
        self.settings.openrouter_api_key = "test-key"
        client = OpenRouterClient()

        with patch("app.services.openrouter_client.request.urlopen", return_value=_DummyResponse({"choices": [], "usage": {}})) as urlopen:
            client.generate_chat(
                messages=[{"role": "user", "content": "hello"}],
                model="deepseek/deepseek-v4-flash",
                temperature=0.6,
                max_output_tokens=800,
                reasoning={"effort": "medium"},
            )

        req = urlopen.call_args.args[0]
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["reasoning"], {"effort": "medium"})
        self.assertNotIn("reasoning_effort", body)

    def test_generate_chat_enables_thinking_for_instructor_path(self) -> None:
        self.settings.doubao_api_key = "test-key"
        client = DoubaoClient()
        captured: dict[str, object] = {}

        class _Completions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SingleAgentTurnPlan(items=[{"class": "text", "text": "在。", "delay_ms": 0}])

        client._instructor_client = SimpleNamespace(chat=SimpleNamespace(completions=_Completions()))  # type: ignore[assignment]

        client.generate_chat(
            messages=[{"role": "user", "content": "hello"}],
            model="doubao-seed-2-0-pro-260215",
            temperature=0.8,
            max_output_tokens=1200,
            response_format=SingleAgentTurnPlan,
            thinking="enabled",
        )

        self.assertEqual(captured["extra_body"], {"thinking": {"type": "enabled"}})

    def test_generate_chat_normalizes_legacy_auto_thinking_to_enabled(self) -> None:
        self.settings.doubao_api_key = "test-key"
        client = DoubaoClient()
        captured: dict[str, object] = {}

        class _Completions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SingleAgentTurnPlan(items=[{"class": "text", "text": "在。", "delay_ms": 0}])

        client._instructor_client = SimpleNamespace(chat=SimpleNamespace(completions=_Completions()))  # type: ignore[assignment]

        client.generate_chat(
            messages=[{"role": "user", "content": "hello"}],
            model="doubao-seed-2-0-pro-260215",
            temperature=0.8,
            max_output_tokens=1200,
            response_format=SingleAgentTurnPlan,
            thinking="auto",
        )

        self.assertEqual(captured["extra_body"], {"thinking": {"type": "enabled"}})

    def test_generate_chat_omits_reasoning_effort_when_thinking_disabled_for_instructor_path(self) -> None:
        self.settings.doubao_api_key = "test-key"
        client = DoubaoClient()
        captured: dict[str, object] = {}

        class _Completions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SingleAgentTurnPlan(items=[{"class": "text", "text": "在。", "delay_ms": 0}])

        client._instructor_client = SimpleNamespace(chat=SimpleNamespace(completions=_Completions()))  # type: ignore[assignment]

        client.generate_chat(
            messages=[{"role": "user", "content": "hello"}],
            model="doubao-seed-2-0-pro-260215",
            temperature=0.8,
            max_output_tokens=1200,
            response_format=SingleAgentTurnPlan,
            thinking="disabled",
            reasoning_effort="medium",
        )

        self.assertEqual(captured["extra_body"], {"thinking": {"type": "disabled"}})

    def test_chat_mode_identifies_deepseek_v4_pro_model(self) -> None:
        from app.services.chat_mode import is_openrouter_deepseek_v4_pro_model, is_openrouter_deepseek_chat_model
        
        self.assertTrue(is_openrouter_deepseek_v4_pro_model("openrouter", "deepseek/deepseek-v4-pro"))
        self.assertFalse(is_openrouter_deepseek_v4_pro_model("openrouter", "deepseek/deepseek-v4-flash"))
        self.assertFalse(is_openrouter_deepseek_v4_pro_model("doubao", "deepseek/deepseek-v4-pro"))
        
        self.assertTrue(is_openrouter_deepseek_chat_model("openrouter", "deepseek/deepseek-v4-pro"))

    def test_single_agent_runtime_preserves_reasoning_effort_for_deepseek_pro(self) -> None:
        from app.services.single_agent_runtime import build_single_agent_request
        from app.services.chat_mode import OPENROUTER_DEEPSEEK_V4_PRO_MODEL
        from app.services.character_runtime import RuntimeContact
        from app.schemas.chat import (
            ChatSessionResponse,
            ContactSummary,
            RelationshipSnapshot,
            MemorySnapshot,
            SecretStateSnapshot,
            UserProfileSnapshot,
        )

        contact = RuntimeContact(
            id="npc_1",
            slug="npc-1",
            version=1,
            name="陆沉",
            age=29,
            role="photographer",
            role_label="独立建筑摄影师",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            gender="male",
        )

        session = ChatSessionResponse(
            contact=ContactSummary(id="npc_1", name="陆沉", role="独立建筑摄影师", unread=0),
            current_time="2026-05-21T12:00:00",
            messages=[],
            relationship=RelationshipSnapshot(stage_code="", stage_label="", summary=""),
            memory=MemorySnapshot(summary="", ta_perception="观察中"),
            secret_state=SecretStateSnapshot(),
            visible_signals=[],
            social_topic_cards="",
            known_people=[],
            tool_capabilities=[],
            user_profile=UserProfileSnapshot(nickname="用户", gender="female"),
        )

        snapshot = {
            "chat_provider": self.settings.chat_provider,
            "openrouter_model": self.settings.openrouter_model,
            "single_agent_chat_reasoning_effort": self.settings.single_agent_chat_reasoning_effort,
        }
        self.settings.chat_provider = "openrouter"
        self.settings.openrouter_model = OPENROUTER_DEEPSEEK_V4_PRO_MODEL
        self.settings.single_agent_chat_reasoning_effort = "high"

        try:
            req = build_single_agent_request(
                contact=contact,
                session=session,
                user_text="hello",
            )
            # Should have reasoning effort high even when use_native_json is True
            self.assertEqual(req.reasoning_effort, "high")
        finally:
            for key, value in snapshot.items():
                setattr(self.settings, key, value)


class LLMAdapterToolFallbackTests(unittest.TestCase):
    def test_doubao_reply_preserves_multimodal_content_blocks(self) -> None:
        adapter = LLMAdapter()
        adapter.settings.doubao_api_key = "doubao-key"
        adapter.settings.chat_provider = "doubao"

        captured_messages: list[dict[str, object]] = []

        def fake_generate_chat(**kwargs):
            captured_messages.extend(kwargs["messages"])
            return {
                "choices": [{"message": {"content": "看到了。"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            }

        adapter.doubao.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        result = adapter.generate_reply(
            system_prompt="system",
            history=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "你看看这张图"},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,abc"}},
                    ],
                }
            ],
            user_message=[
                {"type": "text", "text": "这是刚发来的图片"},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,def"}},
            ],
            npc_name="苏念",
        )

        self.assertEqual(result.provider, "doubao")
        self.assertIsInstance(captured_messages[1]["content"], list)
        self.assertIsInstance(captured_messages[2]["content"], list)
        self.assertEqual(captured_messages[2]["content"][1]["image_url"]["url"], "data:image/jpeg;base64,def")

    def test_structured_reply_skips_providers_without_schema_support(self) -> None:
        adapter = LLMAdapter()
        adapter.settings.doubao_api_key = "doubao-key"
        adapter.settings.minimax_api_key = "minimax-key"
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.xai_api_key = "grok-key"
        adapter.settings.chat_provider = "doubao"

        calls: list[str] = []

        def fail_doubao(**kwargs):
            calls.append("doubao")
            raise RuntimeError("doubao failed")

        def openrouter_reply(**kwargs):
            calls.append("openrouter")
            return LLMTextResult(
                text='{"messages":[{"text":"在。"}]}',
                provider="openrouter",
                model="deepseek/deepseek-v4-flash",
            )

        def forbidden_provider(**kwargs):
            self.fail("provider without tool support should not be used for forced tool calls")

        adapter._generate_doubao_reply = fail_doubao
        adapter._generate_openrouter_reply = openrouter_reply
        adapter._generate_minimax_reply = forbidden_provider
        adapter._generate_grok_reply = forbidden_provider

        result = adapter.generate_reply(
            system_prompt="system",
            history=[],
            user_message="hi",
            npc_name="陆沉",
            response_format={"type": "json_schema", "json_schema": {"name": "single_agent_turn_plan", "strict": True, "schema": {"type": "object"}}},
        )

        self.assertEqual(calls, ["doubao", "openrouter"])
        self.assertEqual(result.provider, "openrouter")

    def test_generate_structured_json_passes_native_schema_without_sampling_penalties(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "doubao_api_key": adapter.settings.doubao_api_key,
            "summary_provider": adapter.settings.summary_provider,
        }
        adapter.settings.doubao_api_key = "doubao-key"
        adapter.settings.summary_provider = "doubao"
        response_format = build_json_schema_response_format(MomentTaskContent, name="moments_content", require_all_properties=True)
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "moment_copy": "今天先到这里。",
                                    "text": "",
                                    "teaser": "今天先到这里。",
                                    "location_hint": "",
                                    "interaction_hook": "",
                                    "images": [],
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.doubao.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        try:
            result = adapter.generate_structured_json(
                task_name="moments_task_content",
                system_prompt="system",
                user_payload={"event": "test"},
                response_format=response_format,
                response_model=MomentTaskContent,
                thinking="disabled",
            )

            self.assertEqual(result["moment_copy"], "今天先到这里。")
            self.assertEqual(captured["response_format"], response_format)
            self.assertEqual(captured["thinking"], "disabled")
            self.assertNotIn("frequency_penalty", captured)
            self.assertNotIn("presence_penalty", captured)
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

    def test_openrouter_generate_structured_json_handles_thinking(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "openrouter_api_key": adapter.settings.openrouter_api_key,
            "summary_provider": adapter.settings.summary_provider,
            "openrouter_summary_model": adapter.settings.openrouter_summary_model,
        }
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.summary_provider = "openrouter"
        adapter.settings.openrouter_summary_model = "deepseek/deepseek-v4-pro"
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [{"message": {"content": '{"moment_copy": "test", "text": "", "teaser": "", "location_hint": "", "interaction_hook": "", "images": []}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.openrouter.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        response_format = build_json_schema_response_format(MomentTaskContent, name="moments_content", require_all_properties=True)

        try:
            adapter.generate_structured_json(
                task_name="moments_task_content",
                system_prompt="system",
                user_payload={"event": "test"},
                response_format=response_format,
                response_model=MomentTaskContent,
                thinking="disabled",
            )
            self.assertEqual(captured["reasoning"], {"max_tokens": 0})

            adapter.generate_structured_json(
                task_name="moments_task_content",
                system_prompt="system",
                user_payload={"event": "test"},
                response_format=response_format,
                response_model=MomentTaskContent,
                thinking="enabled",
            )
            self.assertEqual(captured["reasoning"], {"effort": "high"})
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

    def test_doubao_lite_chat_json_schema_disables_thinking_and_penalties(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "doubao_api_key": adapter.settings.doubao_api_key,
            "chat_provider": adapter.settings.chat_provider,
            "doubao_chat_model": adapter.settings.doubao_chat_model,
            "doubao_thinking": adapter.settings.doubao_thinking,
            "doubao_frequency_penalty": adapter.settings.doubao_frequency_penalty,
            "doubao_presence_penalty": adapter.settings.doubao_presence_penalty,
        }
        adapter.settings.doubao_api_key = "doubao-key"
        adapter.settings.chat_provider = "doubao"
        adapter.settings.doubao_chat_model = "doubao-seed-2-0-lite-260428"
        adapter.settings.doubao_thinking = "enabled"
        adapter.settings.doubao_frequency_penalty = 0.25
        adapter.settings.doubao_presence_penalty = 0.35
        response_format = build_json_schema_response_format(SingleAgentTurnPlan, name="single_agent_turn_plan")
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [{"message": {"content": '{"items":[{"class":"text","text":"在。","delay_ms":0}]}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.doubao.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        try:
            result = adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                response_format=response_format,
                reasoning_effort="medium",
            )
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

        self.assertEqual(result.model, "doubao-seed-2-0-lite-260428")
        self.assertEqual(captured["response_format"], response_format)
        self.assertEqual(captured["thinking"], "disabled")
        self.assertIsNone(captured.get("reasoning_effort"))
        self.assertIsNone(captured["frequency_penalty"])
        self.assertIsNone(captured["presence_penalty"])

    def test_openrouter_chat_json_schema_disables_optional_parameters(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "openrouter_api_key": adapter.settings.openrouter_api_key,
            "chat_provider": adapter.settings.chat_provider,
            "openrouter_model": adapter.settings.openrouter_model,
            "openrouter_top_p": adapter.settings.openrouter_top_p,
            "openrouter_frequency_penalty": adapter.settings.openrouter_frequency_penalty,
            "openrouter_presence_penalty": adapter.settings.openrouter_presence_penalty,
        }
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.chat_provider = "openrouter"
        adapter.settings.openrouter_model = "openai/gpt-4o"
        adapter.settings.openrouter_top_p = 0.9
        adapter.settings.openrouter_frequency_penalty = 0.25
        adapter.settings.openrouter_presence_penalty = 0.35
        response_format = build_json_schema_response_format(SingleAgentTurnPlan, name="single_agent_turn_plan")
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [{"message": {"content": '{"items":[{"class":"text","text":"在。","delay_ms":0}]}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.openrouter.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        try:
            result = adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                response_format=response_format,
                reasoning_effort="medium",
            )
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

        self.assertEqual(result.model, "openai/gpt-4o")
        self.assertEqual(captured["response_format"], response_format)
        self.assertEqual(captured["provider"], {"require_parameters": True})
        self.assertIsNone(captured["top_p"])
        self.assertIsNone(captured.get("reasoning_effort"))
        self.assertIsNone(captured["reasoning"])
        self.assertIsNone(captured["frequency_penalty"])
        self.assertIsNone(captured["presence_penalty"])

    def test_native_schema_helper_strips_unsupported_constraints_and_requires_all_fields(self) -> None:
        response_format = build_json_schema_response_format(MomentTaskContent, name="moments_content", require_all_properties=True)
        schema_text = json.dumps(response_format["json_schema"]["schema"], ensure_ascii=False)

        for unsupported in ("maxItems", "minimum", "maximum", "default", "title", "pattern", "format"):
            self.assertNotIn(unsupported, schema_text)

        schema = response_format["json_schema"]["schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(
            schema["required"],
            ["moment_copy", "text", "teaser", "location_hint", "interaction_hook", "images"],
        )

    def test_openrouter_extract_reasoning(self) -> None:
        # 1. Test choices[0].message.reasoning (string)
        payload1 = {
            "choices": [{
                "message": {
                    "content": "Hello",
                    "reasoning": "This is reasoning text."
                }
            }]
        }
        res, details = extract_reasoning(payload1)
        self.assertEqual(res, "This is reasoning text.")
        self.assertIsNone(details)

        # 2. Test choices[0].message.reasoning_content (string)
        payload2 = {
            "choices": [{
                "message": {
                    "content": "Hello",
                    "reasoning_content": "This is deepseek reasoning."
                }
            }]
        }
        res, details = extract_reasoning(payload2)
        self.assertEqual(res, "This is deepseek reasoning.")
        self.assertIsNone(details)

        # 3. Test choices[0].message.reasoning_details (list)
        payload3 = {
            "choices": [{
                "message": {
                    "content": "Hello",
                    "reasoning": "Some reasoning",
                    "reasoning_details": [{"type": "reasoning.text", "text": "Some reasoning"}]
                }
            }]
        }
        res, details = extract_reasoning(payload3)
        self.assertEqual(res, "Some reasoning")
        self.assertEqual(details, [{"type": "reasoning.text", "text": "Some reasoning"}])

        # 4. Test missing reasoning
        payload4 = {
            "choices": [{
                "message": {
                    "content": "Hello"
                }
            }]
        }
        res, details = extract_reasoning(payload4)
        self.assertIsNone(res)
        self.assertIsNone(details)

    def test_openrouter_generate_reply_populates_reasoning(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "openrouter_api_key": adapter.settings.openrouter_api_key,
            "chat_provider": adapter.settings.chat_provider,
        }
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.chat_provider = "openrouter"

        def fake_generate_chat(**kwargs):
            return {
                "choices": [{
                    "message": {
                        "content": "你好！",
                        "reasoning": "Thinking process here.",
                        "reasoning_details": [{"type": "reasoning.text", "text": "Thinking process here."}]
                    }
                }],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.openrouter.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        try:
            result = adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
            )
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

        self.assertEqual(result.provider, "openrouter")
        self.assertEqual(result.text, "你好！")
        self.assertEqual(result.reasoning, "Thinking process here.")
        self.assertEqual(result.reasoning_details, [{"type": "reasoning.text", "text": "Thinking process here."}])

    def test_openrouter_generate_reply_sends_reasoning_and_preserves_history(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "openrouter_api_key": adapter.settings.openrouter_api_key,
            "chat_provider": adapter.settings.chat_provider,
        }
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.chat_provider = "openrouter"
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [{"message": {"content": "你好！"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.openrouter.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        try:
            adapter.generate_reply(
                system_prompt="system",
                history=[
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "search_moments", "arguments": "{}"}}],
                        "reasoning": "Thinking process here.",
                        "reasoning_details": [{"type": "reasoning.text", "text": "Thinking process here."}],
                    },
                    {"role": "tool", "tool_call_id": "call_1", "name": "search_moments", "content": '{"items":[]}'},
                ],
                user_message="继续",
                npc_name="陈皮",
                reasoning_effort="medium",
            )
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

        self.assertEqual(captured["reasoning"], {"effort": "high"})
        assistant_msg = next(msg for msg in captured["messages"] if msg["role"] == "assistant")
        self.assertEqual(assistant_msg["reasoning"], "Thinking process here.")
        self.assertEqual(assistant_msg["reasoning_details"], [{"type": "reasoning.text", "text": "Thinking process here."}])

    def test_openrouter_deepseek_flash_normalizes_reasoning_effort(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "openrouter_api_key": adapter.settings.openrouter_api_key,
            "chat_provider": adapter.settings.chat_provider,
            "openrouter_model": adapter.settings.openrouter_model,
        }
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.chat_provider = "openrouter"
        adapter.settings.openrouter_model = "deepseek/deepseek-v4-flash"
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [{"message": {"content": "你好！"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.openrouter.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        try:
            adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                reasoning_effort="",
            )
            self.assertIsNone(captured["reasoning"])

            adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                reasoning_effort="low",
            )
            self.assertEqual(captured["reasoning"], {"effort": "high"})

            adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                reasoning_effort="xhigh",
            )
            self.assertEqual(captured["reasoning"], {"effort": "xhigh"})
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

    def test_openrouter_deepseek_pro_normalizes_reasoning_effort(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "openrouter_api_key": adapter.settings.openrouter_api_key,
            "chat_provider": adapter.settings.chat_provider,
            "openrouter_model": adapter.settings.openrouter_model,
        }
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.chat_provider = "openrouter"
        adapter.settings.openrouter_model = "deepseek/deepseek-v4-pro"
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [{"message": {"content": "你好！"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.openrouter.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        try:
            adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                reasoning_effort="low",
            )
            self.assertEqual(captured["reasoning"], {"effort": "high"})

            adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                reasoning_effort="max",
            )
            self.assertEqual(captured["reasoning"], {"effort": "xhigh"})
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

    def test_openrouter_deepseek_allows_reasoning_under_native_schema(self) -> None:
        adapter = LLMAdapter()
        snapshot = {
            "openrouter_api_key": adapter.settings.openrouter_api_key,
            "chat_provider": adapter.settings.chat_provider,
            "openrouter_model": adapter.settings.openrouter_model,
        }
        adapter.settings.openrouter_api_key = "openrouter-key"
        adapter.settings.chat_provider = "openrouter"
        adapter.settings.openrouter_model = "deepseek/deepseek-v4-pro"
        captured: dict[str, object] = {}

        def fake_generate_chat(**kwargs):
            captured.update(kwargs)
            return {
                "choices": [{"message": {"content": '{"items":[]}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 20},
            }

        adapter.openrouter.generate_chat = fake_generate_chat  # type: ignore[method-assign]

        response_format = build_json_schema_response_format(SingleAgentTurnPlan, name="single_agent_turn_plan")

        try:
            adapter.generate_reply(
                system_prompt="system",
                history=[],
                user_message="hello",
                npc_name="陈皮",
                response_format=response_format,
                reasoning_effort="high",
            )
            self.assertEqual(captured["reasoning"], {"effort": "high"})
        finally:
            for key, value in snapshot.items():
                setattr(adapter.settings, key, value)

