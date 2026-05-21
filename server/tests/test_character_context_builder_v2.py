from __future__ import annotations

import sys
import types
from importlib.machinery import ModuleSpec
import unittest

_boto3_stub = types.ModuleType("boto3")
_boto3_stub.__spec__ = ModuleSpec("boto3", loader=None)
sys.modules.setdefault("boto3", _boto3_stub)

from app.schemas.chat import (
    ChatMessage,
    KnownPersonSnapshot,
    MemorySnapshot,
    VisibleSignalSnapshot,
)
from app.services.character_runtime import RuntimeContact
from app.services.context_builder import build_character_system_prompt


class CharacterContextBuilderV2Tests(unittest.TestCase):
    def test_prompt_uses_structured_character_packet_sections(self) -> None:
        contact = RuntimeContact(
            id="zhouyuan",
            slug="zhouyuan",
            version=1,
            name="周远",
            age=28,
            role="项目负责人",
            role_label="克制的职场前辈",
            avatar_url="",
            starter_message="既然你主动开口了，那我默认你是来认真聊事的。",
            image_tone="steady",
            life_scene_tags=["会议室散场", "写字楼夜灯"],
            photo_motifs=["💼", "☕"],
            public_identity="成熟、克制、说话不多但压得住场的职场前辈。",
            background_story="你更相信秩序、边界和可控安排。",
            social_presence="公共场域里像很稳的前辈。",
            visual_impression="会议室散场、写字楼夜灯和一点长期加班留下的疲惫感。",
            interaction_style="短句，低温，判断准。",
            caring_style="会把关心包装成提醒、安排和建议。",
            secret_profile={"core_secret": "你习惯把疲惫藏成稳定。"},
            true_motivation="确认对方能否看见你不说出口的需要。",
            inner_conflict="越想偏心，越要维持边界。",
            core_tag_profile={
                "display_tags": ["职场前辈", "克制", "边界感强"],
                "desire_tags": ["被看作靠谱", "被尊重边界"],
                "personality_tags": ["结果导向", "高自控"],
                "relationship_tags": ["前辈带人", "慢慢偏心"],
            },
            topic_profile={},
            availability_profile={},
            plotline_recommendations=["职场前辈线", "压力复盘线"],
            past_key_events=[{"title": "项目崩盘后的救场", "when": "三年前", "summary": "连续熬夜把项目拉回来。"}],
            visibility_boundary={},
            asset_profile={},
            metadata={},
            is_unlocked=True,
        )
        prompt = build_character_system_prompt(
            contact=contact,
            current_time="2026/05/11 周一 22:31",
            memory=MemorySnapshot(
                summary="NPC 记得对方会认真接建议，也知道对方在分寸上还在摸索。",
                ta_perception="NPC 觉得对方是能听进去重点的人。",
                memory_entries=[
                    "她记得你会认真接建议，也会在不确定的时候主动请教。",
                    "你们上次停在他提醒你先把要点写出来，那句话她一直记着。",
                ],
                refresh_source_turn=3,
                updated_at="05-11 22:00",
            ),
            visible_signals=[VisibleSignalSnapshot(id="sig-1", source="林悦", summary="雨夜最奇怪，明明什么都没发生。", time_label="23分钟前")],
            known_people=[KnownPersonSnapshot(npc_id="linyue", name="林悦", relationship_type="熟人", public_summary="安静克制。", private_bias="她总是先把自己收回去。")],
            recent_visible_messages=[
                ChatMessage(id="m1", sender="npc", content_type="text", text="先把要点写出来。", time="今天 12:14"),
                ChatMessage(id="m2", sender="user", content_type="text", text="我有点乱。", time="刚刚"),
            ],
            next_step_advice="先承认对方现在有点乱，再把事情拆成一个很小的入口。",
        )

        self.assertIn("[角色定义]", prompt)
        self.assertIn("[朋友圈/聊天短期记忆]", prompt)
        self.assertIn("[下一步建议]", prompt)
        self.assertIn("[你眼中的用户]", prompt)
        self.assertIn("[你的记忆]", prompt)
        self.assertIn("2026/05/11 周一 22:31", prompt)
        self.assertIn("刚刚 聊天对象：我有点乱。", prompt)
        self.assertIn("先承认对方现在有点乱", prompt)
        self.assertIn("公开气质：成熟、克制", prompt)
        self.assertIn("两性社交：公共场域里像很稳的前辈。", prompt)
        self.assertNotIn("社交存在感", prompt)
        self.assertIn("隐藏经历：你习惯把疲惫藏成稳定。", prompt)
        self.assertIn("性格形成事件：项目崩盘后的救场（三年前）", prompt)
        self.assertNotIn("秘密画像", prompt)
        self.assertNotIn("过去关键事件", prompt)
        self.assertNotIn("边界设定", prompt)
        self.assertNotIn("[当前关系]", prompt)
        self.assertNotIn("[秘密状态]", prompt)
        self.assertNotIn("[说话方式]", prompt)
        self.assertNotIn("[适合发展的剧情线]", prompt)
        self.assertNotIn("[他在你面前的样子]", prompt)
        self.assertNotIn("[她在你面前的样子]", prompt)
        self.assertNotIn("别人眼中的她：", prompt)
        self.assertNotIn("她渴望的：", prompt)
        self.assertNotIn("GOOD", prompt)
        self.assertNotIn("BURST", prompt)
        self.assertNotIn("{preferred_style}", prompt)
