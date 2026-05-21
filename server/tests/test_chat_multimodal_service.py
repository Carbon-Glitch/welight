from __future__ import annotations

import unittest
from unittest.mock import patch

from app.schemas.chat import ChatMessage
from app.services.chat_multimodal_service import build_turn_messages, summarize_message_for_text_context


class ChatMultimodalServiceTests(unittest.TestCase):
    def test_build_turn_messages_embeds_current_user_image_for_model(self) -> None:
        messages = [
            ChatMessage(id="a1", sender="npc", content_type="text", text="发我看看。", time="刚刚"),
            ChatMessage(
                id="u1",
                sender="user",
                content_type="image",
                text="刚拍的海边",
                time="刚刚",
                payload={"media_kind": "user_upload", "media_storage_key": "fake.jpg", "media_content_type": "image/jpeg"},
                asset_label="海边照片",
            ),
        ]

        with patch("app.services.chat_multimodal_service.build_message_vision_data_url", return_value="data:image/jpeg;base64,abc"):
            history, user_content = build_turn_messages(messages, fallback_user_text="[图片]")

        self.assertEqual(history, [{"role": "assistant", "content": "【消息时间：刚刚】\n发我看看。"}])
        self.assertIsInstance(user_content, list)
        self.assertEqual(user_content[1]["text"], "【消息时间：刚刚】 这是一张聊天对象刚发来的图片。 配文：刚拍的海边")
        self.assertEqual(user_content[2]["image_url"]["url"], "data:image/jpeg;base64,abc")

    def test_summarize_message_for_text_context_keeps_image_caption(self) -> None:
        message = ChatMessage(
            id="u2",
            sender="user",
            content_type="image",
            text="今晚的天色",
            time="刚刚",
        )

        summary = summarize_message_for_text_context(message)

        self.assertEqual(summary, "[图片] 今晚的天色")

    def test_build_turn_messages_keeps_last_25_history_turns(self) -> None:
        messages = [
            ChatMessage(
                id=f"m{i:02d}",
                sender="user" if i % 2 else "npc",
                content_type="text",
                text=f"第{i:02d}条",
                time="刚刚",
            )
            for i in range(1, 62)
        ]

        history, user_content = build_turn_messages(messages, fallback_user_text="fallback")

        self.assertEqual(len(history), 50)
        self.assertEqual(history[0]["content"], "【消息时间：刚刚】\n第11条")
        self.assertEqual(history[-1]["content"], "【消息时间：刚刚】\n第60条")
        self.assertEqual(user_content, "【消息时间：刚刚】\n第61条")

    def test_build_turn_messages_ignores_unacknowledged_npc_messages(self) -> None:
        messages = [
            ChatMessage(id="u1", sender="user", content_type="text", text="第一句。", time="刚刚"),
            ChatMessage(
                id="n1",
                sender="npc",
                content_type="text",
                text="这句还没真正显示。",
                time="刚刚",
                visible_to_npc=False,
                delivery_status="delivering",
            ),
            ChatMessage(id="u2", sender="user", content_type="text", text="第二句。", time="刚刚"),
        ]

        history, user_content = build_turn_messages(messages, fallback_user_text="fallback")

        self.assertEqual(history, [])
        self.assertEqual(user_content, "【消息时间：刚刚】\n第一句。\n【消息时间：刚刚】\n第二句。")

    def test_build_turn_messages_includes_absolute_message_time_when_available(self) -> None:
        messages = [
            ChatMessage(
                id="u-old",
                sender="user",
                content_type="text",
                text="几天前说的话。",
                time="05/18 20:00",
                created_at="2026-05-18T12:00:00+00:00",
            ),
            ChatMessage(
                id="n-old",
                sender="npc",
                content_type="text",
                text="我当时回了。",
                time="05/18 20:01",
                created_at="2026-05-18T12:01:00+00:00",
            ),
            ChatMessage(
                id="u-new",
                sender="user",
                content_type="text",
                text="现在再聊这个。",
                time="刚刚",
                created_at="2026-05-21T12:00:00+00:00",
            ),
        ]

        history, user_content = build_turn_messages(messages, fallback_user_text="fallback")

        self.assertIn("2026/05/18", history[0]["content"])
        self.assertIn("几天前说的话。", history[0]["content"])
        self.assertIn("2026/05/21", user_content)
        self.assertIn("现在再聊这个。", user_content)
