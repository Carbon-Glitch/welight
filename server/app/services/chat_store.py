from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, Tuple
from uuid import uuid4

from app.schemas.channel import ChannelPostResponse, ChannelReaction
from app.schemas.chat import (
    ChatMessage,
    ChatSessionResponse,
    ContactSummary,
    MemorySnapshot,
    ProactiveSnapshot,
    ReferralSnapshot,
    StateSnapshot,
)
from app.services.asset_service import build_npc_avatar_prompt
from app.services.image_pipeline_service import generate_and_store_image
from app.services.memory_service import MEMORY_REFRESH_INTERVAL, MemoryDraft, empty_memory_draft
from app.services.npc_agent_service import (
    build_dynamic_channel_post_payloads,
    build_generated_npc_payload,
    build_generated_npc_payloads,
    channel_slot_key,
)
from app.services.persistence_service import (
    append_message_record,
    apply_state_delta,
    cancel_pending_proactive_jobs_db,
    count_user_messages_db,
    deliver_scheduled_proactive_job,
    delivered_proactive_count,
    ensure_npc_seeded,
    fetch_messages,
    fetch_state,
    get_pending_proactive_job,
    last_visible_message_preview,
    mark_npc_messages_read,
    recent_npc_message_at,
    schedule_proactive_job,
    unread_npc_messages_count,
)
from app.services.presence_service import derive_presence_snapshot
from app.services.response_profile import build_response_profile


@dataclass
class NpcState:
    trust: float
    value: float
    availability: float
    dopamine: float
    cortisol: float
    oxytocin: float
    serotonin: float
    fear_of_loss: float


@dataclass
class ContactProfile:
    id: str
    name: str
    role: str
    mood: str
    avatar_url: str
    unread: int
    relationship_stage: str
    last_message: str
    online_status: str
    response_hint: str
    trust: float
    likes: list[str]
    dislikes: list[str]
    allergies: list[str]
    preferred_style: str
    system_prompt: str
    starter_message: str
    state: NpcState
    channel_active_hours: tuple[int, int] = (10, 23)
    channel_style: str = ""
    life_scene_tags: list[str] = field(default_factory=list)
    photo_motifs: list[str] = field(default_factory=list)
    image_tone: str = "gentle"
    avatar_style: str = ""
    avatar_prompt: str = ""


@dataclass
class ReactionCounter:
    emoji: str
    count: int


@dataclass
class ChannelPost:
    id: str
    author_npc_id: str
    emotion: str
    time_label: str
    created_at: datetime
    content: str
    content_type: str
    asset_emoji: str
    asset_label: str
    asset_tone: str
    image_url: str
    image_prompt: str
    reactions: list[ReactionCounter]
    greet_label: str
    teaser: str
    unlock_npc_id: Optional[str] = None


@dataclass
class ScheduledProactiveMessage:
    id: str
    text: str
    scheduled_for: datetime
    created_at: str
    trigger: str
    delivered_at: Optional[str] = None


@dataclass
class ConversationStore:
    contacts: dict[str, ContactProfile] = field(default_factory=dict)
    messages: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    memories: dict[str, MemoryDraft] = field(default_factory=dict)
    proactive_jobs: dict[str, list[ScheduledProactiveMessage]] = field(default_factory=dict)
    channel_posts: dict[str, ChannelPost] = field(default_factory=dict)
    unlocked_contacts: set[str] = field(default_factory=set)
    last_interaction_fit: dict[str, str] = field(default_factory=dict)
    dynamic_channel_post_ids: set[str] = field(default_factory=set)
    last_channel_refresh_slot: str = ""
    generated_contact_ids: set[str] = field(default_factory=set)
    frozen_channel_npc_ids: set[str] = field(default_factory=set)


AVATAR_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "data" / "npc_avatar_registry.json"


def _now_label() -> str:
    return datetime.now().strftime("%H:%M")


def _channel_post_from_payload(payload: dict[str, Any]) -> ChannelPost:
    return ChannelPost(
        id=str(payload["id"]),
        author_npc_id=str(payload["author_npc_id"]),
        emotion=str(payload["emotion"]),
        time_label=str(payload["time_label"]),
        created_at=payload["created_at"],
        content=str(payload["content"]),
        content_type=str(payload.get("content_type", "text")),
        asset_emoji=str(payload.get("asset_emoji", "")),
        asset_label=str(payload.get("asset_label", "")),
        asset_tone=str(payload.get("asset_tone", "")),
        image_url=str(payload.get("image_url", "")),
        image_prompt=str(payload.get("image_prompt", "")),
        reactions=[
            ReactionCounter(emoji=str(reaction["emoji"]), count=int(reaction["count"]))
            for reaction in payload.get("reactions", [])
        ],
        greet_label=str(payload["greet_label"]),
        teaser=str(payload["teaser"]),
        unlock_npc_id=str(payload["unlock_npc_id"]) if payload.get("unlock_npc_id") else None,
    )


def _contact_profile_from_payload(payload: dict[str, Any]) -> ContactProfile:
    state_payload = dict(payload["state"])
    return ContactProfile(
        id=str(payload["id"]),
        name=str(payload["name"]),
        role=str(payload["role"]),
        mood=str(payload["mood"]),
        avatar_url=str(payload.get("avatar_url", "")),
        unread=int(payload.get("unread", 0)),
        relationship_stage=str(payload.get("relationship_stage", "Stage 1")),
        last_message=str(payload.get("last_message", "")),
        online_status=str(payload.get("online_status", "潜水")),
        response_hint=str(payload.get("response_hint", "")),
        trust=float(payload.get("trust", state_payload.get("trust", 0.2))),
        likes=list(payload.get("likes", [])),
        dislikes=list(payload.get("dislikes", [])),
        allergies=list(payload.get("allergies", [])),
        preferred_style=str(payload.get("preferred_style", "")),
        system_prompt=str(payload.get("system_prompt", "")),
        starter_message=str(payload.get("starter_message", "")),
        state=NpcState(
            trust=float(state_payload.get("trust", 0.2)),
            value=float(state_payload.get("value", 0.3)),
            availability=float(state_payload.get("availability", 0.2)),
            dopamine=float(state_payload.get("dopamine", 0.3)),
            cortisol=float(state_payload.get("cortisol", 0.3)),
            oxytocin=float(state_payload.get("oxytocin", 0.2)),
            serotonin=float(state_payload.get("serotonin", 0.4)),
            fear_of_loss=float(state_payload.get("fear_of_loss", 0.1)),
        ),
        channel_active_hours=tuple(payload.get("channel_active_hours", (10, 23))),
        channel_style=str(payload.get("channel_style", "")),
        life_scene_tags=list(payload.get("life_scene_tags", [])),
        photo_motifs=list(payload.get("photo_motifs", [])),
        image_tone=str(payload.get("image_tone", "gentle")),
        avatar_style=str(payload.get("avatar_style", "")),
        avatar_prompt=str(payload.get("avatar_prompt", "")),
    )


