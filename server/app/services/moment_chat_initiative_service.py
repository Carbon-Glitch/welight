from __future__ import annotations

import asyncio
import logging
import random

from sqlalchemy import select

from app.core import db as db_core
from app.models import NpcDefinitionRecord, NpcFeedPostRecord, UserNpcRelationshipRecord
from app.schemas.social_memory import ChatInitiativeResult
from app.services.channel_post_mapper import is_user_post
from app.services.character_runtime import DEFAULT_USER_ID
from app.services.llm_adapter import llm_adapter
from app.services.prompt_loader import load_prompt
from app.services.scheduled_action_repository import schedule_proactive_action
from app.services.social_trace_service import record_moment_to_chat_trace
from app.services.structured_output import build_json_schema_response_format
from app.services.user_profile_service import get_or_create_user_profile

logger = logging.getLogger(__name__)

CHAT_INITIATIVE_PROMPT = load_prompt(
    "social/moment_chat_initiative_agent.txt",
    fallback="你是 ChatInitiativeJudge，只输出 JSON。",
)
CHAT_INITIATIVE_RESPONSE_FORMAT = build_json_schema_response_format(
    ChatInitiativeResult,
    name="moment_chat_initiative",
    require_all_properties=True,
)
NPC_MOMENT_CHAT_INITIATIVE_PROMPT = load_prompt(
    "social/npc_moment_chat_initiative.txt",
    fallback="你是 ChatInitiativeJudge（NPC视角），只输出 JSON。",
)
INITIATIVE_NPC_LIMIT = 5


async def schedule_user_post_chat_initiatives(post_id: str) -> None:
    try:
        await _schedule_user_post_chat_initiatives(post_id)
    except Exception as exc:
        logger.warning(
            "[SOCIAL] [WARN] action=user_post_initiative_failed | post_id=%s | error=%s",
            post_id,
            exc,
        )


def spawn_user_post_chat_initiatives(post_id: str) -> None:
    asyncio.create_task(schedule_user_post_chat_initiatives(post_id))


async def _schedule_user_post_chat_initiatives(post_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(
                NpcFeedPostRecord.user_id == DEFAULT_USER_ID,
                NpcFeedPostRecord.id == post_id,
            )
        )
        if record is None or not is_user_post(record):
            return

        relations = (
            await session.scalars(
                select(UserNpcRelationshipRecord)
                .where(
                    UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                    UserNpcRelationshipRecord.relationship_stage_code != "locked",
                )
                .order_by(
                    UserNpcRelationshipRecord.affinity.desc(),
                    UserNpcRelationshipRecord.trust.desc(),
                )
                .limit(INITIATIVE_NPC_LIMIT)
            )
        ).all()
        if not relations:
            return

        profile = await get_or_create_user_profile(DEFAULT_USER_ID)
        user_nickname = str(profile.get("nickname", "") or "我")
        post_payload = dict(record.payload_json or {})
        location_hint = str(post_payload.get("location_hint", "")).strip()

        scheduled = 0
        for relation in relations:
            definition = await session.scalar(
                select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == relation.npc_id)
            )
            if definition is None:
                continue
            decision = await _evaluate_chat_initiative(
                npc_id=relation.npc_id,
                npc_name=definition.name,
                user_nickname=user_nickname,
                post_content=record.content or "",
                location_hint=location_hint,
                relationship_stage=relation.relationship_stage_label,
                relationship_summary=relation.relationship_summary,
            )
            if not decision.should_open_chat:
                continue

            text = await _compose_initiative_message(
                npc_name=definition.name,
                npc_role=definition.occupation,
                opener_hint=decision.opener_hint,
                post_content=record.content or "",
                user_nickname=user_nickname,
            )
            if not text:
                continue

            delay_seconds = max(120, int(decision.delay_minutes) * 60 + random.randint(-30, 90))
            job = await schedule_proactive_action(
                relation.npc_id,
                text=text,
                delay_seconds=delay_seconds,
                trigger="moment_chat_initiative",
            )
            await record_moment_to_chat_trace(
                npc_id=relation.npc_id,
                post_id=post_id,
                proactive_job_id=str(job.get("id", "")),
            )
            scheduled += 1
            logger.info(
                "[SOCIAL] [INFO] action=user_post_initiative_scheduled | post_id=%s | npc_id=%s | delay_s=%s",
                post_id,
                relation.npc_id,
                delay_seconds,
            )

        logger.info(
            "[SOCIAL] [INFO] action=user_post_initiative_done | post_id=%s | scheduled=%s | candidates=%s",
            post_id,
            scheduled,
            len(relations),
        )


