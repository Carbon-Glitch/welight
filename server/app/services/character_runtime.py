from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional
from uuid import uuid4

from sqlalchemy import desc, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import db as db_core
from app.models import (
    ConversationMessage,
    NpcDefinitionRecord,
    NpcFeedPostRecord,
    RedPacketClaimRecord,
    UserNpcMemoryRecord,
    UserNpcRelationshipRecord,
)
from app.schemas.channel import ChannelComment, ChannelGreetResponse, ChannelPostResponse, ChannelReaction
from app.schemas.chat import (
    ChatMessage,
    ChatSessionResponse,
    ContactSummary,
    KnownPersonSnapshot,
    MemorySnapshot,
    RelationshipSnapshot,
    SecretStateSnapshot,
    StateChangeSnapshot,
    ToolCapability,
    UserProfileSnapshot,
    VisibleSignalSnapshot,
)
from app.services.channel_post_mapper import (
    build_visible_signal_summary,
    greet_allowed,
    is_user_post,
    resolve_author_display,
    resolve_greet_fields,
)
from app.services.errors import ConflictError, NotFoundError
from app.services.chat_media_service import build_message_image_url, chat_image_asset_label
from app.services.memory_service import build_memory_draft, should_refresh_memory
from app.services.user_profile_service import get_or_create_user_profile
from app.services.llm_adapter import llm_adapter
from app.services.npc_definition_repository import ensure_seed_definitions, list_npc_secret_layers, list_npc_social_edges
from app.services.prompt_loader import load_prompt
from app.services.time_context import format_time_context


logger = logging.getLogger(__name__)
DEFAULT_USER_ID = "guest-local"
_WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
RELATIONSHIP_STATE_JUDGE_PROMPT = load_prompt(
    "chat/relationship_state_judge.txt",
    fallback=(
        "你是 EgoSandbox 的关系状态整理器。"
        "根据角色卡、当前关系、最近聊天、用户最新输入和角色最新回复，"
        "输出 JSON，字段包括 stage_code、stage_label、relationship_summary、"
        "last_breakpoint_summary、last_visible_status、unlock_secret_ids。"
        "不要输出任何量化关系状态。"
    ),
)
MOMENTS_REPLY_PROMPT = load_prompt(
    "channel/moments_reply_agent.txt",
    fallback="你是真实微信用户，回复朋友圈评论，简短自然。",
)


@dataclass(frozen=True)
class RuntimeContact:
    id: str
    slug: str
    version: int
    name: str
    age: int
    role: str
    role_label: str
    avatar_url: str
    starter_message: str
    image_tone: str
    life_scene_tags: list[str]
    photo_motifs: list[str]
    public_identity: str
    background_story: str
    social_presence: str
    visual_impression: str
    interaction_style: str
    caring_style: str
    secret_profile: dict[str, Any]
    true_motivation: str
    inner_conflict: str
    core_tag_profile: dict[str, Any] = field(default_factory=dict)
    topic_profile: dict[str, Any] = field(default_factory=dict)
    availability_profile: dict[str, Any] = field(default_factory=dict)
    plotline_recommendations: list[str] = field(default_factory=list)
    past_key_events: list[dict[str, Any]] = field(default_factory=list)
    visibility_boundary: dict[str, Any] = field(default_factory=dict)
    asset_profile: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    is_unlocked: bool = True
    gender: str = ""


from app.data.runtime_seeds import (
    RuntimeRelationshipSeed,
    RuntimeMemorySeed,
    RELATIONSHIP_SEEDS as _RELATIONSHIP_SEEDS,
    MEMORY_SEEDS as _MEMORY_SEEDS,
    INITIAL_MESSAGES as _INITIAL_MESSAGES,
    FEED_POST_SEEDS as _FEED_POST_SEEDS,
    DEFAULT_RELATIONSHIP_SEED,
    REFERRAL_RULES as _REFERRAL_RULES,
)






async def _ensure_npc_state_in_session(session: AsyncSession, definition: NpcDefinitionRecord) -> None:
    """确保单个 NPC 的关系/记忆/初始消息存在（共用子函数）。"""
    # ── 关系 ──
    relation = await session.scalar(
        select(UserNpcRelationshipRecord).where(
            UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
            UserNpcRelationshipRecord.npc_id == definition.id,
        )
    )
    if relation is None:
        seed = _RELATIONSHIP_SEEDS.get(definition.id) or RuntimeRelationshipSeed(
            stage_code="new_contact",
            stage_label=definition.role_label or "新联系人",
            trust=0.2,
            affinity=0.2,
            tension=0.25,
            mystery=0.4,
            summary=f"你们刚建立联系，{definition.name} 还在观察你值不值得继续说下去。",
            last_visible_status="刚加上好友",
        )
        session.add(
            UserNpcRelationshipRecord(
                id=f"{DEFAULT_USER_ID}:{definition.id}",
                user_id=DEFAULT_USER_ID,
                npc_id=definition.id,
                relationship_stage_code=seed.stage_code,
                relationship_stage_label=seed.stage_label,
                trust=seed.trust,
                affinity=seed.affinity,
                tension=seed.tension,
                mystery=seed.mystery,
                relationship_summary=seed.summary,
                last_breakpoint_summary="",
                last_visible_status=seed.last_visible_status,
                unlocked_secret_ids_json=[],
            )
        )

    # ── 记忆 ──
    memory = await session.scalar(
        select(UserNpcMemoryRecord).where(
            UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
            UserNpcMemoryRecord.npc_id == definition.id,
        )
    )
    if memory is None:
        seed_memory = _MEMORY_SEEDS.get(definition.id) or RuntimeMemorySeed("", "")
        initial_memory = seed_memory.summary or (
            f"刚认识时，你只知道{definition.name}是{definition.role_label or definition.occupation}，"
            f"TA 给你的第一印象是{definition.public_identity or definition.social_presence or '还在慢慢观察'}。"
        )
        session.add(
            UserNpcMemoryRecord(
                id=f"{DEFAULT_USER_ID}:{definition.id}",
                user_id=DEFAULT_USER_ID,
                npc_id=definition.id,
                memory_summary=initial_memory,
                ta_perception=seed_memory.ta_perception,
                memory_entries_json=[initial_memory],
                refresh_source_turn=0,
            )
        )
    elif not list(memory.memory_entries_json or []) and memory.memory_summary:
        memory.memory_entries_json = [memory.memory_summary]

    # ── 初始消息 ──
    existing_count = await session.scalar(
        select(func.count())
        .select_from(ConversationMessage)
        .where(ConversationMessage.session_id == definition.id)
    )
    if int(existing_count or 0) == 0:
        initial_messages = _INITIAL_MESSAGES.get(definition.id, [])
        for index, item in enumerate(initial_messages, start=1):
            created_at = datetime.now(timezone.utc) - timedelta(minutes=(len(initial_messages) - index + 1) * 2)
            session.add(
                ConversationMessage(
                    id=f"{definition.id}:seed:{index}",
                    user_id=DEFAULT_USER_ID,
                    npc_id=definition.id,
                    session_id=definition.id,
                    sender_type=item["sender"],
                    content_type="text",
                    text=item["text"],
                    media_payload_json={},
                    visible_to_npc=True,
                    status="sent",
                    metadata_json={},
                    created_at=created_at,
                )
            )


