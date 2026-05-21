from __future__ import annotations

import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from app.schemas.social_memory import TopicAnchor
from app.services import social_memory_service
from app.services.channel_post_mapper import USER_AUTHOR_NPC_ID


class SocialMemoryServiceTests(unittest.TestCase):
    def test_heuristic_extract_user_post(self) -> None:
        result = social_memory_service._heuristic_extract(
            post_content="今天去海边散步，心情好多了",
            is_user=True,
            location_hint="厦门",
        )
        self.assertTrue(result.summary)
        self.assertTrue(result.topics)
        self.assertTrue(result.conversation_hooks)

    def test_score_anchor_prefers_fresh_and_intimate(self) -> None:
        fresh = TopicAnchor(
            anchor_id="a1",
            source_post_id="p1",
            owner_id=USER_AUTHOR_NPC_ID,
            visible_to_npc_id="linwan",
            title="海边",
            freshness_score=0.9,
            intimacy_weight=0.8,
            topics=["海边"],
        )
        stale = TopicAnchor(
            anchor_id="a2",
            source_post_id="p2",
            owner_id=USER_AUTHOR_NPC_ID,
            visible_to_npc_id="linwan",
            title="旧帖",
            freshness_score=0.1,
            intimacy_weight=0.2,
            topics=["日常"],
        )
        self.assertGreater(
            social_memory_service.score_anchor(fresh, current_chat_text="海边"),
            social_memory_service.score_anchor(stale, current_chat_text="海边"),
        )

    def test_format_topic_cards_block_includes_focus_hint(self) -> None:
        anchor = TopicAnchor(
            anchor_id="post1:linwan",
            source_post_id="post1",
            owner_id=USER_AUTHOR_NPC_ID,
            visible_to_npc_id="linwan",
            title="海边散步",
            hook_lines=["可以聊近况"],
            safe_openers=["刚看到你那条"],
            unresolved_questions=["可能期待回应"],
            topics=["海边"],
            emotions=["松弛"],
        )
        text = social_memory_service.format_topic_cards_block(
            [anchor],
            focus_post_id="post1",
            user_entered_from_post=True,
        )
        self.assertIn("话题卡", text)
        self.assertIn("从这条朋友圈进入", text)

    def test_topic_post_id_from_anchor(self) -> None:
        from app.services.chat_service import _topic_post_id_from_anchor

        self.assertEqual(_topic_post_id_from_anchor("abc123:linwan"), "abc123")
        self.assertEqual(_topic_post_id_from_anchor(""), "")


class SocialMemoryIngestTests(unittest.IsolatedAsyncioTestCase):
    async def test_schedule_post_ingest_swallows_errors(self) -> None:
        with patch.object(
            social_memory_service,
            "_ingest_post_for_relevant_npcs",
            new=AsyncMock(side_effect=RuntimeError("db down")),
        ):
            await social_memory_service.schedule_post_ingest("missing-post")


if __name__ == "__main__":
    unittest.main()
