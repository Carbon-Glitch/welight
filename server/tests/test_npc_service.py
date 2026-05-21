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

from app.schemas.chat import (
    ChatMessage,
    ContactSummary,
    KnownPersonSnapshot,
    MemorySnapshot,
    RelationshipSnapshot,
    SecretStateSnapshot,
    VisibleSignalSnapshot,
)
from app.schemas.npc import NpcProfileResponse
from app.services.npc_service import build_npc_profile, get_npc_detail, get_npc_relationship_profile


class NpcServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_npc_detail_uses_profile_card_metadata(self) -> None:
        contact = SimpleNamespace(
            id="chenpi",
            slug="chenpi",
            name="陈皮",
            age=22,
            role="大学损友 / 夜场兼职男模",
            role_label="嘴硬心软的旧熟人",
            avatar_url="/avatars/chenpi.png",
            metadata={"city": "上海", "tagline": "嘴上不饶人，偏偏最先替你兜住情绪的人。"},
            core_tag_profile={"display_tags": ["嘴硬护短", "夜场少年感", "熟人区偏心"]},
            public_identity="你的大学室友，嘴贱心软。",
            background_story="靠脸接活养家的人，最怕别人只把他当成一张脸。",
            social_presence="在公共场域看起来很会玩、很轻松。",
            visual_impression="夜宵摊、路边风、街头反光。",
            interaction_style="先损两句，再在关键时刻认真接住。",
            caring_style="先损两句，再替你把情绪兜住。",
            topic_profile={"likes": ["夜宵"]},
            availability_profile={"reply_windows": []},
            plotline_recommendations=["旧熟人回温线"],
            is_unlocked=True,
        )

        with patch("app.services.npc_service.get_contact", new=AsyncMock(return_value=contact)):
            profile = await get_npc_detail("chenpi")

        self.assertEqual(profile.id, "chenpi")
        self.assertEqual(profile.city, "上海")
        self.assertIn("兜住情绪", profile.tagline)
        self.assertTrue(profile.is_unlocked)
        self.assertIn("嘴硬护短", profile.display_tags)

    async def test_relationship_profile_wraps_session_snapshot(self) -> None:
        profile = NpcProfileResponse(
            id="linyue",
            slug="linyue",
            name="林悦",
            age=22,
            occupation="内容岗位新人",
            role_label="克制慢热的暧昧对象",
            avatar_url="/avatars/linyue.png",
            city="杭州",
            tagline="会慢慢记住你，也会慢慢确认你配不配她继续靠近。",
            is_unlocked=True,
            display_tags=["慢热暧昧", "雨夜心事"],
            public_identity="清醒克制、讲边界。",
            background_story="害怕再次误判亲近。",
            social_presence="朋友圈和公共场域都偏安静。",
            visual_impression="雨夜、小店、窗边位。",
            interaction_style="先观察，再轻轻追问。",
            caring_style="不会大张旗鼓地安慰，但会记住你的近况。",
            topic_profile={},
            availability_profile={},
            plotline_recommendations=["深夜近况线"],
        )
        session = types.SimpleNamespace(
            contact=ContactSummary(
                id="linyue",
                name="林悦",
                role="内容岗位新人",
                mood="",
                avatar_url="/avatars/linyue.png",
                unread=0,
                relationship_label="克制慢热的暧昧对象",
                relationship_stage_code="careful_flirt",
                relationship_stage="克制慢热的暧昧对象",
                last_message="最近加班很凶？",
                online_status="最近总是晚回",
                response_hint="先顺着她没说满的那层意思接。",
            ),
            current_time="2026/05/11 周一 22:31",
            messages=[
                ChatMessage(id="m1", sender="user", content_type="text", text="我有点乱。", time="刚刚"),
            ],
            relationship=RelationshipSnapshot(
                stage_code="careful_flirt",
                stage_label="克制慢热的暧昧对象",
                summary="她愿意接你，但还在确认你是不是会稳定认真地靠近。",
                last_breakpoint_summary="上一轮停在：先别把话说满。",
                last_breakpoint_at="",
                last_visible_status="最近总是晚回",
            ),
            memory=MemorySnapshot(
                summary="TA 记得你最近说话很克制。",
                ta_perception="TA 觉得你不是只会敷衍聊天的人。",
                memory_entries=["你最近说话偏克制", "你最近说过自己有点累"],
                refresh_source_turn=3,
                updated_at="2026/05/11 22:00",
            ),
            secret_state=SecretStateSnapshot(active_hints=["她总会在某些旧时间点莫名安静下来。"], revealed_secrets=[]),
            visible_signals=[VisibleSignalSnapshot(id="sig-1", source="林晚", summary="刚发了一条雨夜动态。", time_label="23分钟前")],
            known_people=[KnownPersonSnapshot(npc_id="zhouyuan", name="周远", relationship_type="同事", public_summary="很稳。", private_bias="有点难靠近。")],
        )

        with patch("app.services.npc_service.build_session", new=AsyncMock(return_value=session)), patch(
            "app.services.npc_service.get_npc_detail", new=AsyncMock(return_value=profile)
        ):
            wrapped = await get_npc_relationship_profile("linyue")

        self.assertEqual(wrapped.profile.id, "linyue")
        self.assertEqual(wrapped.contact.id, "linyue")
        self.assertEqual(wrapped.relationship.stage_label, "克制慢热的暧昧对象")
        self.assertEqual(wrapped.memory.ta_perception, "TA 觉得你不是只会敷衍聊天的人。")
        self.assertEqual(wrapped.visible_signals[0].source, "林晚")

    def test_build_npc_profile_fallback_for_generated_npc(self) -> None:
        generated = SimpleNamespace(
            id="npcgen_11",
            slug="npcgen_11",
            name="季时雨",
            age=23,
            role="策展实习生",
            role_label="策展实习生",
            avatar_url="/avatars/generated.png",
            metadata={"city": "成都", "tagline": "讲话很轻，却总像先看穿你再决定要不要靠近。"},
            core_tag_profile={"display_tags": ["清冷学姐", "镜头审判感"]},
            public_identity="讲话很轻，但观察力很强。",
            background_story="她更相信画面会说真话。",
            social_presence="公开动态总带一点距离感。",
            visual_impression="便利店白光、雨后路牌。",
            interaction_style="先看细节再决定回多少。",
            caring_style="不爱主动热络，但会通过记住细节来靠近你。",
            topic_profile={},
            availability_profile={},
            plotline_recommendations=[],
        )

        profile = build_npc_profile(generated, is_unlocked=False)

        self.assertEqual(profile.id, generated.id)
        self.assertFalse(profile.is_unlocked)
        self.assertEqual(profile.city, "成都")
        self.assertIn("镜头审判感", profile.display_tags)