async def ensure_character_runtime_seed() -> None:
    await ensure_seed_definitions()
    factory = db_core.get_session_factory()
    async with factory() as session:
        definitions = (
            await session.scalars(select(NpcDefinitionRecord).where(NpcDefinitionRecord.is_active.is_(True)))
        ).all()
        active_definition_ids = {definition.id for definition in definitions}
        for definition in definitions:
            await _ensure_npc_state_in_session(session, definition)

        # ── 朋友圈种子 ──
        existing_post_ids = {
            record.id
            for record in (
                await session.scalars(select(NpcFeedPostRecord).where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID))
            ).all()
        }
        stale_posts = (
            await session.scalars(select(NpcFeedPostRecord).where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID))
        ).all()
        for record in stale_posts:
            if record.source == "seed" and record.npc_id not in active_definition_ids and (record.author_npc_id or record.npc_id) not in active_definition_ids:
                await session.delete(record)
        for offset, post in enumerate(_FEED_POST_SEEDS, start=1):
            if post["id"] in existing_post_ids:
                continue
            published_at = datetime.now(timezone.utc) - timedelta(hours=offset)
            session.add(
                NpcFeedPostRecord(
                    id=post["id"],
                    user_id=DEFAULT_USER_ID,
                    npc_id=post["npc_id"],
                    author_npc_id=post["author_npc_id"],
                    source="seed",
                    visibility="public",
                    emotion=post["emotion"],
                    content=post["content"],
                    content_type=post["content_type"],
                    teaser=post["teaser"],
                    asset_emoji=str(post.get("asset_emoji", "")),
                    asset_label=str(post.get("asset_label", "")),
                    asset_tone=str(post.get("asset_tone", "")),
                    image_url=str(post.get("image_url", "")),
                    image_prompt=str(post.get("image_prompt", "")),
                    unlock_npc_id=str(post.get("unlock_npc_id", "")),
                    reactions_json=[],
                    payload_json={},
                    published_at=published_at,
                    created_at=published_at,
                )
            )
        await session.commit()


async def ensure_runtime_state_for_npc(npc_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        definition = await session.scalar(
            select(NpcDefinitionRecord).where(
                NpcDefinitionRecord.id == npc_id,
                NpcDefinitionRecord.is_active.is_(True),
            )
        )
        if definition is None:
            raise NotFoundError("NPC not found.")
        await _ensure_npc_state_in_session(session, definition)
        await session.commit()



async def list_contacts() -> list[ContactSummary]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        relations = (
            await session.scalars(
                select(UserNpcRelationshipRecord)
                .where(
                    UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                    UserNpcRelationshipRecord.relationship_stage_code != "locked",
                )
                .order_by(UserNpcRelationshipRecord.updated_at.desc(), UserNpcRelationshipRecord.npc_id.asc())
            )
        ).all()
        npc_ids = [r.npc_id for r in relations]
        if not npc_ids:
            return []

        # Batch: all definitions in one query
        definitions_list = (
            await session.scalars(
                select(NpcDefinitionRecord).where(
                    NpcDefinitionRecord.id.in_(npc_ids),
                    NpcDefinitionRecord.is_active.is_(True),
                )
            )
        ).all()
        definitions_map = {d.id: d for d in definitions_list}

        # Batch: unread counts grouped by session_id
        unread_rows = (
            await session.execute(
                select(
                    ConversationMessage.session_id,
                    func.count(),
                )
                .where(
                    ConversationMessage.session_id.in_(npc_ids),
                    ConversationMessage.sender_type == "npc",
                    ConversationMessage.status == "unread",
                )
                .group_by(ConversationMessage.session_id)
            )
        ).all()
        unread_map: dict[str, int] = {row[0]: int(row[1]) for row in unread_rows}

        # Batch: last message per session via a window subquery

        last_msg_sub = (
            select(
                ConversationMessage.session_id,
                ConversationMessage.text,
                ConversationMessage.content_type,
                ConversationMessage.media_payload_json,
                func.row_number()
                .over(
                    partition_by=ConversationMessage.session_id,
                    order_by=[desc(ConversationMessage.created_at), desc(ConversationMessage.id)],
                )
                .label("rn"),
            )
            .where(ConversationMessage.session_id.in_(npc_ids))
            .subquery()
        )
        last_msg_rows = (
            await session.execute(
                select(last_msg_sub).where(last_msg_sub.c.rn == 1)
            )
        ).all()
        last_msg_map: dict[str, str] = {}
        for row in last_msg_rows:
            last_msg_map[row.session_id] = _format_last_message_preview(
                row.text, row.content_type, row.media_payload_json
            )

        contacts_with_order: list[tuple[int, ContactSummary]] = []
        for relation in relations:
            definition = definitions_map.get(relation.npc_id)
            if definition is None:
                continue
            display_order = int((definition.metadata_json or {}).get("display_order", 999))
            contacts_with_order.append(
                (
                    display_order,
                    ContactSummary(
                        id=definition.id,
                        name=definition.name,
                        role=definition.occupation,
                        mood="",
                        avatar_url=definition.avatar_url,
                        unread=unread_map.get(definition.id, 0),
                        relationship_label=relation.relationship_stage_label,
                        relationship_stage_code=relation.relationship_stage_code,
                        relationship_stage=relation.relationship_stage_label,
                        last_message=last_msg_map.get(definition.id, ""),
                        online_status=relation.last_visible_status,
                        response_hint=_contact_response_hint(definition),
                        trust=float(relation.trust or 0),
                        affinity=float(relation.affinity or 0),
                        tension=float(relation.tension or 0),
                        mystery=float(relation.mystery or 0),
                    ),
                )
            )
        return [c[1] for c in sorted(contacts_with_order, key=lambda x: x[0])]


async def get_contact(npc_id: str, *, allow_locked: bool = False) -> RuntimeContact:
    factory = db_core.get_session_factory()
    async with factory() as session:
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        if definition is None or not bool(definition.is_active):
            raise NotFoundError("NPC session not found.")
        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == npc_id,
            )
        )
        if relation is None or (relation.relationship_stage_code == "locked" and not allow_locked):
            raise NotFoundError("NPC session not found.")
        return RuntimeContact(
            id=definition.id,
            slug=definition.slug,
            version=int(definition.version or 1),
            name=definition.name,
            age=definition.age,
            gender=definition.gender,
            role=definition.occupation,
            role_label=definition.role_label,
            avatar_url=definition.avatar_url,
            starter_message=definition.starter_message or f"{definition.name} 像是一直在等一个更自然的开场。",
            image_tone=definition.image_tone,
            life_scene_tags=list(definition.life_scene_tags or []),
            photo_motifs=list(definition.photo_motifs or []),
            public_identity=definition.public_identity,
            background_story=definition.background_story,
            social_presence=definition.social_presence,
            visual_impression=definition.visual_impression,
            interaction_style=definition.interaction_style,
            caring_style=definition.caring_style,
            secret_profile=dict(definition.secret_profile_json or {}),
            true_motivation=definition.true_motivation,
            inner_conflict=definition.inner_conflict,
            core_tag_profile=dict(definition.core_tag_profile_json or {}),
            topic_profile=dict(definition.topic_profile_json or {}),
            availability_profile=dict(definition.availability_profile_json or {}),
            plotline_recommendations=list(definition.plotline_recommendations_json or []),
            past_key_events=list(definition.past_key_events_json or []),
            asset_profile=dict(definition.asset_profile_json or {}),
            metadata=dict(definition.metadata_json or {}),
            is_unlocked=(relation.relationship_stage_code != "locked"),
        )


