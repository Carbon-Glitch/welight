from __future__ import annotations

import json
import unittest

from app.services.memory_service import MemoryReflection, build_memory_draft, build_memory_reflection_messages, should_refresh_memory


class MemoryServiceTests(unittest.TestCase):
    def test_should_refresh_memory_every_ten_turns(self) -> None:
        self.assertFalse(should_refresh_memory(9, 0))
        self.assertTrue(should_refresh_memory(10, 0))
        self.assertFalse(should_refresh_memory(10, 10))

    def test_memory_reflection_prompt_uses_full_refresh_interval(self) -> None:
        messages = [
            {"sender": "user" if index % 2 else "npc", "text": f"第{index:02d}条消息"}
            for index in range(1, 31)
        ]

        prompt_messages = build_memory_reflection_messages(
            contact_name="沈砚",
            relationship_stage="互相试探",
            state={},
            messages=messages,
        )

        payload = json.loads(prompt_messages[-1]["content"])
        self.assertIn("第01条消息", payload["conversation_excerpt"])
        self.assertIn("第30条消息", payload["conversation_excerpt"])
        self.assertIn("第01条消息", payload["recent_user_texts"])
        self.assertIn("第29条消息", payload["recent_user_texts"])

    def test_build_memory_draft_rolls_memory_entries_and_keeps_latest_ten(self) -> None:
        draft = build_memory_draft(
            contact_name="沈砚",
            relationship_stage="互相试探的初识期",
            state={"trust": 0.43, "value": 0.4, "availability": 0.5, "cortisol": 0.2, "dopamine": 0.4, "oxytocin": 0.4, "serotonin": 0.4, "fear_of_loss": 0.2},
            messages=[{"sender": "user", "text": "你还没解释清楚"}, {"sender": "npc", "text": "我表现得这么不明显吗？"}],
            user_turn_count=10,
            existing_memory_entries=[
                "第01条记忆",
                "第02条记忆",
                "第03条记忆",
                "第04条记忆",
                "第05条记忆",
                "第06条记忆",
                "第07条记忆",
                "第08条记忆",
                "第09条记忆",
                "第10条记忆",
            ],
            reflection=MemoryReflection(
                summary="第11条记忆",
                user_facts=[],
                relationship_note="关系还在试探。",
                impression_tags=[],
                ta_perception="TA 觉得你是在认真质疑她。",
                memory_entry="第11条记忆",
            ),
        )

        self.assertEqual(draft.ta_perception, "TA 觉得你是在认真质疑她。")
        self.assertEqual(
            draft.memory_entries,
            [
                "第02条记忆",
                "第03条记忆",
                "第04条记忆",
                "第05条记忆",
                "第06条记忆",
                "第07条记忆",
                "第08条记忆",
                "第09条记忆",
                "第10条记忆",
                "第11条记忆",
            ],
        )
        self.assertEqual(draft.summary, "第11条记忆")
