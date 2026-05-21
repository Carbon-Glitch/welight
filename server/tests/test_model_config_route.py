from __future__ import annotations

import unittest
from unittest.mock import patch

from app.api.routes.model_config import get_model_config, update_model_config
from app.core.config import get_settings
from app.schemas.model_config import UpdateModelConfigRequest
from app.services.llm_adapter import llm_adapter


class ModelConfigRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = get_settings()
        self.snapshot = {
            "chat_provider": self.settings.chat_provider,
            "chat_agent_mode": self.settings.chat_agent_mode,
            "doubao_chat_model": self.settings.doubao_chat_model,
            "minimax_chat_model": self.settings.minimax_chat_model,
            "openrouter_model": self.settings.openrouter_model,
            "openrouter_summary_model": self.settings.openrouter_summary_model,
            "xai_model": self.settings.xai_model,
            "summary_provider": self.settings.summary_provider,
            "doubao_summary_model": self.settings.doubao_summary_model,
            "minimax_summary_model": self.settings.minimax_summary_model,
            "backend_model": self.settings.backend_model,
            "xai_image_model": self.settings.xai_image_model,
            "doubao_api_key": self.settings.doubao_api_key,
            "minimax_api_key": self.settings.minimax_api_key,
            "openrouter_api_key": self.settings.openrouter_api_key,
        }

    def tearDown(self) -> None:
        for key, value in self.snapshot.items():
            setattr(self.settings, key, value)

    def test_get_model_config_returns_backend_model(self) -> None:
        self.settings.summary_provider = "doubao"
        self.settings.doubao_summary_model = "summary-a"
        self.settings.backend_model = "backend-a"

        result = get_model_config()

        self.assertEqual(result.summary_model, "summary-a")
        self.assertEqual(result.backend_model, "backend-a")

    def test_model_config_defaults_use_openrouter_deepseek_v4_pro_for_backend(self) -> None:
        self.assertEqual(self.settings.summary_provider, "openrouter")
        self.assertEqual(self.settings.openrouter_summary_model, "deepseek/deepseek-v4-pro")
        self.assertEqual(self.settings.backend_model, "deepseek/deepseek-v4-pro")
        self.assertEqual(self.settings.next_step_provider, "openrouter")
        self.assertEqual(self.settings.next_step_model, "deepseek/deepseek-v4-pro")

    def test_update_model_config_switches_chat_agent_mode_and_openrouter_chat_model(self) -> None:
        with patch("app.api.routes.model_config.save_runtime_model_config") as save_config:
            result = update_model_config(
                UpdateModelConfigRequest(
                    chat_agent_mode="single",
                    chat_provider="openrouter",
                    chat_model="deepseek/deepseek-v4-pro",
                )
            )

        self.assertEqual(self.settings.chat_agent_mode, "single")
        self.assertEqual(self.settings.chat_provider, "openrouter")
        self.assertEqual(self.settings.openrouter_model, "deepseek/deepseek-v4-pro")
        self.assertEqual(result.chat_agent_mode, "single")
        self.assertEqual(result.chat_model, "deepseek/deepseek-v4-pro")
        save_config.assert_called_once_with(self.settings)

    def test_openrouter_chat_and_summary_models_are_independent(self) -> None:
        self.settings.chat_provider = "openrouter"
        self.settings.summary_provider = "openrouter"
        self.settings.openrouter_model = "deepseek/deepseek-v4-flash"
        self.settings.openrouter_summary_model = "deepseek/deepseek-v4-pro"
        self.settings.backend_model = "deepseek/deepseek-v4-pro"

        with patch("app.api.routes.model_config.save_runtime_model_config"):
            chat_result = update_model_config(UpdateModelConfigRequest(chat_model="bytedance-seed/seed-2.0-lite"))

        self.assertEqual(self.settings.openrouter_model, "bytedance-seed/seed-2.0-lite")
        self.assertEqual(self.settings.openrouter_summary_model, "deepseek/deepseek-v4-pro")
        self.assertEqual(chat_result.chat_model, "bytedance-seed/seed-2.0-lite")
        self.assertEqual(chat_result.summary_model, "deepseek/deepseek-v4-pro")

        with patch("app.api.routes.model_config.save_runtime_model_config"):
            summary_result = update_model_config(UpdateModelConfigRequest(backend_model="deepseek/deepseek-v4-flash"))

        self.assertEqual(self.settings.openrouter_model, "bytedance-seed/seed-2.0-lite")
        self.assertEqual(self.settings.openrouter_summary_model, "deepseek/deepseek-v4-flash")
        self.assertEqual(self.settings.backend_model, "deepseek/deepseek-v4-flash")
        self.assertEqual(summary_result.chat_model, "bytedance-seed/seed-2.0-lite")
        self.assertEqual(summary_result.summary_model, "deepseek/deepseek-v4-flash")

    def test_update_model_config_syncs_backend_model_with_summary_provider(self) -> None:
        self.settings.summary_provider = "doubao"
        self.settings.doubao_summary_model = "summary-a"
        self.settings.backend_model = "backend-a"

        with patch("app.api.routes.model_config.save_runtime_model_config"):
            result = update_model_config(
                UpdateModelConfigRequest(summary_provider="minimax", backend_model="backend-b")
            )

        self.assertEqual(self.settings.summary_provider, "minimax")
        self.assertEqual(self.settings.minimax_summary_model, "backend-b")
        self.assertEqual(self.settings.backend_model, "backend-b")
        self.assertEqual(result.summary_model, "backend-b")
        self.assertEqual(result.backend_model, "backend-b")

    def test_update_model_config_does_not_overwrite_real_keys_with_masked_values(self) -> None:
        self.settings.doubao_api_key = "real-doubao-key"
        self.settings.openrouter_api_key = "real-openrouter-key"

        with patch("app.api.routes.model_config.save_runtime_model_config"):
            update_model_config(
                UpdateModelConfigRequest(
                    doubao_api_key="real****-key",
                    openrouter_api_key="real****-key",
                )
            )

        self.assertEqual(self.settings.doubao_api_key, "real-doubao-key")
        self.assertEqual(self.settings.openrouter_api_key, "real-openrouter-key")

    def test_structured_backend_tasks_use_backend_model(self) -> None:
        self.settings.summary_provider = "doubao"
        self.settings.backend_model = "backend-task-model"
        self.settings.doubao_api_key = "test-key"

        payload = {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {}}
        with patch.object(llm_adapter.doubao, "generate_chat", return_value=payload) as generate_chat:
            result = llm_adapter.generate_structured_json(
                task_name="test_task",
                system_prompt="return json",
                user_payload={"input": "value"},
            )

        self.assertEqual(result, {"ok": True})
        self.assertEqual(generate_chat.call_args.kwargs["model"], "backend-task-model")

    def test_openrouter_structured_backend_tasks_use_backend_model(self) -> None:
        self.settings.summary_provider = "openrouter"
        self.settings.backend_model = "backend-openrouter-model"
        self.settings.openrouter_api_key = "test-key"

        payload = {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {}}
        with patch.object(llm_adapter.openrouter, "generate_chat", return_value=payload) as generate_chat:
            result = llm_adapter.generate_structured_json(
                task_name="test_task",
                system_prompt="return json",
                user_payload={"input": "value"},
            )

        self.assertEqual(result, {"ok": True})
        self.assertEqual(generate_chat.call_args.kwargs["model"], "backend-openrouter-model")

    def test_openrouter_structured_fallback_uses_openrouter_summary_model(self) -> None:
        self.settings.summary_provider = "doubao"
        self.settings.backend_model = "doubao-backend-model"
        self.settings.openrouter_summary_model = "deepseek/deepseek-v4-flash"
        self.settings.doubao_api_key = "doubao-key"
        self.settings.minimax_api_key = ""
        self.settings.openrouter_api_key = "openrouter-key"

        payload = {"choices": [{"message": {"content": '{"ok": true}'}}], "usage": {}}
        with patch.object(llm_adapter.doubao, "generate_chat", side_effect=RuntimeError("doubao down")), patch.object(
            llm_adapter.openrouter, "generate_chat", return_value=payload
        ) as generate_chat:
            result = llm_adapter.generate_structured_json(
                task_name="test_task",
                system_prompt="return json",
                user_payload={"input": "value"},
            )

        self.assertEqual(result, {"ok": True})
        self.assertEqual(generate_chat.call_args.kwargs["model"], "deepseek/deepseek-v4-flash")