async def build_session(
    npc_id: str,
    *,
    mark_read: bool = True,
    allow_locked: bool = False,
    topic_post_id: str = "",
    current_chat_text: str = "",
) -> ChatSessionResponse:
    factory = db_core.get_session_factory()
    async with factory() as session:
        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == npc_id,
            )
        )
        if relation is None or (relation.relationship_stage_code == "locked" and not allow_locked):
            raise NotFoundError("NPC session not found.")
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        memory = await session.scalar(
            select(UserNpcMemoryRecord).where(
                UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
                UserNpcMemoryRecord.npc_id == npc_id,
            )
        )
        if definition is None or not bool(definition.is_active) or memory is None:
            raise NotFoundError("NPC session not found.")
        if mark_read:
            await session.execute(
                update(ConversationMessage)
                .where(
                    ConversationMessage.session_id == npc_id,
                    ConversationMessage.sender_type == "npc",
                    ConversationMessage.status == "unread",
                )
                .values(status="read", read_at=datetime.now(timezone.utc))
            )
            await session.commit()

        messages = (
            await session.scalars(
                select(ConversationMessage)
                .where(ConversationMessage.session_id == npc_id)
                .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
            )
        ).all()
        claimed_message_ids: set[str] = set()
        if messages:
            red_packet_claims = (
                await session.scalars(
                    select(RedPacketClaimRecord)
                    .where(
                        RedPacketClaimRecord.message_id.in_([m.id for m in messages]),
                        RedPacketClaimRecord.status == "claimed",
                    )
                )
            ).all()
            claimed_message_ids = {c.message_id for c in red_packet_claims}
        message_models = [_message_to_schema(item, datetime.now(timezone.utc), claimed_message_ids) for item in messages]
        visible_signals, social_topic_cards = await _visible_signals_for_session(
            session,
            npc_id,
            topic_post_id=topic_post_id,
            current_chat_text=current_chat_text,
        )
        known_people = await _known_people_for_session(session, npc_id)
        secret_state = await _secret_state_for_session(session, npc_id, relation)
        tool_capabilities = await _tool_capabilities_for_session(session, npc_id, relation)
        contact = ContactSummary(
            id=definition.id,
            name=definition.name,
            role=definition.occupation,
            mood="",
            avatar_url=definition.avatar_url,
            unread=await _unread_count(session, npc_id),
            relationship_label=relation.relationship_stage_label,
            relationship_stage_code=relation.relationship_stage_code,
            relationship_stage=relation.relationship_stage_label,
            last_message=await _last_message_preview(session, npc_id),
            online_status=relation.last_visible_status,
            response_hint=_contact_response_hint(definition),
            trust=float(relation.trust or 0),
            affinity=float(relation.affinity or 0),
            tension=float(relation.tension or 0),
            mystery=float(relation.mystery or 0),
        )
        user_profile_data = await get_or_create_user_profile(DEFAULT_USER_ID)
        from app.services.social_trace_service import get_moment_activity_hint

        moment_activity_hint = await get_moment_activity_hint(npc_id)
        return ChatSessionResponse(
            contact=contact,
            current_time=_format_current_time(datetime.now()),
            messages=message_models,
            relationship=RelationshipSnapshot(
                stage_code=relation.relationship_stage_code,
                stage_label=relation.relationship_stage_label,
                trust=float(relation.trust or 0),
                affinity=float(relation.affinity or 0),
                tension=float(relation.tension or 0),
                mystery=float(relation.mystery or 0),
                summary=relation.relationship_summary,
                last_breakpoint_summary=relation.last_breakpoint_summary,
                last_breakpoint_at=_iso_or_empty(relation.last_breakpoint_at),
                last_visible_status=relation.last_visible_status,
            ),
            memory=MemorySnapshot(
                summary=memory.memory_summary or (list(memory.memory_entries_json or [])[-1] if list(memory.memory_entries_json or []) else ""),
                ta_perception=memory.ta_perception,
                memory_entries=list(memory.memory_entries_json or ([memory.memory_summary] if memory.memory_summary else [])),
                refresh_source_turn=memory.refresh_source_turn,
                updated_at=_display_datetime(memory.updated_at),
            ),
            secret_state=secret_state,
            visible_signals=visible_signals,
            social_topic_cards=social_topic_cards,
            moment_activity_hint=moment_activity_hint,
            known_people=known_people,
            tool_capabilities=tool_capabilities,
            user_profile=UserProfileSnapshot(
                nickname=user_profile_data.get("nickname", ""),
                gender=user_profile_data.get("gender", ""),
                red_packet_balance=user_profile_data.get("red_packet_balance", 888888.0),
            ),
        )


async def append_user_message(npc_id: str, text: str) -> None:
    await _append_message(npc_id=npc_id, sender="user", content_type="text", text=text, payload={}, visible_to_npc=True)


async def append_user_image_message(
    npc_id: str,
    *,
    caption: str,
    payload: dict[str, Any],
) -> ChatMessage:
    return await _append_message(
        npc_id=npc_id,
        sender="user",
        content_type="image",
        text=caption,
        payload=payload,
        visible_to_npc=True,
    )


async def append_user_red_packet_message_with_session(
    session,
    *,
    npc_id: str,
    amount: float,
    blessing: str,
):
    return await _append_message_with_session(
        session,
        npc_id=npc_id,
        sender="user",
        content_type="red_packet",
        text=blessing,
        payload={"amount": amount, "blessing": blessing},
        visible_to_npc=True,
    )


async def append_npc_message(
    npc_id: str,
    *,
    content_type: str,
    text: str,
    payload: dict[str, Any],
    state_changes: Optional[StateChangeSnapshot] = None,
    count_as_unread: bool = True,
    visible_to_npc: bool = True,
    delivery_status: str | None = None,
) -> ChatMessage:
    return await _append_message(
        npc_id=npc_id,
        sender="npc",
        content_type=content_type,
        text=text,
        payload=payload,
        visible_to_npc=visible_to_npc,
        state_changes=state_changes,
        count_as_unread=count_as_unread,
        delivery_status=delivery_status,
    )


