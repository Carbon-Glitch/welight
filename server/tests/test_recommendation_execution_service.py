from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.chat import ChatSessionResponse, ContactSummary, MemorySnapshot, RelationshipSnapshot, SecretStateSnapshot  # noqa: E402
from app.schemas.recommendation import RecommendationDecision, RecommendationResult, UserProfileInference  # noqa: E402
from app.services.recommendation_execution_service import execute_recommendation_flow  # noqa: E402


class RecommendationExecutionServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_execute_recommendation_flow_queues_teaser_and_contact(self) -> None:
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
        session = ChatSessionResponse(
            contact=ContactSummary(
                id="suhe",
                name="苏荷",
                role="摄影社学姐",
                unread=0,
                relationship_label="安静但观察力很强的摄影社学姐",
                relationship_stage_code="locked",
                relationship_stage="安静但观察力很强的摄影社学姐",
                last_message="",
                online_status="夜里更愿意慢慢讲。",
                response_hint="先说你看见了什么，再说你为什么会想靠近。",
            ),
            current_time="2026/05/11 周一 22:48",
            messages=[],
            relationship=RelationshipSnapshot(
                stage_code="locked",
                stage_label="未解锁联系人",
                summary="还没进入私聊。",
            ),
            memory=MemorySnapshot(
                summary="她更相信画面会说真话。",
                memory_entries=["她更相信画面会说真话。"],
            ),
            secret_state=SecretStateSnapshot(active_hints=[], revealed_secrets=[]),
        )
        contact = SimpleNamespace(id="suhe", name="苏荷")

        with patch("app.services.recommendation_execution_service.recommend_npc_candidate",
            new=AsyncMock(return_value=result_payload),
        ), patch(
            "app.services.recommendation_execution_service.get_contact",
            new=AsyncMock(return_value=contact),
        ), patch(
            "app.services.recommendation_execution_service.build_session",
            new=AsyncMock(return_value=session),
        ), patch(
            "app.services.recommendation_execution_service.record_recommendation_log",
            new=AsyncMock(return_value="rec-1"),
        ), patch(
            "app.services.recommendation_execution_service.queue_feed_post",
            new=AsyncMock(side_effect=["queue-teaser", "queue-contact"]),
        ) as queue_feed:
            result = await execute_recommendation_flow()

        self.assertEqual(result.recommendation.decision.npc_id, "suhe")
        self.assertEqual(result.teaser_queue_id, "queue-teaser")
        self.assertEqual(result.contact_queue_id, "queue-contact")
        self.assertEqual(queue_feed.await_count, 2)
        self.assertEqual(queue_feed.await_args_list[0].kwargs["narrative_state"]["recent_memories"], ["她更相信画面会说真话。"])

    async def test_execute_recommendation_flow_materializes_new_npc(self) -> None:
        result_payload = RecommendationResult(
            strategy="surprise",
            source="llm",
            user_profile=UserProfileInference(),
            decision=RecommendationDecision(
                recommendation_type="new",
                npc_id="",
                match_reason="这个新角色能击中用户当前的缺口。",
                surprise_element="表面不搭，但内核很准。",
                new_npc={
                    "name": "沈妍",
                    "occupation": "商K 姐姐",
                    "public_identity": "总像看透局面的人",
                    "true_motivation": "想确认你会不会被她的掌控外壳吓退",
                    "inner_conflict": "想掌控一切 vs 想被真正理解",
                    "interaction_style": "先试探，再偶尔给一点真心",
                    "secret_levels": [],
                    "social_game_params": {"default_strategy": "push", "push_pull_ratio": 0.7}
                },
            ),
        )
        created_contact = SimpleNamespace(id="npcgen_99", name="沈妍")
        session = ChatSessionResponse(
            contact=ContactSummary(
                id="npcgen_99",
                name="沈妍",
                role="商K 姐姐",
                unread=0,
                relationship_label="未解锁联系人",
                relationship_stage_code="locked",
                relationship_stage="未解锁联系人",
                last_message="",
                online_status="夜里更愿意慢慢讲。",
                response_hint="先别空夸，先说你到底看到了什么。",
            ),
            current_time="2026/05/11 周一 22:48",
            messages=[],
            relationship=RelationshipSnapshot(
                stage_code="locked",
                stage_label="未解锁联系人",
                summary="还没进入私聊。",
            ),
            memory=MemorySnapshot(summary="总像看透局面的人。"),
            secret_state=SecretStateSnapshot(active_hints=[], revealed_secrets=[]),
        )

        with patch("app.services.recommendation_execution_service.recommend_npc_candidate",
            new=AsyncMock(return_value=result_payload),
        ), patch(
            "app.services.recommendation_execution_service.create_runtime_npc_from_recommendation",
            new=AsyncMock(return_value=created_contact),
        ) as create_npc, patch(
            "app.services.recommendation_execution_service.get_contact",
            new=AsyncMock(return_value=created_contact),
        ), patch(
            "app.services.recommendation_execution_service.build_session",
            new=AsyncMock(return_value=session),
        ), patch(
            "app.services.recommendation_execution_service.record_recommendation_log",
            new=AsyncMock(return_value="rec-2"),
        ), patch(
            "app.services.recommendation_execution_service.queue_feed_post",
            new=AsyncMock(side_effect=["queue-teaser", "queue-contact"]),
        ):
            result = await execute_recommendation_flow()

        create_npc.assert_awaited_once()
        self.assertEqual(result.recommendation.decision.npc_id, "npcgen_99")
