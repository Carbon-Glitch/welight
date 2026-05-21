"""运行时种子数据 — NPC 初始关系、记忆、对话、朋友圈。

从 character_runtime.py 中提取出来的纯数据，与业务逻辑解耦。
支持直接编辑数据而不需要理解运行时代码。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RuntimeRelationshipSeed:
    stage_code: str
    stage_label: str
    trust: float
    affinity: float
    tension: float
    mystery: float
    summary: str
    last_visible_status: str


@dataclass(frozen=True)
class RuntimeMemorySeed:
    summary: str
    ta_perception: str


# ────────────────────────────────────────────
#  关系种子
# ────────────────────────────────────────────

RELATIONSHIP_SEEDS: dict[str, RuntimeRelationshipSeed] = {
    "sunian": RuntimeRelationshipSeed(
        stage_code="favorite",
        stage_label="特别关注",
        trust=0.72,
        affinity=0.78,
        tension=0.28,
        mystery=0.33,
        summary="她已经很自然地把你放进生活里，分享欲很重，但真正想确认的是你会不会也认真留下来。",
        last_visible_status="刚刚想起你",
    ),
    "luchen": RuntimeRelationshipSeed(
        stage_code="trust_building",
        stage_label="信任建立期",
        trust=0.44,
        affinity=0.36,
        tension=0.31,
        mystery=0.55,
        summary="他愿意让你靠近一点，但每一步都很看重你有没有分寸。",
        last_visible_status="夜里更容易出现",
    ),
    "linwan": RuntimeRelationshipSeed(
        stage_code="warming_up",
        stage_label="暧昧升温期",
        trust=0.58,
        affinity=0.62,
        tension=0.34,
        mystery=0.41,
        summary="她已经开始明显偏向你，只是还在克制自己不要把那份在意说得太满。",
        last_visible_status="最近总是晚回",
    ),
    "zhouxing": RuntimeRelationshipSeed(
        stage_code="cooperation",
        stage_label="合作共赢期",
        trust=0.53,
        affinity=0.27,
        tension=0.24,
        mystery=0.46,
        summary="你们之间的默契建立得很快，而他正在克制自己不要让这份偏心太早失序。",
        last_visible_status="刚开完会",
    ),
    "xuzhiyi": RuntimeRelationshipSeed(
        stage_code="warming_up",
        stage_label="暧昧升温期",
        trust=0.49,
        affinity=0.57,
        tension=0.29,
        mystery=0.44,
        summary="她已经在给你舒服和偏心，只是在等你自己识别出那一点点不一样。",
        last_visible_status="在等你回",
    ),
    "chenyu": RuntimeRelationshipSeed(
        stage_code="exploration",
        stage_label="初识探索期",
        trust=0.28,
        affinity=0.22,
        tension=0.37,
        mystery=0.67,
        summary="他对你有兴趣，但还在试探你是会被风景吸引，还是会认真看见他本人。",
        last_visible_status="刚发完路上的照片",
    ),
    "shenyan": RuntimeRelationshipSeed(
        stage_code="trust_building",
        stage_label="信任建立期",
        trust=0.41,
        affinity=0.25,
        tension=0.39,
        mystery=0.61,
        summary="他已经愿意把问题问得更深，但真正想知道的是，你会不会也认真反问他一句。",
        last_visible_status="深夜更容易出现",
    ),
}

# ────────────────────────────────────────────
#  记忆种子
# ────────────────────────────────────────────

MEMORY_SEEDS: dict[str, RuntimeMemorySeed] = {
    "sunian": RuntimeMemorySeed(
        summary="她记得你会认真接她那些看似很轻的分享，也知道你其实很吃温柔和日常里的偏心。",
        ta_perception="她觉得你不是随便听听的人，你会把她那些小小的分享真的放在心上。",
    ),
    "luchen": RuntimeMemorySeed(
        summary='他记得你能听懂他少说的话，也知道你会对\u201c老地方\u201d这种字眼起反应。',
        ta_perception="他觉得你不是只会热闹聊天的人，你更像能陪他安静走一段夜路的人。",
    ),
    "linwan": RuntimeMemorySeed(
        summary="她记得你能接住她那些绕了一点的表达，也知道你会对她的小失落变得敏感。",
        ta_perception="她觉得你开始会留意她没说满的情绪，这让她很难继续只做体面的那一个。",
    ),
    "zhouxing": RuntimeMemorySeed(
        summary="他记得你不是只会把问题丢给他的人，你也会认真接住他给出的判断和安排。",
        ta_perception="他觉得你是能一起把事做稳的人，但还要再确认你是不是也能接住他的疲惫。",
    ),
    "xuzhiyi": RuntimeMemorySeed(
        summary="她记得你会认真接她那些轻轻的邀约，也知道你会被舒服和留白里的偏心打动。",
        ta_perception="她觉得你不只是享受她的温柔，你也会去读里面那点挑人的意味。",
    ),
    "chenyu": RuntimeMemorySeed(
        summary="他记得你会被风景和画面感打动，也知道你其实在意的不是远方本身，而是有没有人愿意带你一起去。",
        ta_perception="他觉得你不是只看风景的人，你可能真的会想知道他到底想停在哪儿。",
    ),
    "shenyan": RuntimeMemorySeed(
        summary="他记得你不会满足于表面答案，也知道你对被认真追问这件事其实并不抗拒。",
        ta_perception="他觉得你是会在被看见以后，反过来想看见他的人。",
    ),
}

# ────────────────────────────────────────────
#  初始对话
# ────────────────────────────────────────────

INITIAL_MESSAGES: dict[str, list[dict[str, str]]] = {
    "sunian": [
        {"sender": "npc", "text": "今天的风很温柔，想分享给你。"},
        {"sender": "user", "text": "和你分享日常，就是我最喜欢的事。"},
        {"sender": "npc", "text": "那我们明天一起去看海吧。"},
    ],
    "luchen": [
        {"sender": "npc", "text": "下次一起去老地方。你应该会喜欢那边的夜色。"},
        {"sender": "user", "text": "你很少主动提这种地方。"},
        {"sender": "npc", "text": "所以才只跟你说。"},
    ],
    "linwan": [
        {"sender": "npc", "text": "你上次推荐的展览我去看了。"},
        {"sender": "user", "text": "怎么样？有没有哪句留下来？"},
        {"sender": "npc", "text": "有一句。可我更想听你为什么会喜欢它。"},
    ],
    "zhouxing": [
        {"sender": "npc", "text": "方案我放在你邮箱了。最难那段我先替你拆开了。"},
        {"sender": "user", "text": "你总能比我更快看到重点。"},
        {"sender": "npc", "text": "重点我能看，状态还是得你自己说。"},
    ],
    "xuzhiyi": [
        {"sender": "npc", "text": "周末有空吗？一起喝杯咖啡。"},
        {"sender": "user", "text": "听起来不像随口问问。"},
        {"sender": "npc", "text": "那你就当我没有那么随便吧。"},
    ],
    "chenyu": [
        {"sender": "npc", "text": "海边的风景，记得拍给我看。"},
        {"sender": "user", "text": "你这句像是在约我。"},
        {"sender": "npc", "text": "你要是愿意，也可以直接当约。"},
    ],
    "shenyan": [
        {"sender": "npc", "text": "有空聊聊人生理想？或者，先从你最近最放不下的那件事开始。"},
        {"sender": "user", "text": "你怎么总能一下问到点子上。"},
        {"sender": "npc", "text": "因为你其实也在等有人认真问你。"},
    ],
}

# ────────────────────────────────────────────
#  朋友圈种子
# ────────────────────────────────────────────

FEED_POST_SEEDS: list[dict[str, Any]] = [
    {
        "id": "feed-sunian-1",
        "author_npc_id": "sunian",
        "npc_id": "sunian",
        "emotion": "🌊",
        "content": "今天的风很温柔，想分享给你。海边的日落总是让人心里软软的。",
        "content_type": "image",
        "teaser": "适合从海边、日常和想分享的心情切入",
        "unlock_npc_id": "",
        "asset_emoji": "🌊",
        "asset_label": "日落时分的海岸线",
        "asset_tone": "golden",
        "image_url": "/images/photo-seaside-1.jpg",
    },
    {
        "id": "feed-linwan-1",
        "author_npc_id": "linwan",
        "npc_id": "linwan",
        "emotion": "🎫",
        "content": "看完展之后总会有一种很奇怪的安静，好像有些话突然不适合再随便讲出来。",
        "content_type": "text",
        "teaser": "先聊共鸣，再聊她没说满的感受",
        "unlock_npc_id": "",
    },
    {
        "id": "feed-chenyu-1",
        "author_npc_id": "chenyu",
        "npc_id": "chenyu",
        "emotion": "🚗",
        "content": "沿海公路的风一吹，人就很容易把本来不打算说的那句也顺手说出来。",
        "content_type": "image",
        "teaser": "适合从旅行、风景和一起出发的想象切入",
        "unlock_npc_id": "",
        "asset_emoji": "🚗",
        "asset_label": "沿海公路的远方",
        "asset_tone": "breezy",
        "image_url": "/images/photo-seaside-2.jpg",
    },
    {
        "id": "feed-xuzhiyi-1",
        "author_npc_id": "xuzhiyi",
        "npc_id": "xuzhiyi",
        "emotion": "☕",
        "content": "舒服的聊天大多不是因为话题刚好，而是因为有些人一开口你就知道自己可以慢一点。",
        "content_type": "text",
        "teaser": "她在给台阶，也在看你会不会认真走近",
        "unlock_npc_id": "",
    },
    {
        "id": "feed-shenyan-1",
        "author_npc_id": "shenyan",
        "npc_id": "shenyan",
        "emotion": "📝",
        "content": "有些问题之所以一直留着，不是因为没有答案，而是因为没人真的问到那一层。",
        "content_type": "image",
        "teaser": "适合从深夜、问题和你最放不下的那件事切入",
        "unlock_npc_id": "",
        "asset_emoji": "📝",
        "asset_label": "碧蓝海水与远处的空镜",
        "asset_tone": "deep",
        "image_url": "/images/photo-seaside-3.jpg",
    },
]

# ────────────────────────────────────────────
#  默认种子（新 NPC 无预设时使用）
# ────────────────────────────────────────────

DEFAULT_RELATIONSHIP_SEED = RuntimeRelationshipSeed(
    stage_code="new_contact",
    stage_label="新联系人",
    trust=0.2,
    affinity=0.2,
    tension=0.25,
    mystery=0.4,
    summary="",  # 由调用方补充 NPC name
    last_visible_status="刚加上好友",
)

REFERRAL_RULES: dict[str, dict[str, Any]] = {}