async def acknowledge_npc_messages(npc_id: str, message_ids: Iterable[str]) -> int:
    ids = [message_id.strip() for message_id in message_ids if message_id and message_id.strip()]
    if not ids:
        return 0
    factory = db_core.get_session_factory()
    async with factory() as session:
        result = await session.execute(
            update(ConversationMessage)
            .where(
                ConversationMessage.session_id == npc_id,
                ConversationMessage.sender_type == "npc",
                ConversationMessage.id.in_(ids),
                ConversationMessage.visible_to_npc.is_(False),
            )
            .values(
                visible_to_npc=True,
                status="unread",
            )
        )
        await session.commit()
        return int(result.rowcount or 0)


async def append_system_message(npc_id: str, text: str) -> None:
    await _append_message(npc_id=npc_id, sender="system", content_type="system_signal", text=text, payload={}, visible_to_npc=False)


async def update_relationship_after_turn(npc_id: str, user_text: str, npc_text: str) -> StateChangeSnapshot:
    factory = db_core.get_session_factory()
    async with factory() as session:
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == npc_id,
            )
        )
        memory = await session.scalar(
            select(UserNpcMemoryRecord).where(
                UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
                UserNpcMemoryRecord.npc_id == npc_id,
            )
        )
        if definition is None or relation is None or memory is None:
            raise NotFoundError("NPC session not found.")
        messages = (
            await session.scalars(
                select(ConversationMessage)
                .where(ConversationMessage.session_id == npc_id, ConversationMessage.visible_to_npc.is_(True))
                .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
                .limit(12)
            )
        ).all()
        secrets = await list_npc_secret_layers(npc_id)
        judgement = await _judge_relationship_progression(
            definition=definition,
            relation=relation,
            memory=memory,
            messages=messages,
            user_text=user_text,
            npc_text=npc_text,
            available_secret_ids=[secret["id"] for secret in secrets],
        )
        relation.relationship_stage_code = str(judgement.get("stage_code", relation.relationship_stage_code or "early"))
        relation.relationship_stage_label = str(judgement.get("stage_label", relation.relationship_stage_label or "还在建立联系"))
        relation.relationship_summary = str(judgement.get("relationship_summary", relation.relationship_summary))
        relation.last_breakpoint_summary = str(judgement.get("last_breakpoint_summary", relation.last_breakpoint_summary or ""))
        relation.last_breakpoint_at = datetime.now(timezone.utc)
        relation.last_visible_status = str(judgement.get("last_visible_status", relation.last_visible_status or "刚回过你"))
        await _apply_secret_unlocks(session, relation, judgement.get("unlock_secret_ids", []))
        await session.commit()
        return StateChangeSnapshot(summary=relation.relationship_summary or "关系摘要已更新。")


async def refresh_memory(npc_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == npc_id,
            )
        )
        memory = await session.scalar(
            select(UserNpcMemoryRecord).where(
                UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
                UserNpcMemoryRecord.npc_id == npc_id,
            )
        )
        if definition is None or relation is None or memory is None:
            return
        messages = (
            await session.scalars(
                select(ConversationMessage)
                .where(ConversationMessage.session_id == npc_id)
                .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
            )
        ).all()
        user_turn_count = sum(1 for item in messages if item.sender_type == "user")
        if not should_refresh_memory(user_turn_count, memory.refresh_source_turn):
            return
        memory_messages = _messages_after_user_turn(messages, memory.refresh_source_turn)
        reflection = await llm_adapter.agenerate_memory_reflection(
            contact_name=definition.name,
            relationship_stage=relation.relationship_stage_label,
            state={},
            messages=[{"sender": item.sender_type, "text": item.text} for item in memory_messages],
        )
        if reflection is None:
            logger.warning(
                "[MEMORY] [WARN] action=skip_refresh npc_id=%s reason=model_reflection_unavailable user_turn_count=%s refreshed_at=%s",
                npc_id,
                user_turn_count,
                memory.refresh_source_turn,
            )
            return
        draft = build_memory_draft(
            contact_name=definition.name,
            relationship_stage=relation.relationship_stage_label,
            state={},
            messages=[{"sender": item.sender_type, "text": item.text} for item in memory_messages],
            user_turn_count=user_turn_count,
            existing_memory_entries=list(memory.memory_entries_json or []),
            reflection=reflection,
        )
        memory.memory_summary = draft.summary
        memory.ta_perception = draft.ta_perception
        memory.memory_entries_json = list(draft.memory_entries)
        memory.refresh_source_turn = draft.refreshed_at_user_turn
        await session.commit()


def _messages_after_user_turn(messages: list[ConversationMessage], refreshed_at_user_turn: int) -> list[ConversationMessage]:
    user_turn_index = 0
    selected: list[ConversationMessage] = []
    include_current_message = refreshed_at_user_turn <= 0
    for message in messages:
        if message.sender_type == "user":
            user_turn_index += 1
            include_current_message = user_turn_index > refreshed_at_user_turn
        if include_current_message:
            selected.append(message)
    return selected


async def list_channel_posts() -> list[ChannelPostResponse]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        records = (
            await session.scalars(
                select(NpcFeedPostRecord)
                .where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID)
                .order_by(NpcFeedPostRecord.published_at.desc(), NpcFeedPostRecord.id.desc())
            )
        ).all()
        if not records:
            return []

        # Prefetch: all author definitions in one query
        author_ids = {
            r.author_npc_id or r.npc_id
            for r in records
            if not is_user_post(r)
        }
        authors = (
            await session.scalars(
                select(NpcDefinitionRecord).where(NpcDefinitionRecord.id.in_(author_ids))
            )
        ).all()
        author_map = {a.id: a for a in authors}

        # Prefetch: all unlock relations in one query
        unlock_ids = {r.unlock_npc_id for r in records if r.unlock_npc_id}
        relation_map: dict[str, UserNpcRelationshipRecord] = {}
        if unlock_ids:
            unlock_relations = (
                await session.scalars(
                    select(UserNpcRelationshipRecord).where(
                        UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                        UserNpcRelationshipRecord.npc_id.in_(unlock_ids),
                    )
                )
            ).all()
            relation_map = {r.npc_id: r for r in unlock_relations}

        profile = await get_or_create_user_profile(DEFAULT_USER_ID)
        user_nickname = str(profile.get("nickname", "") or "")

        return [
            _channel_post_to_response_batch(record, author_map, relation_map, user_nickname=user_nickname)
            for record in records
        ]


async def react_to_channel_post(post_id: str, emoji: str) -> ChannelPostResponse:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID, NpcFeedPostRecord.id == post_id)
        )
        if record is None:
            raise NotFoundError("Channel post not found.")
        reactions = list(record.reactions_json or [])
        for item in reactions:
            if str(item.get("emoji", "")).strip() == emoji:
                item["count"] = int(item.get("count", 0)) + 1
                break
        else:
            reactions.append({"emoji": emoji, "count": 1})
        record.reactions_json = reactions
        await session.commit()
        return await _channel_post_to_response(session, record)


