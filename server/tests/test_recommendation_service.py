from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.recommendation import RecommendationDecision  # noqa: E402
from app.services.recommendation_service import infer_user_profile, recommend_npc_candidate  # noqa: E402


class RecommendationServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_infer_user_profile_uses_cache_when_available(self) -> None:
        cached = {
            "surface_behavior": {"pattern": "会先试探安全感。", "evidence": "最近多次反复确认关系节奏"},
            "attachment_style": {"type": "焦虑型", "confidence": "中"},
            "core_needs": [{"need": "想被稳定接住", "depth": "核心", "evidence": "最近反复提到已读不回"}],
            "emotional_gap": {"gap": "缺少稳定回应", "filler": "低压但坚定的人", "urgency": "高"},
            "relationship_pattern": {"preferred": "慢热推进", "avoided": "忽冷忽热"},
            "defense_mechanisms": {"primary": "先试探再展开", "triggers": "被忽略", "workaround": "先接情绪"},
            "vulnerability_points": {"sensitivities": ["被忽略"], "landmines": ["已读不回"]},
            "recommended_approach": {"precision_match": "稳定、有边界感但不会推开你的人", "surprise_opportunity": "表面冷一点但其实更懂你的人"},
        }

        with patch("app.services.recommendation_service.get_cached_json", new=AsyncMock(return_value=cached)), patch(
            "app.services.recommendation_service.analytics_repository.list_recent_analytics_events",
            new=AsyncMock(return_value=[]),
        ):
            profile = await infer_user_profile()

        self.assertEqual(profile.attachment_style.type, "焦虑型")
        self.assertEqual(profile.core_needs[0].need, "想被稳定接住")

    async def test_recommend_npc_candidate_falls_back_when_llm_decision_is_invalid(self) -> None:
        with patch(
            "app.services.recommendation_service._build_user_signal_payload",
            new=AsyncMock(
                return_value={
                    "memory_summaries": ["你最近反复提到工作压力。"],
                    "user_facts": ["你最近反复提到工作压力"],
                    "recent_memories": [],
                    "ta_perceptions": [],
                    "analytics_events": [],
                }
            ),
        ), patch(
            "app.services.recommendation_service._candidate_payloads",
            new=AsyncMock(
                return_value=[
                    {
                        "id": "suhe",
                        "name": "苏荷",
                        "role": "摄影社学姐",
                        "channel_style": "讲话很轻，却总像先看穿你再决定要不要靠近。",
                        "preferred_style": "先说你看见了什么，再说你为什么会想靠近。",
                        "likes": ["细节"],
                        "hobbies": ["摄影"],
                        "dislikes": ["空泛夸奖"],
                        "allergies": ["越界"],
                        "response_hint": "先说你看见了什么，再说你为什么会想靠近。",
                        "is_unlocked": False,
                    }
                ]
            ),
        ), patch(
            "app.services.recommendation_service.analytics_repository.list_recent_analytics_events",
            new=AsyncMock(return_value=[]),
        ), patch(
            "app.services.recommendation_service.get_cached_json",
            new=AsyncMock(side_effect=[None, None]),
        ), patch(
            "app.services.recommendation_service.set_cached_json", new=AsyncMock()
        ), patch(
            "app.services.recommendation_service.llm_adapter.generate_structured_json",
            side_effect=[
                {
                    "surface_behavior": {"pattern": "会先试探安全感。", "evidence": "最近多次提到工作压力"},
                    "attachment_style": {"type": "待观察", "confidence": "中"},
                    "core_needs": [{"need": "想被稳定接住", "depth": "核心", "evidence": "最近反复提到工作压力"}],
                    "emotional_gap": {"gap": "缺少稳定回应", "filler": "低压但坚定的人", "urgency": "中"},
                    "relationship_pattern": {"preferred": "慢热推进", "avoided": "被忽略"},
                    "defense_mechanisms": {"primary": "先试探再展开", "triggers": "被说教", "workaround": "先接情绪"},
                    "vulnerability_points": {"sensitivities": ["工作压力"], "landmines": ["已读不回"]},
                    "recommended_approach": {"precision_match": "稳定、边界清晰的人", "surprise_opportunity": "表面克制但内里敏感的人"},
                },
                {"recommendation_type": "existing", "npc_id": "", "match_reason": "", "surprise_element": ""},
            ],
        ):
            result = await recommend_npc_candidate()

        self.assertTrue(result.decision.npc_id)
        self.assertEqual(result.decision.recommendation_type, "existing")
        self.assertIsInstance(result.decision, RecommendationDecision)
