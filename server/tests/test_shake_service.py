from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.chat import ContactSummary  # noqa: E402
from app.schemas.npc import NpcProfileResponse  # noqa: E402
from app.schemas.recommendation import RecommendationDecision, RecommendationResult, UserProfileInference  # noqa: E402
from app.services.shake_service import (  # noqa: E402
    _SHAKE_STATE_BY_USER,
    greet_shake_npc,
    match_shake_npc,
    skip_shake_npc,
)


class ShakeServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        _SHAKE_STATE_BY_USER.clear()

    def _profile(self, npc_id: str, name: str) -> NpcProfileResponse:
        return NpcProfileResponse(
            id=npc_id,
            slug=npc_id,
            name=name,
            age=23,
            occupation="摄影社学姐" if npc_id == "suhe" else "公司前辈",
            role_label="安静但观察力很强的摄影社学姐" if npc_id == "suhe" else "克制的职场前辈",
            avatar_url="",
            city="成都" if npc_id == "suhe" else "上海",
            tagline="讲话很轻，却总像先看穿你再决定要不要靠近。" if npc_id == "suhe" else "边界感很强，却会在你身上露出一点偏心。",
            is_unlocked=npc_id == "chenpi",
            display_tags=["清冷学姐", "镜头审判感"] if npc_id == "suhe" else ["年上前辈", "克制偏心"],
            public_identity="",
            background_story="",
            social_presence="细节观察型" if npc_id == "suhe" else "克制职场感",
            visual_impression="",
            interaction_style="",
            caring_style="",
            topic_profile={"likes": ["细节"], "expertise": ["摄影"]} if npc_id == "suhe" else {"likes": ["工作"], "expertise": ["复盘"]},
            availability_profile={},
            plotline_recommendations=[],
        )

    def _definitions(self) -> list[dict]:
        return [
            {
                "id": "suhe",
                "name": "苏荷",
                "occupation": "摄影社学姐",
                "social_presence": "细节观察型",
                "topic_profile_json": {"likes": ["细节"], "expertise": ["摄影"], "dislikes": [], "hard_boundaries": [], "blind_spots": []},
                "response_hint": "先说你看见了什么，再说你为什么会想靠近。",
            },
            {
                "id": "zhouyuan",
                "name": "周远",
                "occupation": "公司前辈",
                "social_presence": "克制职场感",
                "topic_profile_json": {"likes": ["工作"], "expertise": ["复盘"], "dislikes": [], "hard_boundaries": [], "blind_spots": []},
                "response_hint": "先把重点讲具体，再把情绪补上。",
            },
        ]

    async def test_match_uses_attempt_and_returns_precision_candidate(self) -> None:
        result_payload = RecommendationResult(
            strategy="precision",
            source="llm",
            user_profile=UserProfileInference(),
            decision=RecommendationDecision(
                recommendation_type="existing",
                npc_id="suhe",
                match_reason="苏荷更适合接当前的细节表达。",
                surprise_element="",
            ),
        )

        with patch("app.services.shake_service.list_npc_definitions", new=AsyncMock(return_value=self._definitions())), patch(
            "app.services.shake_service._build_user_signal_corpus", new=AsyncMock(return_value="工作压力 细节 观察")
        ), patch(
            "app.services.shake_service.recommend_npc_candidate", new=AsyncMock(return_value=result_payload)
        ), patch(
            "app.services.shake_service.get_npc_detail", new=AsyncMock(return_value=self._profile("suhe", "苏荷"))
        ), patch(
            "app.services.shake_service.record_shake_decision", new=AsyncMock(return_value="log-1")
        ), patch(
            "app.services.shake_service.track_event", new=AsyncMock()
        ):
            result = await match_shake_npc()

        self.assertEqual(result.strategy, "precision")
        self.assertEqual(result.used_attempts, 1)
        self.assertEqual(result.remaining_attempts, 4)
        self.assertEqual(result.profile.id, "suhe")

    async def test_skip_excludes_previous_match(self) -> None:
        first_payload = RecommendationResult(
            strategy="precision",
            source="llm",
            user_profile=UserProfileInference(),
            decision=RecommendationDecision(
                recommendation_type="existing",
                npc_id="suhe",
                match_reason="苏荷更适合接当前的细节表达。",
                surprise_element="",
            ),
        )
        second_payload = RecommendationResult(
            strategy="surprise",
            source="llm",
            user_profile=UserProfileInference(),
            decision=RecommendationDecision(
                recommendation_type="existing",
                npc_id="zhouyuan",
                match_reason="周远和上一个人完全不是一个频道。",
                surprise_element="表面更冷，但能形成新张力。",
            ),
        )

        with patch("app.services.shake_service.list_npc_definitions", new=AsyncMock(return_value=self._definitions())), patch(
            "app.services.shake_service._build_user_signal_corpus", new=AsyncMock(return_value="工作压力 细节 观察")
        ), patch(
            "app.services.shake_service.recommend_npc_candidate",
            new=AsyncMock(side_effect=[first_payload, second_payload]),
        ), patch(
            "app.services.shake_service.get_npc_detail",
            new=AsyncMock(side_effect=[self._profile("suhe", "苏荷"), self._profile("zhouyuan", "周远")]),
        ), patch(
            "app.services.shake_service.record_shake_decision", new=AsyncMock(side_effect=["log-1", "log-2"])
        ), patch(
            "app.services.shake_service.track_event", new=AsyncMock()
        ):
            first = await match_shake_npc()
            second = await skip_shake_npc(first.profile.id)

        self.assertNotEqual(first.profile.id, second.profile.id)
        self.assertEqual(second.used_attempts, 2)
        self.assertEqual(second.remaining_attempts, 3)

    async def test_match_prefers_agent_decision_when_available(self) -> None:
        result_payload = RecommendationResult(
            strategy="precision",
            source="llm",
            user_profile=UserProfileInference(),
            decision=RecommendationDecision(
                recommendation_type="existing",
                npc_id="suhe",
                match_reason="苏荷更适合接当前的细节表达。",
                surprise_element="",
            ),
        )

        with patch("app.services.shake_service.list_npc_definitions", new=AsyncMock(return_value=self._definitions())), patch(
            "app.services.shake_service._build_user_signal_corpus", new=AsyncMock(return_value="工作压力 细节 观察")
        ), patch(
            "app.services.shake_service.recommend_npc_candidate", new=AsyncMock(return_value=result_payload)
        ), patch(
            "app.services.shake_service.get_npc_detail", new=AsyncMock(return_value=self._profile("suhe", "苏荷"))
        ), patch(
            "app.services.shake_service.record_shake_decision", new=AsyncMock(return_value="log-3")
        ), patch(
            "app.services.shake_service.track_event", new=AsyncMock()
        ):
            result = await match_shake_npc()

        self.assertEqual(result.profile.id, "suhe")
        self.assertIn("细节表达", result.match_reason)

    async def test_greet_unlocks_contact_and_returns_redirect(self) -> None:
        match_payload = RecommendationResult(
            strategy="precision",
            source="llm",
            user_profile=UserProfileInference(),
            decision=RecommendationDecision(
                recommendation_type="existing",
                npc_id="suhe",
                match_reason="苏荷更适合接当前的细节表达。",
                surprise_element="",
            ),
        )

        with patch("app.services.shake_service.list_npc_definitions", new=AsyncMock(return_value=self._definitions())), patch(
            "app.services.shake_service._build_user_signal_corpus", new=AsyncMock(return_value="工作压力 细节 观察")
        ), patch(
            "app.services.shake_service.recommend_npc_candidate", new=AsyncMock(return_value=match_payload)
        ), patch(
            "app.services.shake_service.get_npc_detail", new=AsyncMock(return_value=self._profile("suhe", "苏荷"))
        ), patch(
            "app.services.shake_service.record_shake_decision", new=AsyncMock(return_value="log-4")
        ), patch(
            "app.services.shake_service.track_event", new=AsyncMock()
        ):
            match = await match_shake_npc()
            target_id = match.profile.id

        with patch(
            "app.services.shake_service.unlock_contact",
            new=AsyncMock(
                return_value=(
                    ContactSummary(
                        id=target_id,
                        name="苏荷",
                        role="摄影社学姐",
                        unread=1,
                        relationship_label="安静但观察力很强的摄影社学姐",
                        relationship_stage_code="new_contact",
                        relationship_stage="安静但观察力很强的摄影社学姐",
                        last_message="你看懂那张照片哪里不安静了吗？",
                        online_status="刚上线",
                        response_hint="先说你看见了什么，再说你为什么会想靠近。",
                    ),
                    True,
                    "你看懂那张照片哪里不安静了吗？",
                )
            ),
        ) as unlock_contact, patch(
            "app.services.shake_service.mark_shake_greeted", new=AsyncMock()
        ) as mark_greeted, patch(
            "app.services.shake_service.track_event", new=AsyncMock()
        ):
            result = await greet_shake_npc(target_id)

        unlock_contact.assert_awaited_once_with(target_id)
        mark_greeted.assert_awaited_once_with("log-4")
        self.assertEqual(result.contact.id, target_id)
        self.assertTrue(result.redirect_to.endswith(target_id))
        self.assertEqual(result.welcome_message, "你看懂那张照片哪里不安静了吗？")