async def greet_from_channel_post(post_id: str) -> ChannelGreetResponse:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID, NpcFeedPostRecord.id == post_id)
        )
        if record is None:
            raise NotFoundError("Channel post not found.")
        if not greet_allowed(record):
            raise ConflictError("用户动态不支持打招呼")
        target_id = record.unlock_npc_id or record.author_npc_id or record.npc_id
        unlocked_now = await _unlock_contact(session, target_id)
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == target_id))
        if definition is None:
            raise NotFoundError("NPC not found.")
        if unlocked_now:
            starter_message = definition.starter_message or f"{definition.name} 像是一直在等一个更自然的开场。"
            await _append_message_with_session(
                session,
                npc_id=target_id,
                sender="npc",
                content_type="text",
                text=starter_message,
                payload={},
                visible_to_npc=True,
                count_as_unread=True,
            )
            await session.commit()
        session_response = await build_session(target_id, mark_read=False)
        post_response = await _channel_post_to_response(session, record)
        return ChannelGreetResponse(
            post=post_response,
            contact=session_response.contact,
            unlocked_now=unlocked_now,
            redirect_to=f"/chat/{target_id}",
            welcome_message=definition.starter_message,
        )


async def claim_referral_unlock(source_npc_id: str) -> tuple[ContactSummary, bool, str]:
    rule = _REFERRAL_RULES.get(source_npc_id)
    if rule is None:
        raise NotFoundError("Referral is not available.")
    factory = db_core.get_session_factory()
    async with factory() as session:
        source = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == source_npc_id,
            )
        )
        if source is None or source.trust < float(rule["min_trust"]):
            raise NotFoundError("Referral is not available.")
        target_id = str(rule["target_npc_id"])
        unlocked_now = await _unlock_contact(session, target_id)
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == target_id))
        if definition is None:
            raise NotFoundError("NPC not found.")
        starter_message = definition.starter_message
        if unlocked_now:
            await _append_message_with_session(
                session,
                npc_id=source_npc_id,
                sender="system",
                content_type="system_signal",
                text=f"关系推进：{definition.name} 已经出现在你的联系人列表里。",
                payload={},
                visible_to_npc=False,
                count_as_unread=False,
            )
            await _append_message_with_session(
                session,
                npc_id=target_id,
                sender="npc",
                content_type="text",
                text=starter_message,
                payload={},
                visible_to_npc=True,
                count_as_unread=True,
            )
            await session.commit()
        target_session = await build_session(target_id, mark_read=False)
        return target_session.contact, unlocked_now, starter_message


async def unlock_contact(npc_id: str) -> tuple[ContactSummary, bool, str]:
    factory = db_core.get_session_factory()
    async with factory() as session:
        unlocked_now = await _unlock_contact(session, npc_id)
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        if definition is None:
            raise NotFoundError("NPC not found.")
        starter_message = definition.starter_message.strip()
        if unlocked_now:
            await _append_message_with_session(
                session,
                npc_id=npc_id,
                sender="npc",
                content_type="text",
                text=starter_message,
                payload={},
                visible_to_npc=True,
                count_as_unread=True,
            )
            await session.commit()
        target_session = await build_session(npc_id, mark_read=False)
        return target_session.contact, unlocked_now, starter_message


async def _append_message(
    *,
    npc_id: str,
    sender: str,
    content_type: str,
    text: str,
    payload: dict[str, Any],
    visible_to_npc: bool,
    state_changes: Optional[StateChangeSnapshot] = None,
    count_as_unread: bool = False,
    delivery_status: str | None = None,
) -> ChatMessage:
    factory = db_core.get_session_factory()
    async with factory() as session:
        message = await _append_message_with_session(
            session,
            npc_id=npc_id,
            sender=sender,
            content_type=content_type,
            text=text,
            payload=payload,
            visible_to_npc=visible_to_npc,
            state_changes=state_changes,
            count_as_unread=count_as_unread,
            delivery_status=delivery_status,
        )
        await session.commit()
        return _message_to_schema(message, datetime.now(timezone.utc))


async def _append_message_with_session(
    session,
    *,
    npc_id: str,
    sender: str,
    content_type: str,
    text: str,
    payload: dict[str, Any],
    visible_to_npc: bool,
    state_changes: Optional[StateChangeSnapshot] = None,
    count_as_unread: bool = False,
    delivery_status: str | None = None,
):
    message = ConversationMessage(
        id=f"{npc_id}:{sender}:{uuid4().hex[:12]}",
        user_id=DEFAULT_USER_ID,
        npc_id=npc_id,
        session_id=npc_id,
        sender_type=sender,
        content_type=content_type,
        text=text,
        media_payload_json=dict(payload),
        visible_to_npc=visible_to_npc,
        status=delivery_status or ("unread" if sender == "npc" and count_as_unread else "sent"),
        metadata_json={
            **dict(payload),
            **({"state_changes": state_changes.model_dump(mode="python")} if state_changes else {}),
        },
    )
    session.add(message)
    await session.flush()
    if content_type == "red_packet":
        claim = RedPacketClaimRecord(
            id=f"rp:{message.id}",
            message_id=message.id,
            sender_type=sender,
            amount=float(payload.get("amount", 0)),
            blessing=str(payload.get("blessing", "")),
            status="unclaimed",
        )
        session.add(claim)
        await session.flush()
    return message


async def _unread_count(session, npc_id: str) -> int:
    result = await session.scalar(
        select(func.count())
        .select_from(ConversationMessage)
        .where(
            ConversationMessage.session_id == npc_id,
            ConversationMessage.sender_type == "npc",
            ConversationMessage.status == "unread",
        )
    )
    return int(result or 0)


async def _last_message_preview(session, npc_id: str) -> str:
    record = await session.scalar(
        select(ConversationMessage)
        .where(ConversationMessage.session_id == npc_id)
        .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
    )
    if record is None:
        return ""
    return _format_last_message_preview(record.text, record.content_type, record.media_payload_json)


def _format_last_message_preview(text: str, content_type: str, media_payload: Any = None) -> str:
    """Format a last-message preview from raw column values (works for both ORM and batch rows)."""
    if content_type == "image":
        label = str((media_payload or {}).get("asset_label", "图片消息")) if isinstance(media_payload, dict) else "图片消息"
        return f"[图片] {label}"
    if content_type == "sticker":
        return "[贴纸]"
    if content_type == "red_packet":
        return "[红包]"
    if content_type == "contact_card":
        return "[名片]"
    if content_type == "shared_post":
        return "[分享动态]"
    return text or ""


async def _visible_signals_for_session(
    session,
    npc_id: str,
    *,
    topic_post_id: str = "",
    current_chat_text: str = "",
) -> tuple[list[VisibleSignalSnapshot], str]:
    from app.services.social_memory_service import build_visible_signals

    return await build_visible_signals(session), ""