async def _evaluate_chat_initiative(
    *,
    npc_id: str,
    npc_name: str,
    user_nickname: str,
    post_content: str,
    location_hint: str,
    relationship_stage: str,
    relationship_summary: str,
) -> ChatInitiativeResult:
    payload = {
        "npc_id": npc_id,
        "npc_name": npc_name,
        "user_nickname": user_nickname,
        "post": {"content": post_content, "location_hint": location_hint},
        "relationship": {"stage": relationship_stage, "summary": relationship_summary},
    }
    result = await llm_adapter.agenerate_structured_json(
        task_name="moment_chat_initiative",
        system_prompt=CHAT_INITIATIVE_PROMPT,
        user_payload=payload,
        max_output_tokens=220,
        temperature=0.45,
        response_format=CHAT_INITIATIVE_RESPONSE_FORMAT,
    )
    if isinstance(result, dict):
        try:
            return ChatInitiativeResult.model_validate(result)
        except Exception:
            pass
    return ChatInitiativeResult(should_open_chat=False, reason="validate_failed")


async def _compose_initiative_message(
    *,
    npc_name: str,
    npc_role: str,
    opener_hint: str,
    post_content: str,
    user_nickname: str,
) -> str:
    hint = (opener_hint or "").strip()
    if hint and 8 <= len(hint) <= 80:
        return hint
    preview = (post_content or "").strip()[:40]
    if preview:
        return f"刚看到你那条动态，{preview}……想跟你多聊两句。"
    return f"{user_nickname or '你'}，刚刷到你的朋友圈了。"


async def schedule_npc_post_chat_initiatives(post_id: str) -> None:
    try:
        await _schedule_npc_post_chat_initiatives(post_id)
    except Exception as exc:
        logger.warning(
            "[SOCIAL] [WARN] action=npc_post_initiative_failed | post_id=%s | error=%s",
            post_id,
            exc,
        )


def spawn_npc_post_chat_initiative(post_id: str) -> None:
    asyncio.create_task(schedule_npc_post_chat_initiatives(post_id))


async def _schedule_npc_post_chat_initiatives(post_id: str) -> None:
    factory = db_core.get_session_factory()
    async with factory() as session:
        record = await session.scalar(
            select(NpcFeedPostRecord).where(
                NpcFeedPostRecord.id == post_id,
            )
        )
        if record is None or is_user_post(record) or not record.npc_id:
            return

        relation = await session.scalar(
            select(UserNpcRelationshipRecord).where(
                UserNpcRelationshipRecord.user_id == DEFAULT_USER_ID,
                UserNpcRelationshipRecord.npc_id == record.npc_id,
                UserNpcRelationshipRecord.relationship_stage_code != "locked",
            )
        )
        if relation is None:
            return

        definition = await session.scalar(
            select(NpcDefinitionRecord).where(NpcDefinitionRecord.id == record.npc_id)
        )
        if definition is None:
            return

        profile = await get_or_create_user_profile(DEFAULT_USER_ID)
        user_nickname = str(profile.get("nickname", "") or "我")

        decision = await _evaluate_npc_post_chat_initiative(
            definition=definition,
            relation=relation,
            record=record,
            user_nickname=user_nickname,
        )
        if not decision.should_open_chat:
            return

        text = (decision.opener_hint or "").strip()
        if not text:
            return

        delay_seconds = max(600, int(decision.delay_minutes) * 60 + random.randint(-60, 180))
        job = await schedule_proactive_action(
            relation.npc_id,
            text=text,
            delay_seconds=delay_seconds,
            trigger="npc_moment_chat_initiative",
        )
        await record_moment_to_chat_trace(
            npc_id=relation.npc_id,
            post_id=post_id,
            proactive_job_id=str(job.get("id", "")),
        )
        logger.info(
            "[SOCIAL] [INFO] action=npc_post_initiative_scheduled | post_id=%s | npc_id=%s | delay_s=%s | msg=%s",
            post_id,
            relation.npc_id,
            delay_seconds,
            text,
        )


async def _evaluate_npc_post_chat_initiative(
    *,
    definition: NpcDefinitionRecord,
    relation: UserNpcRelationshipRecord,
    record: NpcFeedPostRecord,
    user_nickname: str,
) -> ChatInitiativeResult:
    payload = {
        "npc": {
            "name": definition.name,
            "occupation": definition.occupation,
            "gender": getattr(definition, "gender", "") or "",
            "role_label": getattr(definition, "role_label", "") or "",
        },
        "post": {
            "moment_copy": record.content or "",
            "chat_hint": (record.payload_json or {}).get("interaction_hook", ""),
            "observable_details": (record.payload_json or {}).get("observable_details", []),
        },
        "relationship": {
            "stage": relation.relationship_stage_label,
            "ta_perception": getattr(relation, "ta_perception", "") or "",
            "summary": relation.relationship_summary or "",
        },
        "user_nickname": user_nickname,
    }
    result = await llm_adapter.agenerate_structured_json(
        task_name="npc_moment_chat_initiative",
        system_prompt=NPC_MOMENT_CHAT_INITIATIVE_PROMPT,
        user_payload=payload,
        max_output_tokens=250,
        temperature=0.55,
        response_format=CHAT_INITIATIVE_RESPONSE_FORMAT,
    )
    if isinstance(result, dict):
        try:
            return ChatInitiativeResult.model_validate(result)
        except Exception:
            pass
    return ChatInitiativeResult(should_open_chat=False, reason="validate_failed")
