from __future__ import annotations

import sys
import types
import unittest
import json
from importlib.machinery import ModuleSpec

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.chat import ChatMessage, MemorySnapshot, ToolCapability, UserProfileSnapshot
from app.services.character_runtime import RuntimeContact
from app.services.context_builder import build_character_system_prompt, build_single_agent_system_prompt, build_strategist_context_text, build_strategist_payload


class ContextBuilderTests(unittest.TestCase):
    def test_prompt_contains_new_output_rules_without_legacy_placeholders(self) -> None:
        contact = RuntimeContact(
            id="linyue",
            slug="linyue",
            version=1,
            name="林悦",
            age=22,
            gender="女",
            role="内容岗位新人",
            role_label="克制慢热的暧昧对象",
            avatar_url="",
            starter_message="原来你也会刷到我。那就先从一句真话开始吧。",
            image_tone="gentle",
            life_scene_tags=["雨夜街口"],
            photo_motifs=["🌧"],
            public_identity="清醒克制、讲边界的人。",
            background_story="害怕再次误判亲近。",
            social_presence="公共场域都偏安静。",
            visual_impression="雨夜、小店、窗边位。",
            interaction_style="先观察，再轻轻追问。",
            caring_style="会记住你的近况。",
            secret_profile={"core_secret": "你很怕再次误判亲近。"},
            true_motivation="确认对方是否会稳定认真地靠近。",
            inner_conflict="想靠近，但怕自己先认真。",
            core_tag_profile={
                "display_tags": ["慢热暧昧", "雨夜心事"],
                "desire_tags": ["被认真偏向"],
                "personality_tags": ["敏感", "克制"],
                "relationship_tags": ["慢慢靠近"],
            },
            topic_profile={},
            availability_profile={},
            plotline_recommendations=["深夜近况线"],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )

        prompt = build_character_system_prompt(
            contact=contact,
            current_time="2026/05/11 周一 22:31",
            memory=MemorySnapshot(
                summary="NPC 记得对方最近说话很克制。",
                ta_perception="NPC 觉得对方不是只会敷衍聊天的人。",
                memory_entries=[
                    "她记得你最近说话很克制，也不喜欢被逼着一次讲完所有感受。",
                    "[朋友圈记忆 moment_id=post-1]；可见文案：雨夜最奇怪。",
                ],
                refresh_source_turn=3,
                updated_at="2026/05/11 22:00",
            ),
            visible_signals=[],
            known_people=[],
            recent_visible_messages=[
                ChatMessage(id="m1", sender="user", content_type="text", text="最近有点累。", time="刚刚"),
            ],
            next_step_advice="先接住对方说累了，再轻轻问一句今天是哪一段最难熬。",
            social_topic_cards="【话题卡 1】\n- 主题：雨夜",
        )

        self.assertIn("[角色定义]", prompt)
        self.assertIn("[朋友圈/聊天短期记忆]", prompt)
        self.assertIn("[下一步建议]", prompt)
        self.assertIn("隐藏经历：你很怕再次误判亲近。", prompt)
        self.assertNotIn("边界设定：暂无", prompt)
        self.assertIn("先接住对方说累了", prompt)
        self.assertIn("刚刚 聊天对象：最近有点累。", prompt)
        self.assertIn("[你眼中的用户]", prompt)
        self.assertIn("[你的记忆]", prompt)
        self.assertNotIn("[可聊话题卡]", prompt)
        self.assertNotIn("主题：雨夜", prompt)
        self.assertNotIn("moment_id=post-1", prompt)
        self.assertNotIn("[输出规则]", prompt)
        self.assertNotIn("[当前关系]", prompt)
        self.assertNotIn("[秘密状态]", prompt)
        self.assertNotIn("[说话方式]", prompt)
        self.assertNotIn("[适合发展的剧情线]", prompt)
        self.assertNotIn("TA在你眼里：", prompt)
        self.assertNotIn("{preferred_style}", prompt)

        payload = build_strategist_payload(
            contact=contact,
            current_time="2026/05/11 周一 22:31",
            memory=MemorySnapshot(
                summary="[朋友圈记忆 moment_id=post-3]；可见文案：不要进军师记忆。",
                ta_perception="NPC 觉得对方不是只会敷衍聊天的人。",
                memory_entries=["她记得你最近说话很克制。"],
            ),
            secret_layers=[
                {
                    "dimension": "旧时间",
                    "shadow_hint": "你总会在某些旧时间点莫名安静下来。",
                    "full_secret": "你曾经认真等过一个总说会回来的人。",
                }
            ],
            visible_signals=[],
            known_people=[],
            tool_capabilities=[ToolCapability(name="send_sticker", label="发表情包")],
            recent_visible_messages=[],
            latest_chat_partner_message="最近有点累。",
        )
        encoded = json.dumps(payload, ensure_ascii=False)
        self.assertIn("你曾经认真等过一个总说会回来的人", encoded)
        self.assertIn("secret_profile", encoded)
        self.assertIn('"gender": "女"', encoded)
        self.assertIn("chat_partner_profile", encoded)
        self.assertIn("relationship_memory", encoded)
        self.assertIn('"latest_memory_summary": ""', encoded)
        self.assertNotIn("moment_id=post-3", encoded)
        self.assertIn("tools_list", encoded)
        self.assertIn("send_sticker", encoded)
        self.assertIn("latest_chat_partner_message", encoded)
        self.assertNotIn("user_profile", encoded)
        self.assertNotIn("npc_view_and_memory", encoded)
        self.assertNotIn("ta_view_and_memory", encoded)
        self.assertNotIn("latest_user_message", encoded)
        self.assertNotIn("relationship_private_state_for_strategy_only", payload)
        self.assertNotIn("trust", encoded)
        self.assertNotIn("affinity", encoded)

        rendered = build_strategist_context_text(
            contact=contact,
            current_time="2026/05/11 周一 22:31",
            memory=MemorySnapshot(
                summary="NPC 记得对方最近说话很克制。",
                ta_perception="NPC 觉得对方不是只会敷衍聊天的人。",
                memory_entries=["她记得你最近说话很克制。"],
            ),
            secret_layers=[
                {
                    "dimension": "旧时间",
                    "shadow_hint": "你总会在某些旧时间点莫名安静下来。",
                    "full_secret": "你曾经认真等过一个总说会回来的人。",
                }
            ],
            visible_signals=[],
            known_people=[],
            tool_capabilities=[ToolCapability(name="send_sticker", label="发表情包")],
            recent_visible_messages=[],
            latest_chat_partner_message="最近有点累。",
        )
        self.assertIn("[你的完整角色卡]", rendered)
        self.assertIn("[聊天对象资料]", rendered)
        self.assertIn("[当前局势与短期记忆]", rendered)
        self.assertIn("[用户眼中的TA]", rendered)
        self.assertIn("[TA的记忆]", rendered)
        self.assertIn("[隐藏层与推进边界]", rendered)
        self.assertIn("[可用动作]", rendered)
        self.assertIn("[聊天对象刚刚说的话]", rendered)
        self.assertIn("你曾经认真等过一个总说会回来的人。", rendered)
        self.assertIn("发表情包", rendered)
        self.assertIn("最近有点累。", rendered)
        self.assertNotIn("核心标签画像", rendered)
        self.assertNotIn("记忆锚点", rendered)
        self.assertNotIn("共同经历", rendered)

    def test_prompt_omits_next_step_section_when_disabled(self) -> None:
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        prompt = build_character_system_prompt(
            contact=contact,
            current_time="2026/05/11 周一 22:31",
            memory=MemorySnapshot(),
            visible_signals=[],
            known_people=[],
            recent_visible_messages=[],
            next_step_advice=None,
        )

        self.assertNotIn("[下一步建议]", prompt)

    def test_single_agent_prompt_uses_compact_context_and_strategy_section(self) -> None:
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            gender="男",
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        prompt = build_single_agent_system_prompt(
            contact=contact,
            current_time="2026/05/11 周一 22:31",
            memory=MemorySnapshot(
                summary="记得对方最近有点累。",
                ta_perception="对方最近压力不小。",
                memory_entries=[
                    "最近他压力很大。",
                    "[朋友圈记忆 moment_id=post-2]；可见文案：深夜食堂。",
                ],
            ),
            visible_signals=[],
            known_people=[],
            recent_visible_messages=[],
            user_profile=UserProfileSnapshot(gender="女"),
            social_topic_cards="【话题卡 1】\n- 主题：深夜食堂",
        )

        self.assertIn("[你的完整角色卡]", prompt)
        self.assertIn("[输出规范]", prompt)
        self.assertIn("调用工具", prompt)
        self.assertIn("[思维链方式]", prompt)
        self.assertIn("[朋友圈/聊天短期记忆]", prompt)
        self.assertNotIn("[可聊话题卡]", prompt)
        self.assertNotIn("主题：深夜食堂", prompt)
        self.assertNotIn("moment_id=post-2", prompt)
        self.assertNotIn("[最新聊天对象消息]", prompt)
        self.assertNotIn("[最近可见聊天]", prompt)
        self.assertNotIn("[可用动作]", prompt)
        self.assertNotIn("[下一步建议]", prompt)
        self.assertNotIn("话题画像：", prompt)
        self.assertNotIn("剧情建议：", prompt)
        self.assertNotIn("素材设定：", prompt)

    def test_single_agent_prompt_uses_10_memory_entries_without_recent_chat_duplication(self) -> None:
        contact = RuntimeContact(
            id="chenpi",
            slug="chenpi",
            version=1,
            name="陈皮",
            age=22,
            gender="男",
            role="大学损友",
            role_label="嘴硬心软的旧熟人",
            avatar_url="",
            starter_message="",
            image_tone="",
            life_scene_tags=[],
            photo_motifs=[],
            public_identity="嘴硬心软的男人。",
            background_story="",
            social_presence="",
            visual_impression="",
            interaction_style="",
            caring_style="",
            secret_profile={},
            true_motivation="",
            inner_conflict="",
            core_tag_profile={},
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
            past_key_events=[],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        messages = [
            ChatMessage(
                id=f"m{i:02d}",
                sender="user" if i % 2 else "npc",
                content_type="text",
                text=f"第{i:02d}条聊天",
                time="刚刚",
            )
            for i in range(1, 31)
        ]
        memory_entries = [f"第{i:02d}段记忆摘要" for i in range(1, 13)]

        prompt = build_single_agent_system_prompt(
            contact=contact,
            current_time="2026/05/11 周一 22:31",
            memory=MemorySnapshot(ta_perception="对方最近压力不小。", memory_entries=memory_entries),
            visible_signals=[],
            known_people=[],
            recent_visible_messages=messages,
            user_profile=UserProfileSnapshot(gender="女"),
        )

        self.assertNotIn("第05条聊天", prompt)
        self.assertNotIn("第30条聊天", prompt)
        self.assertNotIn("继续说。", prompt)
        self.assertNotIn("第02段记忆摘要", prompt)
        self.assertIn("第03段记忆摘要", prompt)
        self.assertIn("第12段记忆摘要", prompt)