async def _known_people_for_session(session, npc_id: str) -> list[KnownPersonSnapshot]:
    edges = await list_npc_social_edges(npc_id)
    people: list[KnownPersonSnapshot] = []
    for edge in edges[:4]:
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == edge["target_npc_id"]))
        people.append(
            KnownPersonSnapshot(
                npc_id=edge["target_npc_id"],
                name=definition.name if definition else edge["target_npc_id"],
                relationship_type=edge["relationship_type"],
                public_summary=edge["public_summary"],
                private_bias=edge["private_bias"],
            )
        )
    return people


async def _secret_state_for_session(
    session,
    npc_id: str,
    relation: UserNpcRelationshipRecord,
) -> SecretStateSnapshot:
    secrets = await list_npc_secret_layers(npc_id)
    unlocked = set(_string_list(relation.unlocked_secret_ids_json))
    active_hints: list[str] = []
    revealed_secrets: list[str] = []
    for secret in secrets:
        if secret["id"] in unlocked:
            revealed_secrets.append(secret["full_secret"])
        elif not active_hints:
            active_hints.append(secret["shadow_hint"])
    return SecretStateSnapshot(active_hints=active_hints, revealed_secrets=revealed_secrets)


async def _tool_capabilities_for_session(
    session,
    npc_id: str,
    relation: UserNpcRelationshipRecord,
) -> list[ToolCapability]:
    record = await session.scalar(
        select(NpcFeedPostRecord)
        .where(NpcFeedPostRecord.user_id == DEFAULT_USER_ID, NpcFeedPostRecord.author_npc_id == npc_id)
        .order_by(NpcFeedPostRecord.published_at.desc())
    )
    capabilities = [
        ToolCapability(name="generate_chat_image", label="发图片"),
        ToolCapability(name="send_sticker", label="发表情包"),
        ToolCapability(name="send_red_packet", label="发红包"),
        ToolCapability(name="share_contact_card", label="发名片"),
        ToolCapability(name="schedule_moment_task", label="安排朋友圈"),
    ]
    if record is not None:
        capabilities.append(ToolCapability(name="share_post", label="分享动态"))
    referral_rule = _REFERRAL_RULES.get(npc_id)
    if referral_rule and relation.trust >= float(referral_rule["min_trust"]):
        target = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == str(referral_rule["target_npc_id"]),
            )
        )
        if target is not None and target.relationship_stage_code == "locked":
            capabilities.append(ToolCapability(name="unlock_referral_contact", label=str(referral_rule["claim_label"])))
    return capabilities


async def _channel_post_to_response(session, record: NpcFeedPostRecord) -> ChannelPostResponse:
    profile = await get_or_create_user_profile(DEFAULT_USER_ID)
    user_nickname = str(profile.get("nickname", "") or "")
    target_relation = None
    author: NpcDefinitionRecord | None = None
    if record.unlock_npc_id:
        target_relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == record.unlock_npc_id,
            )
        )
    if not is_user_post(record):
        author = await session.scalar(
            select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == (record.author_npc_id or record.npc_id))
        )

    payload = record.payload_json or {}
    image_urls = list(payload.get("image_urls", [])) if isinstance(payload.get("image_urls"), list) else []
    if not image_urls and record.image_url:
        image_urls = [record.image_url]

    author_name, author_avatar_url = resolve_author_display(
        record, author=author, user_nickname=user_nickname
    )
    unlock_npc_id, is_contact_unlocked, greet_label = resolve_greet_fields(record, target_relation)

    now = datetime.now(timezone.utc)
    time_label = _relative_time_label(record.published_at, now)
    return ChannelPostResponse(
        id=record.id,
        author=author_name,
        author_npc_id=record.author_npc_id or record.npc_id,
        author_avatar_url=author_avatar_url,
        emotion=record.emotion,
        time=time_label,
        created_at=_iso_or_empty(record.published_at),
        time_context=format_time_context(record.published_at, display_time=time_label, now=now),
        content=record.content,
        content_type=record.content_type,
        asset_emoji=record.asset_emoji,
        asset_label=record.asset_label,
        asset_tone=record.asset_tone,
        image_url=record.image_url,
        image_urls=image_urls,
        image_prompt=record.image_prompt,
        location_hint=str(payload.get("location_hint", "")),
        event_summary=str(payload.get("event_summary", "")),
        teaser=record.teaser,
        reactions=[
            ChannelReaction(emoji=str(item.get("emoji", "")), count=int(item.get("count", 0)))
            for item in (record.reactions_json or [])
            if str(item.get("emoji", "")).strip()
        ],
        comments=_parse_comments_from_payload(payload),
        unlock_npc_id=unlock_npc_id,
        is_contact_unlocked=is_contact_unlocked,
        greet_label=greet_label,
    )


def _channel_post_to_response_batch(
    record: NpcFeedPostRecord,
    author_map: dict[str, NpcDefinitionRecord],
    relation_map: dict[str, UserNpcRelationshipRecord],
    *,
    user_nickname: str = "",
) -> ChannelPostResponse:
    """Convert a feed post record using prefetched author/relation maps (no per-row queries)."""
    target_relation = relation_map.get(record.unlock_npc_id) if record.unlock_npc_id else None
    author = None if is_user_post(record) else author_map.get(record.author_npc_id or record.npc_id)

    payload = record.payload_json or {}
    image_urls = list(payload.get("image_urls", [])) if isinstance(payload.get("image_urls"), list) else []
    if not image_urls and record.image_url:
        image_urls = [record.image_url]

    author_name, author_avatar_url = resolve_author_display(
        record, author=author, user_nickname=user_nickname
    )
    unlock_npc_id, is_contact_unlocked, greet_label = resolve_greet_fields(record, target_relation)

    now = datetime.now(timezone.utc)
    time_label = _relative_time_label(record.published_at, now)
    return ChannelPostResponse(
        id=record.id,
        author=author_name,
        author_npc_id=record.author_npc_id or record.npc_id,
        author_avatar_url=author_avatar_url,
        emotion=record.emotion,
        time=time_label,
        created_at=_iso_or_empty(record.published_at),
        time_context=format_time_context(record.published_at, display_time=time_label, now=now),
        content=record.content,
        content_type=record.content_type,
        asset_emoji=record.asset_emoji,
        asset_label=record.asset_label,
        asset_tone=record.asset_tone,
        image_url=record.image_url,
        image_urls=image_urls,
        image_prompt=record.image_prompt,
        location_hint=str(payload.get("location_hint", "")),
        event_summary=str(payload.get("event_summary", "")),
        teaser=record.teaser,
        reactions=[
            ChannelReaction(emoji=str(item.get("emoji", "")), count=int(item.get("count", 0)))
            for item in (record.reactions_json or [])
            if str(item.get("emoji", "")).strip()
        ],
        comments=_parse_comments_from_payload(payload),
        unlock_npc_id=unlock_npc_id,
        is_contact_unlocked=is_contact_unlocked,
        greet_label=greet_label,
    )