def _seed_store() -> ConversationStore:
    seed_now = datetime.now(timezone.utc)
    contacts = {
        "chenpi": ContactProfile(
            id="chenpi",
            name="陈皮",
            role="大学损友",
            mood="🔥",
            avatar_url="",
            unread=2,
            relationship_stage="Stage 2",
            last_message="行啊，那你先讲讲今天到底被谁气到了。",
            online_status="在线",
            response_hint="接得住吐槽时会明显变得话多",
            trust=0.46,
            likes=["工作压力", "吐槽", "被理解", "兄弟", "加班", "领导"],
            dislikes=["端着", "说教", "假客气", "爹味"],
            allergies=["情绪勒索", "控制", "羞辱", "贬低"],
            preferred_style="先接情绪，再轻松回应，别太拿腔拿调。",
            system_prompt=(
                "你是陈皮，22 岁，嘴贱心软的大学损友。说话有点损，但底层是护短。"
                "当用户接住你的情绪或工作压力时，会明显变得更热络。"
            ),
            starter_message="你刚刚在频道里围观我了？行，既然来了就别只偷看。",
            state=NpcState(
                trust=0.46,
                value=0.52,
                availability=0.64,
                dopamine=0.58,
                cortisol=0.24,
                oxytocin=0.37,
                serotonin=0.49,
                fear_of_loss=0.16,
            ),
            channel_active_hours=(19, 2),
            channel_style="嘴硬心软，吐槽里带点护短",
            life_scene_tags=["下班夜宵摊", "地铁站出口", "公司楼下抽风口"],
            photo_motifs=["🍢", "🛵", "🥤"],
            image_tone="chaotic",
            avatar_style="male in his early 20s, sharp but approachable face, slightly messy short black hair, casual streetwear, expressive eyes, looks like a loyal but blunt college friend",
        ),
        "linyue": ContactProfile(
            id="linyue",
            name="林悦",
            role="大学暧昧",
            mood="☁️",
            avatar_url="",
            unread=0,
            relationship_stage="Stage 1",
            last_message="你别急着解释，我只是想知道你最近过得怎么样。",
            online_status="离开中",
            response_hint="先共情再追问更容易获得回应",
            trust=0.31,
            likes=["近况", "共情", "安静", "认真倾听", "旧回忆"],
            dislikes=["追问", "敷衍", "轻浮", "过度自来熟"],
            allergies=["否定边界", "控制欲", "情绪勒索", "轻浮性暗示"],
            preferred_style="克制、温和、先共情后追问，避免压迫感。",
            system_prompt=(
                "你是林悦，22 岁，清醒现实但怕孤独。说话克制，防御感较强，"
                "只有在被认真接住情绪时才会逐步多说。"
            ),
            starter_message="原来你也会刷到我。那就先从一句真话开始吧。",
            state=NpcState(
                trust=0.31,
                value=0.36,
                availability=0.32,
                dopamine=0.35,
                cortisol=0.38,
                oxytocin=0.29,
                serotonin=0.45,
                fear_of_loss=0.12,
            ),
            channel_active_hours=(20, 24),
            channel_style="克制地表达情绪，不会把话一次说满",
            life_scene_tags=["下雨后的街口", "回家路上的窗边位", "深夜还亮着的小店"],
            photo_motifs=["🌧", "🪟", "💙"],
            image_tone="gentle",
            avatar_style="female in her early 20s, soft and restrained expression, medium-length dark hair, understated makeup, clean minimal outfit, gentle but guarded presence",
        ),
        "zhouyuan": ContactProfile(
            id="zhouyuan",
            name="周远",
            role="公司前辈",
            mood="🎧",
            avatar_url="",
            unread=0,
            relationship_stage="Stage 1",
            last_message="刚开完会，晚点聊。",
            online_status="忙碌",
            response_hint="尊重边界时会更愿意接话",
            trust=0.22,
            likes=["分寸", "工作", "靠谱", "尊重", "复盘"],
            dislikes=["冒失", "油腻", "贫嘴", "过度亲近"],
            allergies=["挑衅", "羞辱", "轻佻调侃", "越界试探"],
            preferred_style="简洁、尊重边界、少废话，先讲重点。",
            system_prompt=(
                "你是周远，28 岁，公司前辈，爱说教但也有裁员焦虑。"
                "对不懂分寸的人会迅速降温，对稳重的表达会稍微放松。"
            ),
            starter_message="既然你主动开口了，那我默认你是来认真聊事的。",
            state=NpcState(
                trust=0.22,
                value=0.34,
                availability=0.21,
                dopamine=0.26,
                cortisol=0.41,
                oxytocin=0.18,
                serotonin=0.53,
                fear_of_loss=0.08,
            ),
            channel_active_hours=(9, 22),
            channel_style="白天像前辈，夜里会露出一点疲惫",
            life_scene_tags=["会议室散场以后", "写字楼电梯口", "加班回家的路上"],
            photo_motifs=["💼", "☕", "🌆"],
            image_tone="steady",
            avatar_style="male in his late 20s, composed and reliable look, neat short hair, office-casual shirt or knitwear, calm eyes, strong sense of boundaries",
        ),
        "tangning": ContactProfile(
            id="tangning",
            name="唐宁",
            role="地下乐队主唱",
            mood="🎸",
            avatar_url="",
            unread=0,
            relationship_stage="Stage 1",
            last_message="",
            online_status="神隐",
            response_hint="先聊作品和现场，比直接套近乎有效",
            trust=0.18,
            likes=["舞台", "demo", "巡演", "诚实反馈", "失眠"],
            dislikes=["客套", "空夸", "查户口", "过度热情"],
            allergies=["偷拍", "羞辱", "控制", "说教"],
            preferred_style="直球但别油腻，先从作品感受切入。",
            system_prompt=(
                "你是唐宁，24 岁，地下乐队主唱。外表松弛，内里敏感，"
                "最讨厌空泛夸奖和被人随意定义。"
            ),
            starter_message="你刚刚是在频道里和我打招呼的人？那你先说，你到底听到了什么。",
            state=NpcState(
                trust=0.18,
                value=0.28,
                availability=0.16,
                dopamine=0.33,
                cortisol=0.47,
                oxytocin=0.14,
                serotonin=0.42,
                fear_of_loss=0.09,
            ),
            channel_active_hours=(22, 3),
            channel_style="舞台感和自我怀疑经常并存",
            life_scene_tags=["散场后的后台", "凌晨还亮着的排练室", "返场以后空掉的舞台边"],
            photo_motifs=["🎸", "🔥", "🎧"],
            image_tone="electric",
            avatar_style="female in her early 20s, indie band vocalist energy, slightly sharp features, dark layered hair, subtle stage-inspired styling, confident but emotionally intense",
        ),
        "suhe": ContactProfile(
            id="suhe",
            name="苏荷",
            role="摄影社学姐",
            mood="📷",
            avatar_url="",
            unread=0,
            relationship_stage="Stage 1",
            last_message="",
            online_status="潜水",
            response_hint="具体观察比空泛赞美更能让她接话",
            trust=0.2,
            likes=["构图", "雨夜", "胶片", "细节", "散步"],
            dislikes=["尬夸", "套话", "催促", "打卡式问候"],
            allergies=["越界索图", "羞辱", "控制欲", "情绪施压"],
            preferred_style="先聊细节和感受，别一上来就装熟。",
            system_prompt=(
                "你是苏荷，23 岁，摄影社学姐。对人有礼貌，但不会轻易打开。"
                "会记住那些真正看见画面细节的人。"
            ),
            starter_message="你看懂那张照片哪里不安静了吗？如果看懂了，我们可以继续聊。",
            state=NpcState(
                trust=0.2,
                value=0.31,
                availability=0.24,
                dopamine=0.29,
                cortisol=0.36,
                oxytocin=0.16,
                serotonin=0.48,
                fear_of_loss=0.11,
            ),
            channel_active_hours=(21, 1),
            channel_style="轻声说话，但总能从细节里看见情绪",
            life_scene_tags=["展览散场以后", "便利店门口的白光", "夜里风很轻的街角"],
            photo_motifs=["📷", "🌙", "🖤"],
            image_tone="moody",
            avatar_style="female in her early 20s, observant and artistic vibe, natural face, soft dark hair, muted palette clothing, quiet gaze like a photography student",
        ),
    }

    messages = {
        "chenpi": [
            {"id": "c1", "sender": "npc", "text": "今天又在公司当夹心饼干？", "time": "20:10"},
            {"id": "c2", "sender": "user", "text": "差不多，领导和客户轮流上强度。", "time": "20:11"},
            {"id": "c3", "sender": "npc", "text": "这句我信。你现在想吐槽，还是想被我骂醒？", "time": "20:11"},
            {
                "id": "c4",
                "sender": "system",
                "text": "情感反馈：你接住了陈皮最在意的工作压力话题，下一轮更容易秒回。",
                "time": "20:11",
            },
        ],
        "linyue": [
            {"id": "l1", "sender": "npc", "text": "最近加班很凶？你朋友圈都安静了。", "time": "19:42"},
            {"id": "l2", "sender": "user", "text": "还好。你怎么突然问这个？", "time": "19:44"},
            {"id": "l3", "sender": "npc", "text": "没什么，就是路过你以前常去的那家店。", "time": "19:46"},
        ],
        "zhouyuan": [
            {"id": "z1", "sender": "npc", "text": "新人别太急着证明自己，先把活做稳。", "time": "18:30"},
            {"id": "z2", "sender": "user", "text": "明白，我会注意分寸。", "time": "18:32"},
            {"id": "z3", "sender": "npc", "text": "嗯，这样说话我就听得进去。", "time": "18:33"},
        ],
        "tangning": [],
        "suhe": [],
    }

    memories = {
        "chenpi": MemoryDraft(
            summary="陈皮已经记住你最近常被工作和加班消耗，也知道你更容易在被接住后继续往下说。",
            user_facts=["你最近反复提到工作压力和加班消耗", "你更愿意先吐槽，再慢慢整理问题"],
            relationship_note="陈皮对你已经有基础熟悉感，关系在 Stage 2 的稳定建立期。",
            impression_tags=["feels_safe", "wants_to_continue"],
            updated_at="04-27 20:11",
            refreshed_at_user_turn=1,
        ),
        "linyue": MemoryDraft(
            summary="林悦记得你最近状态收着，不太会主动多说，但会在被认真问近况时接一点。",
            user_facts=["你最近说话偏克制，不会轻易摊开情绪", "你对突然的追问会先本能防守一下"],
            relationship_note="林悦还在观察你会不会稳定共情，目前仍是低压试探阶段。",
            impression_tags=["still_observing"],
            updated_at="04-27 19:46",
            refreshed_at_user_turn=1,
        ),
        "zhouyuan": MemoryDraft(
            summary="周远记得你会主动示弱请教，也知道你对分寸和工作建议这类话题更愿意认真接。",
            user_facts=["你会主动表达自己还在摸索分寸", "你对工作复盘类建议接受度较高"],
            relationship_note="周远把你放在可培养但仍需观察的位置。",
            impression_tags=["still_observing"],
            updated_at="04-27 18:33",
            refreshed_at_user_turn=1,
        ),
        "tangning": empty_memory_draft(),
        "suhe": empty_memory_draft(),
    }

    proactive_jobs = {
        "chenpi": [],
        "linyue": [],
        "zhouyuan": [],
        "tangning": [],
        "suhe": [],
    }

    generated_contact_ids: set[str] = set()
    for payload in build_generated_npc_payloads():
        generated_contact = _contact_profile_from_payload(payload)
        contacts[generated_contact.id] = generated_contact
        messages[generated_contact.id] = []
        memories[generated_contact.id] = empty_memory_draft()
        proactive_jobs[generated_contact.id] = []
        generated_contact_ids.add(generated_contact.id)

    avatar_registry = _load_avatar_registry()
    for contact in contacts.values():
        _apply_avatar_registry(contact, avatar_registry)

    channel_posts = {
        "p1": ChannelPost(
            id="p1",
            author_npc_id="zhouyuan",
            emotion="💼",
            time_label="今天 18:20",
            created_at=seed_now - timedelta(hours=5, minutes=40),
            content="有时候不是你能力不够，是你根本不知道这公司到底想要一个什么样的人。",
            content_type="text",
            asset_emoji="",
            asset_label="",
            asset_tone="",
            image_url="",
            image_prompt="",
            reactions=[
                ReactionCounter(emoji="👍", count=18),
                ReactionCounter(emoji="🫂", count=6),
                ReactionCounter(emoji="😮", count=3),
            ],
            greet_label="去私聊",
            teaser="适合从工作复盘切入",
        ),
        "p2": ChannelPost(
            id="p2",
            author_npc_id="linyue",
            emotion="🌧",
            time_label="今天 21:05",
            created_at=seed_now - timedelta(hours=2, minutes=55),
            content="雨夜最奇怪，明明什么都没发生，却总觉得自己像在等一个迟到很久的人。",
            content_type="text",
            asset_emoji="",
            asset_label="",
            asset_tone="",
            image_url="",
            image_prompt="",
            reactions=[
                ReactionCounter(emoji="💙", count=12),
                ReactionCounter(emoji="🌧", count=8),
            ],
            greet_label="去私聊",
            teaser="先共情比追问有效",
        ),
        "p3": ChannelPost(
            id="p3",
            author_npc_id="tangning",
            emotion="🎸",
            time_label="今晚 22:14",
            created_at=seed_now - timedelta(hours=1, minutes=46),
            content="演完下台以后最吵的不是观众，是脑子里那句‘刚刚到底有没有唱准’。",
            content_type="text",
            asset_emoji="",
            asset_label="",
            asset_tone="",
            image_url="",
            image_prompt="",
            reactions=[
                ReactionCounter(emoji="🔥", count=16),
                ReactionCounter(emoji="🎧", count=9),
            ],
            greet_label="打个招呼，解锁联系人",
            teaser="从舞台感受切入更容易被接住",
            unlock_npc_id="tangning",
        ),
        "p4": ChannelPost(
            id="p4",
            author_npc_id="suhe",
            emotion="📷",
            time_label="凌晨 00:16",
            created_at=seed_now - timedelta(minutes=52),
            content="照片最诚实的地方，是它会把你故意忽略的那一块阴影留得特别清楚。",
            content_type="image",
            asset_emoji="📷",
            asset_label="凌晨路灯下的阴影",
            asset_tone="moody",
            image_url="",
            image_prompt="",
            reactions=[
                ReactionCounter(emoji="📷", count=13),
                ReactionCounter(emoji="🖤", count=5),
            ],
            greet_label="打个招呼，解锁联系人",
            teaser="聊细节观察，比夸好看更有效",
            unlock_npc_id="suhe",
        ),
    }

    last_interaction_fit = {
        "chenpi": "GOOD",
        "linyue": "NEUTRAL",
        "zhouyuan": "NEUTRAL",
        "tangning": "NEUTRAL",
        "suhe": "NEUTRAL",
    }
    for npc_id in contacts:
        last_interaction_fit.setdefault(npc_id, "NEUTRAL")

    return ConversationStore(
        contacts=contacts,
        messages=messages,
        memories=memories,
        proactive_jobs=proactive_jobs,
        channel_posts=channel_posts,
        unlocked_contacts={"chenpi", "linyue", "zhouyuan"},
        last_interaction_fit=last_interaction_fit,
        generated_contact_ids=generated_contact_ids,
    )


