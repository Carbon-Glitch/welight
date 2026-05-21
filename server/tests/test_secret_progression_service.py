from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.services.secret_progression_service import build_secret_context, evaluate_secret_progression  # noqa: E402


class SecretProgressionServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_evaluate_secret_progression_falls_back_when_llm_returns_none(self) -> None:
        secret_levels = [
            {"id": "chenpi_family", "dimension": "家庭", "shadow_hint": "他从不认真聊家里。", "full_secret": "家里的债一直压着他。"},
            {"id": "chenpi_future", "dimension": "未来", "shadow_hint": "他偶尔会拍街头照片。", "full_secret": "他真正想做的是拍纪录片。"},
        ]

        with patch("app.services.secret_progression_service.get_npc_secret_layers", new=AsyncMock(return_value=secret_levels)), patch(
            "app.services.secret_progression_service.llm_adapter.generate_structured_json", return_value=None
        ):
            result = await evaluate_secret_progression(
                npc_id="chenpi",
                recent_dialogue=["今天加班很烦", "你是不是一直没怎么睡好"],
                narrative_state={"trust": 0.5},
                unlocked_secret_ids=["chenpi_family"],
            )

        self.assertEqual(result.relevant_unlocked_secret_ids, ["chenpi_family"])
        self.assertEqual(result.suggest_unlock_secret_ids, [])

    async def test_build_secret_context_renders_shadow_and_unlocked_secret(self) -> None:
        secret_levels = [
            {"id": "chenpi_family", "dimension": "家庭", "shadow_hint": "他从不认真聊家里。", "full_secret": "家里的债一直压着他。"},
            {"id": "chenpi_future", "dimension": "未来", "shadow_hint": "他偶尔会拍街头照片。", "full_secret": "他真正想做的是拍纪录片。"},
        ]

        with patch("app.services.secret_progression_service.get_npc_secret_layers", new=AsyncMock(return_value=secret_levels)), patch(
            "app.services.secret_progression_service.evaluate_secret_progression",
            new=AsyncMock(return_value=type("Decision", (), {"relevant_unlocked_secret_ids": ["chenpi_family"], "suggest_unlock_secret_ids": []})()),
        ):
            context, newly_unlocked = await build_secret_context(
                npc_id="chenpi",
                recent_dialogue=["今天加班很烦"],
                narrative_state={"trust": 0.5},
                unlocked_secret_ids=["chenpi_family"],
            )

        self.assertIn("[你知道的秘密]", context)
        self.assertIn("[你自己注意到的习惯]", context)
        self.assertEqual(newly_unlocked, [])