async def _unlock_contact(session, npc_id: str) -> bool:
    relation = await session.scalar(
        select(UserNpcRelationshipRecord).where(
            UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
            UserNpcRelationshipRecord.npc_id == npc_id,
        )
    )
    if relation is None:
        raise NotFoundError("NPC not found.")
    if relation.relationship_stage_code != "locked":
        return False
    seed = _RELATIONSHIP_SEEDS.get(npc_id)
    if seed is None:
        relation.relationship_stage_code = "new_contact"
        relation.relationship_stage_label = "新联系人"
        relation.trust = 0.2
        relation.affinity = 0.2
        relation.tension = 0.2
        relation.mystery = 0.4
        relation.relationship_summary = "你们刚建立联系，彼此还在观察。"
    else:
        relation.relationship_stage_code = seed.stage_code.replace("locked", "new_contact")
        relation.relationship_stage_label = seed.stage_label.replace("未解锁联系人", "刚建立联系")
        relation.trust = max(seed.trust, 0.2)
        relation.affinity = max(seed.affinity, 0.18)
        relation.tension = max(seed.tension, 0.12)
        relation.mystery = max(seed.mystery, 0.35)
        relation.relationship_summary = seed.summary
        relation.last_visible_status = "刚上线"
    await session.flush()
    return True


async def _apply_secret_unlocks(
    session,
    relation: UserNpcRelationshipRecord,
    unlock_secret_ids: Iterable[Any],
) -> None:
    existing = _string_list(relation.unlocked_secret_ids_json)
    merged = list(existing)
    for item in unlock_secret_ids:
        secret_id = str(item).strip()
        if secret_id and secret_id not in merged:
            merged.append(secret_id)
    relation.unlocked_secret_ids_json = merged


def _message_to_schema(message: ConversationMessage, now: datetime, claimed_message_ids: set[str] | None = None) -> ChatMessage:
    payload = dict(message.media_payload_json or {})
    metadata = dict(message.metadata_json or {})
    state_changes = metadata.get("state_changes")
    if message.content_type == "red_packet":
        is_claimed = claimed_message_ids is not None and message.id in claimed_message_ids
        payload = {**payload, "red_packet_status": "claimed" if is_claimed else "unclaimed"}
    asset_label = str(payload.get("asset_label", ""))
    if message.content_type == "image" and not asset_label:
        asset_label = chat_image_asset_label(payload)
    return ChatMessage(
        id=message.id,
        sender=message.sender_type,  # type: ignore[arg-type]
        content_type=message.content_type,  # type: ignore[arg-type]
        text=message.text,
        time=_relative_time_label(message.created_at or now, now),
        created_at=_iso_or_empty(message.created_at),
        visible_to_npc=bool(message.visible_to_npc),
        payload=payload,
        asset_id=str(metadata.get("asset_id", payload.get("asset_id", ""))),
        asset_emoji=str(payload.get("asset_emoji", "")),
        asset_label=asset_label,
        asset_tone=str(payload.get("asset_tone", "")),
        image_url=build_message_image_url(message_id=message.id, payload=payload),
        image_prompt=str(payload.get("image_prompt", "")),
        delivery_status=message.status,
        read_at=_iso_or_empty(message.read_at),
        state_changes=StateChangeSnapshot(**dict(state_changes)) if isinstance(state_changes, dict) and state_changes else None,
    )


def _relative_time_label(when: datetime, now: datetime) -> str:
    local_when = when.astimezone()
    local_now = now.astimezone()
    diff = local_now - local_when
    seconds = max(0, int(diff.total_seconds()))
    if seconds < 60:
        return "刚刚"
    minutes = seconds // 60
    if minutes <= 30:
        return f"{minutes}分钟前"
    if local_when.date() == local_now.date():
        return f"今天 {local_when.strftime('%H:%M')}"
    if local_when.date() == (local_now.date() - timedelta(days=1)):
        return f"昨天 {local_when.strftime('%H:%M')}"
    return local_when.strftime("%m/%d %H:%M")


def _format_current_time(value: datetime) -> str:
    weekday = _WEEKDAY_LABELS[value.weekday()]
    return value.strftime(f"%Y/%m/%d {weekday} %H:%M")


def _display_datetime(value: Optional[datetime]) -> str:
    if value is None:
        return ""
    return value.astimezone().strftime("%m-%d %H:%M")


def _iso_or_empty(value: Optional[datetime]) -> str:
    return value.isoformat() if value else ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


async def _judge_relationship_progression(
    *,
    definition: NpcDefinitionRecord,
    relation: UserNpcRelationshipRecord,
    memory: UserNpcMemoryRecord,
    messages: list[ConversationMessage],
    user_text: str,
    npc_text: str,
    available_secret_ids: list[str],
) -> dict[str, Any]:
    payload = {
        "npc": {
            "id": definition.id,
            "name": definition.name,
            "role_label": definition.role_label,
            "public_identity": definition.public_identity,
            "interaction_style": definition.interaction_style,
            "caring_style": definition.caring_style,
            "core_tag_profile": dict(definition.core_tag_profile_json or {}),
        },
        "relationship": {
            "stage_code": relation.relationship_stage_code,
            "stage_label": relation.relationship_stage_label,
            "summary": relation.relationship_summary,
        },
        "memory": {
            "summary": memory.memory_summary,
            "ta_perception": memory.ta_perception,
            "memory_entries": list(memory.memory_entries_json or []),
        },
        "recent_visible_chat": [
            {
                "sender": message.sender_type,
                "content_type": message.content_type,
                "text": message.text,
                "time": _iso_or_empty(message.created_at),
            }
            for message in messages[-10:]
        ],
        "latest_turn": {
            "user_text": user_text,
            "npc_reply": npc_text,
        },
        "available_secret_ids": available_secret_ids,
        "already_unlocked_secret_ids": _string_list(relation.unlocked_secret_ids_json),
    }
    judgement = await llm_adapter.agenerate_structured_json(
        task_name="relationship_state_judge",
        system_prompt=RELATIONSHIP_STATE_JUDGE_PROMPT,
        user_payload=payload,
        max_output_tokens=320,
        temperature=0.3,
    )
    if not judgement:
        return {
            "stage_code": relation.relationship_stage_code,
            "stage_label": relation.relationship_stage_label,
            "relationship_summary": relation.relationship_summary,
            "last_breakpoint_summary": relation.last_breakpoint_summary or f"上一轮停在：{npc_text[:60]}".strip(),
            "last_visible_status": relation.last_visible_status or "刚回过你",
            "unlock_secret_ids": [],
        }
    allowed_secret_ids = {item for item in available_secret_ids if item}
    unlock_secret_ids = [
        str(item).strip()
        for item in judgement.get("unlock_secret_ids", [])
        if str(item).strip() in allowed_secret_ids
    ]
    return {
        "stage_code": str(judgement.get("stage_code", relation.relationship_stage_code or "early")),
        "stage_label": str(judgement.get("stage_label", relation.relationship_stage_label or "还在建立联系")),
        "relationship_summary": str(judgement.get("relationship_summary", relation.relationship_summary)),
        "last_breakpoint_summary": str(judgement.get("last_breakpoint_summary", relation.last_breakpoint_summary or "")),
        "last_visible_status": str(judgement.get("last_visible_status", relation.last_visible_status or "刚回过你")),
        "unlock_secret_ids": unlock_secret_ids,
    }


