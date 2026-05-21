from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest
from unittest.mock import patch

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.models import NpcDefinitionRecord, UserNpcMemoryRecord, UserNpcRelationshipRecord  # noqa: E402
from app.models.records import ConversationMessage  # noqa: E402
from app.services.character_runtime import _judge_relationship_progression  # noqa: E402


class CharacterRuntimeV2Tests(unittest.IsolatedAsyncioTestCase):
    async def test_relationship_progression_follows_llm_structured_judgement(self) -> None:
        definition = NpcDefinitionRecord(
            id="linyue",
            slug="linyue",
            name="林悦",
            age=22,
            occupation="内容岗位新人",
            role_label="克制慢热的暧昧对象",
            core_tag_profile_json={"display_tags": ["慢热", "克制"]},
            public_identity="清醒克制的人。",
            background_story="害怕再次误判亲近。",
            true_motivation="确认你是不是认真靠近。",
            inner_conflict="想靠近 vs 怕失控。",
            interaction_style="先观察，再轻轻追问。",
            caring_style="会轻轻追问近况。",
            social_presence="安静克制。",
            visual_impression="雨夜和窗边位。",
        )
        relation = UserNpcRelationshipRecord(
            id="guest-local:linyue",
            user_id="guest-local",
            npc_id="linyue",
            relationship_stage_code="early",
            relationship_stage_label="还在建立联系",
            trust=0.31,
            affinity=0.29,
            tension=0.38,
            mystery=0.42,
            relationship_summary="她还在确认你是不是会稳定认真地靠近。",
            unlocked_secret_ids_json=[],
        )
        memory = UserNpcMemoryRecord(
            id="guest-local:linyue",
            user_id="guest-local",
            npc_id="linyue",
            memory_summary="她记得你最近说话很克制。",
            ta_perception="她觉得你不是只会敷衍聊天的人。",
            memory_entries_json=["她记得你最近说话很克制。"],
        )
        messages = [
            ConversationMessage(
                id="m1",
                user_id="guest-local",
                npc_id="linyue",
                session_id="linyue",
                sender_type="user",
                content_type="text",
                text="谢谢你刚刚那句。",
                media_payload_json={},
                metadata_json={},
            )
        ]
        with patch(
            "app.services.character_runtime.llm_adapter.generate_structured_json",
            return_value={
                "stage_code": "warm",
                "stage_label": "关系在稳定升温",
                "relationship_summary": "她对你的耐心和解释欲在变多。",
                "last_breakpoint_summary": "上一轮停在她轻轻追问你近况。",
                "last_visible_status": "刚认真回过你",
                "unlock_secret_ids": ["linyue_old_letter"],
            },
        ):
            result = await _judge_relationship_progression(
                definition=definition,
                relation=relation,
                memory=memory,
                messages=messages,
                user_text="谢谢你刚刚那句。",
                npc_text="没什么，我只是想知道你最近过得怎么样。",
                available_secret_ids=["linyue_old_letter", "linyue_control"],
            )

        self.assertEqual(result["stage_code"], "warm")
        self.assertEqual(result["stage_label"], "关系在稳定升温")
        self.assertEqual(result["unlock_secret_ids"], ["linyue_old_letter"])
        self.assertNotIn("relationship_delta", result)