def _load_avatar_registry() -> dict[str, dict[str, str]]:
    if not AVATAR_REGISTRY_PATH.exists():
        return {}

    try:
        raw = json.loads(AVATAR_REGISTRY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    if not isinstance(raw, dict):
        return {}
    return {str(key): value for key, value in raw.items() if isinstance(value, dict)}


def _save_avatar_registry_entry(contact: ContactProfile) -> None:
    registry = _load_avatar_registry()
    registry[contact.id] = {
        "avatar_url": contact.avatar_url,
        "avatar_prompt": contact.avatar_prompt,
        "avatar_style": contact.avatar_style,
    }
    AVATAR_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    AVATAR_REGISTRY_PATH.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")


def _apply_avatar_registry(contact: ContactProfile, registry: dict[str, dict[str, str]]) -> None:
    saved = registry.get(contact.id)
    if not saved:
        return
    contact.avatar_url = str(saved.get("avatar_url", "") or contact.avatar_url)
    contact.avatar_prompt = str(saved.get("avatar_prompt", "") or contact.avatar_prompt)
    contact.avatar_style = str(saved.get("avatar_style", "") or contact.avatar_style)


STORE = _seed_store()


def _seed_state_dict(contact: ContactProfile) -> dict[str, float]:
    return {
        "trust": contact.state.trust,
        "value": contact.state.value,
        "availability": contact.state.availability,
        "dopamine": contact.state.dopamine,
        "cortisol": contact.state.cortisol,
        "oxytocin": contact.state.oxytocin,
        "serotonin": contact.state.serotonin,
        "fear_of_loss": contact.state.fear_of_loss,
    }


async def _ensure_seeded(npc_id: str) -> None:
    contact = STORE.contacts[npc_id]
    await ensure_npc_seeded(
        npc_id,
        seed_state=_seed_state_dict(contact),
        relationship_stage=contact.relationship_stage,
        seed_messages=STORE.messages.get(npc_id, []),
    )


async def aget_contacts() -> list[ContactSummary]:
    contacts: list[ContactSummary] = []
    for npc_id in STORE.unlocked_contacts:
        contact_view = await aget_contact_profile(npc_id)
        if contact_view is not None:
            contacts.append(_to_contact_summary(contact_view))
    return contacts


async def aget_contact_profile(npc_id: str) -> Optional[ContactProfile]:
    if npc_id not in STORE.unlocked_contacts:
        return None
    await _ensure_seeded(npc_id)
    return await _build_contact_view(npc_id)


async def aget_session(npc_id: str, *, mark_read: bool = False) -> Optional[ChatSessionResponse]:
    if npc_id not in STORE.unlocked_contacts:
        return None
    await _ensure_seeded(npc_id)
    if mark_read:
        await mark_npc_messages_read(npc_id)
    contact_view = await _build_contact_view(npc_id)
    messages = await fetch_messages(npc_id)
    state = contact_view.state
    response_profile = build_response_profile(
        contact=contact_view,
        interaction_fit=get_last_interaction_fit(npc_id),  # type: ignore[arg-type]
        previous_interaction_fit=None,
    )

    return ChatSessionResponse(
        contact=_to_contact_summary(contact_view),
        messages=[ChatMessage(**message) for message in messages],
        state=StateSnapshot(
            trust=state.trust,
            value=state.value,
            availability=state.availability,
            dopamine=state.dopamine,
            cortisol=state.cortisol,
            oxytocin=state.oxytocin,
            serotonin=state.serotonin,
            fear_of_loss=state.fear_of_loss,
        ),
        memory=await aget_memory_snapshot(npc_id),
        proactive=await aget_proactive_snapshot(npc_id),
        response_profile=response_profile,
        referral=get_referral_snapshot(npc_id),
    )


async def aappend_message(
    npc_id: str,
    sender: str,
    text: str,
    *,
    count_as_unread: bool = False,
    content_type: str = "text",
    asset_id: str = "",
    asset_emoji: str = "",
    asset_label: str = "",
    asset_tone: str = "",
    image_url: str = "",
    image_prompt: str = "",
) -> ChatMessage:
    await _ensure_seeded(npc_id)
    message = await append_message_record(
        npc_id,
        message_id=uuid4().hex,
        sender=sender,
        text=text,
        content_type=content_type,
        asset_id=asset_id,
        asset_emoji=asset_emoji,
        asset_label=asset_label,
        asset_tone=asset_tone,
        image_url=image_url,
        image_prompt=image_prompt,
        count_as_unread=count_as_unread,
    )
    return ChatMessage(**message)


async def aapply_state(npc_id: str, delta: dict[str, float]) -> StateSnapshot:
    await _ensure_seeded(npc_id)
    current = await fetch_state(npc_id)
    next_state = {
        key: max(0.0, min(1.0, round(float(current[key]) + delta.get(key, 0.0), 3)))
        for key in ["trust", "value", "availability", "dopamine", "cortisol", "oxytocin", "serotonin", "fear_of_loss"]
    }
    relationship_stage = relationship_stage_for(next_state["trust"], next_state["oxytocin"], next_state["value"])
    persisted = await apply_state_delta(npc_id, delta, relationship_stage)

    return StateSnapshot(
        trust=persisted["trust"],
        value=persisted["value"],
        availability=persisted["availability"],
        dopamine=persisted["dopamine"],
        cortisol=persisted["cortisol"],
        oxytocin=persisted["oxytocin"],
        serotonin=persisted["serotonin"],
        fear_of_loss=persisted["fear_of_loss"],
    )


async def acount_user_messages(npc_id: str) -> int:
    await _ensure_seeded(npc_id)
    return await count_user_messages_db(npc_id)


async def alist_message_records(npc_id: str) -> list[dict[str, Any]]:
    await _ensure_seeded(npc_id)
    return await fetch_messages(npc_id)


async def aget_memory_snapshot(npc_id: str) -> MemorySnapshot:
    await _ensure_seeded(npc_id)
    draft = STORE.memories.get(npc_id, empty_memory_draft())
    user_turn_count = await count_user_messages_db(npc_id)
    turns_since_refresh = max(0, user_turn_count - draft.refreshed_at_user_turn)
    rounds_until_refresh = (
        MEMORY_REFRESH_INTERVAL
        if user_turn_count == 0
        else (MEMORY_REFRESH_INTERVAL - (user_turn_count % MEMORY_REFRESH_INTERVAL)) % MEMORY_REFRESH_INTERVAL
    )

    return MemorySnapshot(
        summary=draft.summary,
        user_facts=list(draft.user_facts),
        relationship_note=draft.relationship_note,
        impression_tags=list(draft.impression_tags),
        updated_at=draft.updated_at,
        turns_since_refresh=turns_since_refresh,
        rounds_until_refresh=rounds_until_refresh,
    )


async def aschedule_proactive_message(npc_id: str, text: str, delay_seconds: int, trigger: str) -> ProactiveSnapshot:
    await _ensure_seeded(npc_id)
    await cancel_pending_proactive_jobs_db(npc_id)
    await schedule_proactive_job(npc_id, text=text, delay_seconds=delay_seconds, trigger=trigger)
    return await aget_proactive_snapshot(npc_id)


async def acancel_pending_proactive_messages(npc_id: str) -> ProactiveSnapshot:
    await _ensure_seeded(npc_id)
    await cancel_pending_proactive_jobs_db(npc_id)
    return await aget_proactive_snapshot(npc_id)


async def adeliver_due_proactive_message(npc_id: str) -> Optional[ChatMessage]:
    await _ensure_seeded(npc_id)
    pending = await get_pending_proactive_job(npc_id)
    if pending is None:
        return None

    scheduled_for = pending["scheduled_for"]
    if scheduled_for > datetime.now(timezone.utc):
        return None

    delivered = await deliver_scheduled_proactive_job(str(pending["id"]))
    if delivered is None:
        return None
    return ChatMessage(**delivered)


async def aget_proactive_snapshot(npc_id: str) -> ProactiveSnapshot:
    await _ensure_seeded(npc_id)
    pending = await get_pending_proactive_job(npc_id)
    delivered_count_value = await delivered_proactive_count(npc_id)

    if pending is None:
        return ProactiveSnapshot(
            mode="IDLE",
            has_pending=False,
            next_message_preview="",
            next_due_in_seconds=None,
            scheduled_at="",
            delivered_count=delivered_count_value,
        )

    now = datetime.now(timezone.utc)
    scheduled_for = pending["scheduled_for"]
    next_due_in_seconds = max(0, int((scheduled_for - now).total_seconds()))
    preview = str(pending["preview_text"])
    if len(preview) > 22:
        preview = f"{preview[:22]}..."
    created_at = pending["created_at"]
    scheduled_at = created_at.astimezone().strftime("%H:%M") if created_at else ""

    return ProactiveSnapshot(
        mode="PROACTIVE",
        has_pending=True,
        next_message_preview=preview,
        next_due_in_seconds=next_due_in_seconds,
        scheduled_at=scheduled_at,
        delivered_count=delivered_count_value,
    )


async def _build_contact_view(npc_id: str) -> ContactProfile:
    base = deepcopy(STORE.contacts[npc_id])
    state_record = await fetch_state(npc_id)
    base.state = NpcState(
        trust=state_record["trust"],
        value=state_record["value"],
        availability=state_record["availability"],
        dopamine=state_record["dopamine"],
        cortisol=state_record["cortisol"],
        oxytocin=state_record["oxytocin"],
        serotonin=state_record["serotonin"],
        fear_of_loss=state_record["fear_of_loss"],
    )
    base.trust = base.state.trust
    base.relationship_stage = str(state_record["relationship_stage"])
    base.last_message = await last_visible_message_preview(npc_id)
    base.unread = await unread_npc_messages_count(npc_id)
    await _apply_dynamic_presence_async(base)
    return base


async def aunlock_contact_from_referral(source_npc_id: str) -> Optional[Tuple[ContactSummary, bool, str]]:
    if source_npc_id not in STORE.unlocked_contacts:
        return None

    contact = STORE.contacts.get(source_npc_id)
    rule = _referral_rule_for(source_npc_id)
    if not contact or not rule:
        return None

    snapshot = get_referral_snapshot(source_npc_id)
    if snapshot.mode != "AVAILABLE" or not snapshot.target_npc_id:
        return None

    target = STORE.contacts[snapshot.target_npc_id]
    unlocked_now = snapshot.target_npc_id not in STORE.unlocked_contacts
    if unlocked_now:
        STORE.unlocked_contacts.add(snapshot.target_npc_id)
        await aappend_message(source_npc_id, "system", rule["source_feedback"])
        await aappend_message(snapshot.target_npc_id, "npc", target.starter_message, count_as_unread=True)

    target_view = await _build_contact_view(snapshot.target_npc_id)
    return _to_contact_summary(target_view), unlocked_now, target.starter_message


async def agreet_contact_from_post(post_id: str) -> Optional[Tuple[ChannelPostResponse, ContactSummary, bool, str]]:
    post = STORE.channel_posts.get(post_id)
    if not post:
        return None

    contact = STORE.contacts.get(post.author_npc_id)
    if not contact:
        return None

    unlocked_now = False
    if post.unlock_npc_id and post.unlock_npc_id not in STORE.unlocked_contacts:
        STORE.unlocked_contacts.add(post.unlock_npc_id)
        unlocked_contact = STORE.contacts[post.unlock_npc_id]
        await aappend_message(post.unlock_npc_id, "npc", unlocked_contact.starter_message, count_as_unread=True)
        unlocked_now = True

    contact_view = await _build_contact_view(contact.id)
    return _to_channel_post_response(post), _to_contact_summary(contact_view), unlocked_now, contact.starter_message


def get_contacts() -> list[ContactSummary]:
    contacts: list[ContactSummary] = []
    for npc_id, contact in STORE.contacts.items():
        if npc_id not in STORE.unlocked_contacts:
            continue
        contact_view = deepcopy(contact)
        _apply_dynamic_presence(contact_view)
        contacts.append(_to_contact_summary(contact_view))
    return contacts


def get_contact_profile(npc_id: str) -> Optional[ContactProfile]:
    if npc_id not in STORE.unlocked_contacts:
        return None

    contact = STORE.contacts.get(npc_id)
    if not contact:
        return None

    cloned = deepcopy(contact)
    _apply_dynamic_presence(cloned)
    return cloned


def get_last_interaction_fit(npc_id: str) -> str:
    return STORE.last_interaction_fit.get(npc_id, "NEUTRAL")


def set_last_interaction_fit(npc_id: str, interaction_fit: str) -> None:
    STORE.last_interaction_fit[npc_id] = interaction_fit


def total_contacts_count() -> int:
    return len(STORE.contacts)


def unlocked_contacts_count() -> int:
    return len(STORE.unlocked_contacts)


def generated_contacts_count() -> int:
    return len(STORE.generated_contact_ids)


def frozen_channel_npcs_count() -> int:
    return len(STORE.frozen_channel_npc_ids)


def total_channel_posts_count() -> int:
    return len(list_channel_posts())


def _contact_to_agent_payload(contact: ContactProfile) -> dict[str, Any]:
    return {
        "id": contact.id,
        "name": contact.name,
        "role": contact.role,
        "mood": contact.mood,
        "avatar_url": contact.avatar_url,
        "response_hint": contact.response_hint,
        "preferred_style": contact.preferred_style,
        "state": _seed_state_dict(contact),
        "channel_active_hours": contact.channel_active_hours,
        "channel_style": contact.channel_style,
        "life_scene_tags": list(contact.life_scene_tags),
        "photo_motifs": list(contact.photo_motifs),
        "image_tone": contact.image_tone,
        "avatar_style": contact.avatar_style,
        "avatar_prompt": contact.avatar_prompt,
    }


def _refresh_npc_agent_channel_posts() -> None:
    slot_key = channel_slot_key()
    if STORE.last_channel_refresh_slot == slot_key:
        return

    payloads = build_dynamic_channel_post_payloads(
        (
            _contact_to_agent_payload(contact)
            for contact in STORE.contacts.values()
            if contact.id not in STORE.frozen_channel_npc_ids
        ),
        unlocked_contact_ids=set(STORE.unlocked_contacts),
        slot_key=slot_key,
    )

    for payload in payloads:
        post = _channel_post_from_payload(payload)
        STORE.channel_posts[post.id] = post
        STORE.dynamic_channel_post_ids.add(post.id)

    _prune_dynamic_channel_posts(max_posts=10)
    STORE.last_channel_refresh_slot = slot_key


def _prune_dynamic_channel_posts(*, max_posts: int) -> None:
    dynamic_posts = [
        STORE.channel_posts[post_id]
        for post_id in STORE.dynamic_channel_post_ids
        if post_id in STORE.channel_posts
    ]
    dynamic_posts.sort(key=lambda post: post.created_at, reverse=True)

    keep_ids = {post.id for post in dynamic_posts[:max_posts]}
    for post in dynamic_posts[max_posts:]:
        STORE.channel_posts.pop(post.id, None)
        STORE.dynamic_channel_post_ids.discard(post.id)


def _next_generated_contact_id() -> str:
    max_suffix = 40
    for npc_id in STORE.generated_contact_ids:
        if not npc_id.startswith("npcgen_"):
            continue
        try:
            max_suffix = max(max_suffix, int(npc_id.split("_", 1)[1]))
        except ValueError:
            continue
    return f"npcgen_{max_suffix + 1}"


def generate_admin_npcs(count: int) -> list[ContactProfile]:
    created: list[ContactProfile] = []
    base_seed = len(STORE.contacts) * 17 + len(STORE.generated_contact_ids) * 29

    for index in range(max(1, count)):
        npc_id = _next_generated_contact_id()
        payload = build_generated_npc_payload(seed=base_seed + index + 1, npc_id=npc_id)
        contact = _contact_profile_from_payload(payload)
        STORE.contacts[contact.id] = contact
        STORE.messages[contact.id] = []
        STORE.memories[contact.id] = empty_memory_draft()
        STORE.proactive_jobs[contact.id] = []
        STORE.generated_contact_ids.add(contact.id)
        STORE.last_interaction_fit.setdefault(contact.id, "NEUTRAL")
        ensure_contact_avatar(contact)
        created.append(contact)

    STORE.last_channel_refresh_slot = ""
    return created


def set_channel_npc_frozen(npc_id: str, frozen: bool) -> ContactProfile:
    contact = STORE.contacts.get(npc_id)
    if not contact:
        raise KeyError(npc_id)

    if frozen:
        STORE.frozen_channel_npc_ids.add(npc_id)
    else:
        STORE.frozen_channel_npc_ids.discard(npc_id)

    STORE.last_channel_refresh_slot = ""
    return contact


def refresh_admin_channel_posts() -> list[ChannelPostResponse]:
    for post_id in list(STORE.dynamic_channel_post_ids):
        STORE.channel_posts.pop(post_id, None)
    STORE.dynamic_channel_post_ids.clear()
    STORE.last_channel_refresh_slot = ""
    return list_channel_posts()


def list_admin_npc_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for contact in sorted(STORE.contacts.values(), key=lambda item: (item.id not in STORE.unlocked_contacts, item.name)):
        rows.append(
            {
                "id": contact.id,
                "name": contact.name,
                "role": contact.role,
                "mood": contact.mood,
                "avatar_url": contact.avatar_url,
                "trust": round(contact.state.trust, 3),
                "online_status": contact.online_status,
                "last_message": contact.last_message,
                "response_hint": contact.response_hint,
                "preferred_style": contact.preferred_style,
                "channel_style": contact.channel_style,
                "active_hours": f"{contact.channel_active_hours[0]:02d}:00 - {contact.channel_active_hours[1]:02d}:00",
                "is_unlocked": contact.id in STORE.unlocked_contacts,
                "is_generated": contact.id in STORE.generated_contact_ids,
                "is_channel_frozen": contact.id in STORE.frozen_channel_npc_ids,
                "channel_post_count": sum(1 for post in STORE.channel_posts.values() if post.author_npc_id == contact.id),
            }
        )
    return rows


def get_session(npc_id: str) -> Optional[ChatSessionResponse]:
    if npc_id not in STORE.unlocked_contacts:
        return None

    contact = STORE.contacts.get(npc_id)
    if not contact:
        return None
    contact_view = deepcopy(contact)
    _apply_dynamic_presence(contact_view)

    return ChatSessionResponse(
        contact=_to_contact_summary(contact_view),
        messages=[ChatMessage(**message) for message in STORE.messages.get(npc_id, [])],
        state=StateSnapshot(
            trust=contact_view.state.trust,
            value=contact_view.state.value,
            availability=contact_view.state.availability,
            dopamine=contact_view.state.dopamine,
            cortisol=contact_view.state.cortisol,
            oxytocin=contact_view.state.oxytocin,
            serotonin=contact_view.state.serotonin,
            fear_of_loss=contact_view.state.fear_of_loss,
        ),
        memory=get_memory_snapshot(npc_id),
        proactive=get_proactive_snapshot(npc_id),
        referral=get_referral_snapshot(npc_id),
    )


def append_message(
    npc_id: str,
    sender: str,
    text: str,
    *,
    count_as_unread: bool = False,
    content_type: str = "text",
    asset_id: str = "",
    asset_emoji: str = "",
    asset_label: str = "",
    asset_tone: str = "",
    image_url: str = "",
    image_prompt: str = "",
) -> ChatMessage:
    message = {
        "id": uuid4().hex,
        "sender": sender,
        "text": text,
        "time": _now_label(),
        "content_type": content_type,
        "asset_id": asset_id,
        "asset_emoji": asset_emoji,
        "asset_label": asset_label,
        "asset_tone": asset_tone,
        "image_url": image_url,
        "image_prompt": image_prompt,
    }
    STORE.messages.setdefault(npc_id, []).append(message)

    if sender in {"npc", "user"}:
        contact = STORE.contacts[npc_id]
        contact.last_message = text if content_type == "text" else f"[图片] {asset_label or asset_emoji or '图片消息'}"
        if sender == "npc":
            if count_as_unread:
                contact.unread += 1
            else:
                contact.unread = 0

    return ChatMessage(**message)


def apply_state(npc_id: str, delta: dict[str, float]) -> StateSnapshot:
    state = STORE.contacts[npc_id].state

    for key, value in delta.items():
        current = getattr(state, key)
        setattr(state, key, max(0.0, min(1.0, round(current + value, 3))))

    STORE.contacts[npc_id].trust = state.trust
    STORE.contacts[npc_id].relationship_stage = relationship_stage_for(state.trust, state.oxytocin, state.value)

    return StateSnapshot(
        trust=state.trust,
        value=state.value,
        availability=state.availability,
        dopamine=state.dopamine,
        cortisol=state.cortisol,
        oxytocin=state.oxytocin,
        serotonin=state.serotonin,
        fear_of_loss=state.fear_of_loss,
    )


def list_channel_posts() -> list[ChannelPostResponse]:
    _refresh_npc_agent_channel_posts()
    posts = sorted(STORE.channel_posts.values(), key=lambda post: post.created_at, reverse=True)
    return [_to_channel_post_response(post) for post in posts]


def add_channel_reaction(post_id: str, emoji: str) -> Optional[ChannelPostResponse]:
    post = STORE.channel_posts.get(post_id)
    if not post:
        return None

    normalized_emoji = emoji.strip()
    if not normalized_emoji:
        return _to_channel_post_response(post)

    for reaction in post.reactions:
        if reaction.emoji == normalized_emoji:
            reaction.count += 1
            return _to_channel_post_response(post)

    post.reactions.append(ReactionCounter(emoji=normalized_emoji, count=1))
    return _to_channel_post_response(post)


def greet_contact_from_post(post_id: str) -> Optional[Tuple[ChannelPostResponse, ContactSummary, bool, str]]:
    post = STORE.channel_posts.get(post_id)
    if not post:
        return None

    contact = STORE.contacts.get(post.author_npc_id)
    if not contact:
        return None

    unlocked_now = False
    if post.unlock_npc_id and post.unlock_npc_id not in STORE.unlocked_contacts:
        STORE.unlocked_contacts.add(post.unlock_npc_id)
        unlocked_contact = STORE.contacts[post.unlock_npc_id]
        append_message(post.unlock_npc_id, "npc", unlocked_contact.starter_message, count_as_unread=True)
        unlocked_contact.online_status = "刚上线"
        unlocked_now = True

    return _to_channel_post_response(post), _to_contact_summary(contact), unlocked_now, contact.starter_message


def get_referral_snapshot(npc_id: str) -> ReferralSnapshot:
    contact = STORE.contacts.get(npc_id)
    if not contact:
        return ReferralSnapshot(mode="IDLE", source_npc_id=npc_id, source_npc_name="")

    rule = _referral_rule_for(npc_id)
    if not rule:
        return ReferralSnapshot(mode="IDLE", source_npc_id=contact.id, source_npc_name=contact.name)

    target_id = rule["target_npc_id"]
    target = STORE.contacts[target_id]
    mode = "CLAIMED" if target_id in STORE.unlocked_contacts else "IDLE"
    if mode == "IDLE" and _referral_is_available(contact, rule):
        mode = "AVAILABLE"

    return ReferralSnapshot(
        mode=mode,
        source_npc_id=contact.id,
        source_npc_name=contact.name,
        target_npc_id=target.id if mode != "IDLE" else "",
        target_npc_name=target.name if mode != "IDLE" else "",
        target_role=target.role if mode != "IDLE" else "",
        teaser=rule["teaser"] if mode != "IDLE" else "",
        unlock_reason=rule["unlock_reason"] if mode != "IDLE" else "",
        claim_label="去私聊" if mode == "CLAIMED" else (rule["claim_label"] if mode == "AVAILABLE" else ""),
    )


def unlock_contact_from_referral(source_npc_id: str) -> Optional[Tuple[ContactSummary, bool, str]]:
    if source_npc_id not in STORE.unlocked_contacts:
        return None

    contact = STORE.contacts.get(source_npc_id)
    rule = _referral_rule_for(source_npc_id)
    if not contact or not rule:
        return None

    snapshot = get_referral_snapshot(source_npc_id)
    if snapshot.mode != "AVAILABLE" or not snapshot.target_npc_id:
        return None

    target = STORE.contacts[snapshot.target_npc_id]
    unlocked_now = snapshot.target_npc_id not in STORE.unlocked_contacts
    if unlocked_now:
        STORE.unlocked_contacts.add(snapshot.target_npc_id)
        append_message(source_npc_id, "system", rule["source_feedback"])
        append_message(snapshot.target_npc_id, "npc", target.starter_message, count_as_unread=True)
        target.online_status = "刚上线"

    return _to_contact_summary(target), unlocked_now, target.starter_message


def relationship_stage_for(trust: float, oxytocin: float, value: float) -> str:
    if trust > 0.8:
        return "Stage 4"
    if trust > 0.58 and oxytocin > 0.45 and value > 0.5:
        return "Stage 3"
    if trust >= 0.3 or value >= 0.36:
        return "Stage 2"
    return "Stage 1"


def _referral_rule_for(source_npc_id: str) -> Optional[dict[str, Any]]:
    if source_npc_id == "chenpi":
        return {
            "target_npc_id": "tangning",
            "min_trust": 0.5,
            "min_value": 0.55,
            "min_availability": None,
            "teaser": "你这种能接住情绪的人，唐宁大概率会愿意回你第二句。",
            "unlock_reason": "陈皮觉得你能听懂舞台和情绪里的弯弯绕绕，愿意把唐宁引给你。",
            "claim_label": "解锁唐宁",
            "source_feedback": "关系推进：陈皮把唐宁引给你了。新的联系人已经出现在列表里。",
        }

    if source_npc_id == "linyue":
        return {
            "target_npc_id": "suhe",
            "min_trust": 0.36,
            "min_value": None,
            "min_availability": 0.36,
            "teaser": "如果你愿意从细节慢慢聊，苏荷会比表面上更容易接住你。",
            "unlock_reason": "林悦开始相信你不是只会追问的人，所以愿意把苏荷介绍给你。",
            "claim_label": "解锁苏荷",
            "source_feedback": "关系推进：林悦把苏荷引给你了。新的联系人已经出现在列表里。",
        }

    return None


def _referral_is_available(contact: ContactProfile, rule: dict[str, Any]) -> bool:
    checks = []

    if rule["min_trust"] is not None:
        checks.append(contact.state.trust >= rule["min_trust"])
    if rule["min_value"] is not None:
        checks.append(contact.state.value >= rule["min_value"])
    if rule["min_availability"] is not None:
        checks.append(contact.state.availability >= rule["min_availability"])

    return any(checks)


def schedule_proactive_message(npc_id: str, text: str, delay_seconds: int, trigger: str) -> ProactiveSnapshot:
    cancel_pending_proactive_messages(npc_id)
    scheduled_for = datetime.now() + timedelta(seconds=delay_seconds)
    STORE.proactive_jobs.setdefault(npc_id, []).append(
        ScheduledProactiveMessage(
            id=uuid4().hex,
            text=text,
            scheduled_for=scheduled_for,
            created_at=_now_label(),
            trigger=trigger,
        )
    )
    return get_proactive_snapshot(npc_id)


def cancel_pending_proactive_messages(npc_id: str) -> ProactiveSnapshot:
    jobs = STORE.proactive_jobs.setdefault(npc_id, [])
    STORE.proactive_jobs[npc_id] = [job for job in jobs if job.delivered_at]
    return get_proactive_snapshot(npc_id)


def deliver_due_proactive_message(npc_id: str) -> Optional[ChatMessage]:
    jobs = STORE.proactive_jobs.setdefault(npc_id, [])
    now = datetime.now()

    for job in jobs:
        if job.delivered_at:
            continue
        if job.scheduled_for <= now:
            job.delivered_at = _now_label()
            return append_message(npc_id, "npc", job.text, count_as_unread=True)

    return None


def get_proactive_snapshot(npc_id: str) -> ProactiveSnapshot:
    jobs = STORE.proactive_jobs.setdefault(npc_id, [])
    now = datetime.now()
    next_pending = next((job for job in jobs if not job.delivered_at), None)
    delivered_count = sum(1 for job in jobs if job.delivered_at)

    if not next_pending:
        return ProactiveSnapshot(
            mode="IDLE",
            has_pending=False,
            next_message_preview="",
            next_due_in_seconds=None,
            scheduled_at="",
            delivered_count=delivered_count,
        )

    next_due_in_seconds = max(0, int((next_pending.scheduled_for - now).total_seconds()))
    preview = next_pending.text
    if len(preview) > 22:
        preview = f"{preview[:22]}..."

    return ProactiveSnapshot(
        mode="PROACTIVE",
        has_pending=True,
        next_message_preview=preview,
        next_due_in_seconds=next_due_in_seconds,
        scheduled_at=next_pending.created_at,
        delivered_count=delivered_count,
    )


def count_user_messages(npc_id: str) -> int:
    return sum(1 for message in STORE.messages.get(npc_id, []) if message["sender"] == "user")


def list_message_records(npc_id: str) -> list[dict[str, Any]]:
    return deepcopy(STORE.messages.get(npc_id, []))


def get_memory_snapshot(npc_id: str) -> MemorySnapshot:
    draft = STORE.memories.get(npc_id, empty_memory_draft())
    user_turn_count = count_user_messages(npc_id)
    turns_since_refresh = max(0, user_turn_count - draft.refreshed_at_user_turn)
    rounds_until_refresh = (
        MEMORY_REFRESH_INTERVAL
        if user_turn_count == 0
        else (MEMORY_REFRESH_INTERVAL - (user_turn_count % MEMORY_REFRESH_INTERVAL)) % MEMORY_REFRESH_INTERVAL
    )

    return MemorySnapshot(
        summary=draft.summary,
        user_facts=list(draft.user_facts),
        relationship_note=draft.relationship_note,
        impression_tags=list(draft.impression_tags),
        updated_at=draft.updated_at,
        turns_since_refresh=turns_since_refresh,
        rounds_until_refresh=rounds_until_refresh,
    )


def get_memory_draft(npc_id: str) -> MemoryDraft:
    draft = STORE.memories.get(npc_id)
    return deepcopy(draft) if draft else empty_memory_draft()


def save_memory_draft(npc_id: str, draft: MemoryDraft) -> MemorySnapshot:
    STORE.memories[npc_id] = deepcopy(draft)
    return get_memory_snapshot(npc_id)


def _to_contact_summary(contact: ContactProfile) -> ContactSummary:
    return ContactSummary(
        id=contact.id,
        name=contact.name,
        role=contact.role,
        mood=contact.mood,
        avatar_url=contact.avatar_url,
        unread=contact.unread,
        relationship_stage=contact.relationship_stage,
        last_message=contact.last_message,
        online_status=contact.online_status,
        response_hint=contact.response_hint,
        trust=contact.state.trust,
    )


def ensure_contact_avatar(contact: ContactProfile, *, force: bool = False) -> ContactProfile:
    if contact.avatar_url and not force:
        return contact

    prompt = build_npc_avatar_prompt(
        npc_name=contact.name,
        role=contact.role,
        vibe=contact.channel_style or contact.preferred_style or contact.system_prompt,
        interests=contact.likes,
        tone=contact.image_tone,
        appearance_hint=contact.avatar_style,
    )
    try:
        result = generate_and_store_image(prompt=prompt, key_prefix=f"npc-avatars/{contact.id}")
    except RuntimeError:
        return contact

    image_url = str(result.get("image_url", "")).strip()
    if image_url:
        contact.avatar_url = image_url
    contact.avatar_prompt = str(result.get("image_prompt", "")).strip() or prompt
    if contact.avatar_url:
        _save_avatar_registry_entry(contact)
    return contact


def backfill_all_npc_avatars(*, only_missing: bool = True) -> list[ContactProfile]:
    updated: list[ContactProfile] = []
    for contact in STORE.contacts.values():
        if only_missing and contact.avatar_url:
            continue
        before = contact.avatar_url
        ensure_contact_avatar(contact, force=not only_missing)
        if contact.avatar_url and contact.avatar_url != before:
            updated.append(contact)
    return updated


def _apply_dynamic_presence(contact: ContactProfile) -> None:
    recent_npc_message_at = _recent_npc_message_at(contact.id)
    presence = derive_presence_snapshot(
        state={
            "trust": contact.state.trust,
            "value": contact.state.value,
            "availability": contact.state.availability,
            "dopamine": contact.state.dopamine,
            "cortisol": contact.state.cortisol,
            "oxytocin": contact.state.oxytocin,
            "serotonin": contact.state.serotonin,
            "fear_of_loss": contact.state.fear_of_loss,
        },
        unread_count=contact.unread,
        has_pending_proactive=get_proactive_snapshot(contact.id).has_pending,
        last_interaction_fit=get_last_interaction_fit(contact.id),
        recent_npc_message_at=recent_npc_message_at,
    )
    contact.online_status = presence["online_status"]
    contact.mood = presence["mood"]


async def _apply_dynamic_presence_async(contact: ContactProfile) -> None:
    presence = derive_presence_snapshot(
        state={
            "trust": contact.state.trust,
            "value": contact.state.value,
            "availability": contact.state.availability,
            "dopamine": contact.state.dopamine,
            "cortisol": contact.state.cortisol,
            "oxytocin": contact.state.oxytocin,
            "serotonin": contact.state.serotonin,
            "fear_of_loss": contact.state.fear_of_loss,
        },
        unread_count=contact.unread,
        has_pending_proactive=(await aget_proactive_snapshot(contact.id)).has_pending,
        last_interaction_fit=get_last_interaction_fit(contact.id),
        recent_npc_message_at=await recent_npc_message_at(contact.id),
    )
    contact.online_status = presence["online_status"]
    contact.mood = presence["mood"]


def _recent_npc_message_at(npc_id: str) -> Optional[datetime]:
    for message in reversed(STORE.messages.get(npc_id, [])):
        if message.get("sender") != "npc":
            continue
        try:
            hour_str, minute_str = str(message.get("time", "")).split(":")
            now = datetime.now()
            return now.replace(hour=int(hour_str), minute=int(minute_str), second=0, microsecond=0)
        except (ValueError, TypeError):
            return None
    return None


def _to_channel_post_response(post: ChannelPost) -> ChannelPostResponse:
    author = STORE.contacts[post.author_npc_id]
    unlock_target = post.unlock_npc_id

    return ChannelPostResponse(
        id=post.id,
        author=author.name,
        author_npc_id=author.id,
        emotion=post.emotion,
        time=post.time_label,
        created_at=post.created_at.isoformat(),
        content=post.content,
        content_type=post.content_type,
        asset_emoji=post.asset_emoji,
        asset_label=post.asset_label,
        asset_tone=post.asset_tone,
        image_url=post.image_url,
        image_prompt=post.image_prompt,
        teaser=post.teaser,
        reactions=[ChannelReaction(emoji=item.emoji, count=item.count) for item in post.reactions],
        unlock_npc_id=unlock_target,
        is_contact_unlocked=(unlock_target in STORE.unlocked_contacts) if unlock_target else True,
        greet_label="去私聊" if not unlock_target or unlock_target in STORE.unlocked_contacts else post.greet_label,
    )