def _contact_response_hint(definition: NpcDefinitionRecord) -> str:
    tags = [
        str(item).strip()
        for item in (definition.core_tag_profile_json or {}).get("display_tags", [])
        if str(item).strip()
    ]
    joined = " ".join(tags)
    if "海风" in joined or "偏心" in joined or "日常" in joined:
        return "先顺着她分享的日常接，再把你真正的在意说出来。"
    if "旧地方" in joined or "低饱和" in joined or "沉默" in joined:
        return "别催他把话说满，先接住他少说的那层意思。"
    if "展览" in joined or "情绪雷达" in joined or "温柔" in joined:
        return "先聊她真正有共鸣的那句，再去碰她没说完的感受。"
    if "效率" in joined or "合作" in joined:
        return "先把重点讲具体，再把情绪补上，他会更愿意认真接。"
    if "咖啡" in joined or "知性" in joined or "筛选" in joined:
        return "别把她的温柔当成默认，认真接她给的留白。"
    if "公路" in joined or "海边男友感" in joined or "风景" in joined:
        return "先说你看见了哪段风景，再说你想不想跟他一起去。"
    if "故事" in joined or "问题" in joined or "看透感" in joined:
        return "别急着给答案，先认真接他问到你心里的那句。"
    if "前輩" in joined or "前辈" in joined or "压迫感" in joined:
        return "先把重点讲具体，再把情绪补上，他会更愿意认真接。"
    if "慢热" in joined or "克制" in joined:
        return "先顺着她没说满的那层意思接，别一上来追问到底。"
    if "护短" in joined or "嘴硬" in joined:
        return "先把真情绪说出来，他更容易从损话里认真接你。"
    if "舞台" in joined or "危险感" in joined:
        return "别空夸，先说你具体听懂了她哪一层。"
    if "清冷" in joined or "镜头" in joined:
        return "先说你看见了什么，再说你想靠近哪里。"
    return "先顺着她此刻在意的事说，再把问题讲具体。"


def _parse_comments_from_payload(payload: dict) -> list[ChannelComment]:
    raw = payload.get("comments", []) if isinstance(payload.get("comments"), list) else []
    result: list[ChannelComment] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        result.append(
            ChannelComment(
                id=str(item.get("id", "")),
                author=str(item.get("author", "")),
                author_npc_id=str(item.get("author_npc_id", "")),
                avatar_url=str(item.get("avatar_url", "")),
                content=str(item.get("content", "")),
                created_at=str(item.get("created_at", "")),
                is_reply=bool(item.get("is_reply", False)),
                reply_to_author=str(item.get("reply_to_author", "")),
            )
        )
    return result


async def add_comment_to_channel_post(
    post_id: str,
    content: str,
    *,
    reply_to_comment_id: str = "",
) -> ChannelPostResponse:
    """用户发表评论，并触发NPC用聊天模型生成回复。"""
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(
                NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                NpcFeedPostRecord.id == post_id,
            )
        )
        if record is None:
            raise NotFoundError("Channel post not found.")

        payload = dict(record.payload_json or {})
        comments: list[dict] = list(payload.get("comments", [])) if isinstance(payload.get("comments"), list) else []

        # 添加用户评论
        user_comment_id = f"uc_{uuid4().hex[:12]}"
        comments.append({
            "id": user_comment_id,
            "author": "我",
            "author_npc_id": "user",
            "avatar_url": "/images/avatar-me.jpg",
            "content": content.strip(),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "is_reply": bool(reply_to_comment_id),
            "reply_to_author": "",
        })

        # 更新payload
        payload["comments"] = comments
        record.payload_json = payload
        await session.commit()

        if not is_user_post(record):
            asyncio.create_task(
                _generate_npc_comment_reply(post_id, content.strip(), record.npc_id)
            )

        return await _channel_post_to_response(session, record)


async def _generate_npc_comment_reply(post_id: str, user_comment: str, npc_id: str) -> None:
    """用聊天模型生成NPC对朋友圈评论的回复，延迟后写入数据库。"""
    import asyncio
    import random

    # 模拟真实回复延迟（2-8秒）
    await asyncio.sleep(random.uniform(2, 8))

    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(
                NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                NpcFeedPostRecord.id == post_id,
            )
        )
        if record is None:
            return

        # 获取NPC信息
        definition = await session.scalar(select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == npc_id))
        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == npc_id,
            )
        )
        memory = await session.scalar(
            select(UserNpcMemoryRecord).where(
                UserNpcMemoryRecord.user_id == DEFAULT_USER_ID,
                UserNpcMemoryRecord.npc_id == npc_id,
            )
        )
        if definition is None or relation is None:
            return

        # 构建聊天模型prompt（走chat_provider，即对话模型）
        asset_profile = dict(definition.asset_profile_json or {})
        payload = dict(record.payload_json or {})
        event_summary = str(payload.get("event_summary", ""))

        system_prompt = MOMENTS_REPLY_PROMPT
        user_message = json.dumps({
            "npc": {
                "name": definition.name,
                "role": definition.occupation,
                "channel_style": str(asset_profile.get("channel_style", "")),
                "mood": str(asset_profile.get("mood", "")),
            },
            "post": {
                "content": record.content,
                "event_summary": event_summary,
            },
            "comment": {
                "author": "我",
                "content": user_comment,
            },
            "relationship": {
                "stage": relation.relationship_stage_label,
                "summary": relation.relationship_summary or "尚未建立深厚联系",
                "ta_perception": (memory.ta_perception if memory else "") or "初次接触，保持礼貌性社交距离",
            },
        }, ensure_ascii=False)

        try:
            result = await llm_adapter.agenerate_reply(
                system_prompt=system_prompt,
                history=[],
                user_message=user_message,
                npc_name=definition.name,
            )
            reply_text = result.text.strip()
            if not reply_text:
                return
        except Exception as exc:
            logger.warning("[MOMENTS] [WARN] npc_reply_failed | npc_id=%s | error=%s", npc_id, exc)
            return

        # 写入回复
        comments = list(payload.get("comments", [])) if isinstance(payload.get("comments"), list) else []
        comments.append({
            "id": f"nc_{uuid4().hex[:12]}",
            "author": definition.name,
            "author_npc_id": npc_id,
            "avatar_url": str(asset_profile.get("avatar_url", "")),
            "content": reply_text,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "is_reply": True,
            "reply_to_author": "我",
        })
        payload["comments"] = comments
        record.payload_json = payload
        await session.commit()

        logger.info(
            "[MOMENTS] [INFO] npc_replied | post_id=%s | npc_id=%s | reply_len=%s",
            post_id,
            npc_id,
            len(reply_text),
        )
