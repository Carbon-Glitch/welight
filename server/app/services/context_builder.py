from __future__ import annotations

import json
from typing import Iterable

from app.schemas.chat import (
    ChatMessage,
    KnownPersonSnapshot,
    MemorySnapshot,
    ToolCapability,
    UserProfileSnapshot,
    VisibleSignalSnapshot,
)
from app.services.character_context_cache import character_context_cache
from app.services.character_runtime import RuntimeContact
from app.services.prompt_loader import load_prompt
from app.services.time_context import format_time_context


SINGLE_AGENT_CHAT_PROMPT = "chat/single_agent_chat.txt"
MALE_NEXT_STEP_PROMPT = "chat/男npc两性军师.txt"
FEMALE_NEXT_STEP_PROMPT = "chat/女npc两性军师.txt"
SAME_GENDER_NEXT_STEP_PROMPT = "chat/同性聊天军师.txt"
SINGLE_AGENT_MEMORY_ENTRY_LIMIT = 10
MOMENT_MEMORY_ENTRY_PREFIX = "[朋友圈记忆"


def build_character_system_prompt(
    *,
    contact: RuntimeContact,
    current_time: str,
    memory: MemorySnapshot,
    visible_signals: list[VisibleSignalSnapshot],
    known_people: list[KnownPersonSnapshot],
    recent_visible_messages: Iterable[ChatMessage],
    user_profile: UserProfileSnapshot | None = None,
    next_step_advice: str | None = "",
    social_topic_cards: str = "",
) -> str:
    stable_prefix = build_stable_character_prefix(contact)
    visible_signals_text = _format_visible_signals(visible_signals)
    memory_entries_text = _format_memory_entries(_relationship_memory_entries(memory.memory_entries))
    recent_chat = _format_recent_chat(recent_visible_messages)

    user_nickname = (user_profile.nickname or "还没告诉你") if user_profile else "还没告诉你"
    user_gender = (user_profile.gender or "未知") if user_profile else "未知"
    sections = [
        stable_prefix,
        "",
        "[聊天对象资料]",
        f"对方昵称：{user_nickname}",
        f"对方性别：{user_gender}",
        "",
        "[朋友圈/聊天短期记忆]",
        f"当前时间：{current_time}",
        "时间判断：每条消息和动态的时间都是真实上下文；几天前的话不要当作刚刚说的，除非对方明确续接。",
        "最近可见外部线索：",
        visible_signals_text,
        "最近聊天：",
        recent_chat,
        "",
        "[你眼中的用户]",
        memory.ta_perception or "还在继续观察。",
        "",
        "[你的记忆]",
        memory_entries_text,
    ]
    if next_step_advice is not None:
        sections.extend([
            "",
            "[下一步建议]",
            next_step_advice or "自然接住对方最新消息，保持像真人微信聊天的节奏。",
        ])
    return "\n".join(section for section in sections if section is not None).strip()


def build_single_agent_system_prompt(
    *,
    contact: RuntimeContact,
    current_time: str,
    memory: MemorySnapshot,
    visible_signals: list[VisibleSignalSnapshot],
    known_people: list[KnownPersonSnapshot],
    recent_visible_messages: Iterable[ChatMessage],
    user_profile: UserProfileSnapshot | None = None,
    tool_capabilities: list[ToolCapability] | None = None,
    social_topic_cards: str = "",
) -> str:
    base_prompt = load_prompt(
        SINGLE_AGENT_CHAT_PROMPT,
        fallback=_single_agent_prompt_fallback(),
    )
    strategy_prompt = _single_agent_strategy_prompt(contact, user_profile)
    sections = [
        "[你的完整角色卡]",
        f"你是{contact.name}，{contact.age}岁，{contact.gender or '性别未知'}，身份是{contact.role or '普通人'}，角色标签是{contact.role_label or '未定义'}。",
        f"公开身份：{contact.public_identity or '暂无'}",
        f"背景故事：{contact.background_story or '暂无'}",
        f"两性社交：{contact.social_presence or '暂无'}",
        f"视觉印象：{contact.visual_impression or '暂无'}",
        f"真实动机：{contact.true_motivation or '暂无'}",
        f"内在冲突：{contact.inner_conflict or '暂无'}",
        _format_optional_line("隐藏经历", _format_secret_profile_for_prompt(contact.secret_profile)),
        _format_optional_line("性格形成事件", _format_past_events_for_prompt(contact.past_key_events)),
        "",
        "[输出规范]",
        base_prompt,
        "",
        "[思维链方式]",
        "以下内容只作为你在心里判断本轮怎么回复的策略准则。不要输出分析过程，不要复述准则，不要说自己在参考军师。",
        strategy_prompt,
        "",
        "[聊天对象资料]",
        f"对方昵称：{(user_profile.nickname or '还没告诉你') if user_profile else '还没告诉你'}",
        f"对方性别：{(user_profile.gender or '未知') if user_profile else '未知'}",
        "",
        "[朋友圈/聊天短期记忆]",
        f"当前时间：{current_time}",
        "时间判断：每条消息和动态的时间都是真实上下文；几天前的话不要当作刚刚说的，除非对方明确续接。",
        "最近可见外部线索：",
        _format_visible_signals(visible_signals),
        "共同可见人物：",
        _format_known_people(known_people),
        "",
        "[你眼中的用户]",
        memory.ta_perception or "还在继续观察。",
        "",
        "[你的记忆]",
        _format_memory_entries(
            _relationship_memory_entries(memory.memory_entries)[-SINGLE_AGENT_MEMORY_ENTRY_LIMIT:],
            max_entries=SINGLE_AGENT_MEMORY_ENTRY_LIMIT,
        ),
    ]
    return "\n".join(section for section in sections if section is not None).strip()


def build_strategist_payload(
    *,
    contact: RuntimeContact,
    current_time: str,
    memory: MemorySnapshot,
    secret_layers: list[dict[str, object]],
    visible_signals: list[VisibleSignalSnapshot],
    known_people: list[KnownPersonSnapshot],
    recent_visible_messages: Iterable[ChatMessage],
    tool_capabilities: list[ToolCapability] | None = None,
    user_profile: UserProfileSnapshot | None = None,
    latest_chat_partner_message: str = "",
) -> dict[str, object]:
    user_nickname = (user_profile.nickname or "还没告诉你") if user_profile else "还没告诉你"
    user_gender = (user_profile.gender or "未知") if user_profile else "未知"
    return {
        "npc_full_card": {
            "id": contact.id,
            "name": contact.name,
            "age": contact.age,
            "gender": contact.gender,
            "role": contact.role,
            "role_label": contact.role_label,
            "public_identity": contact.public_identity,
            "background_story": contact.background_story,
            "social_presence": contact.social_presence,
            "visual_impression": contact.visual_impression,
            "interaction_style": contact.interaction_style,
            "caring_style": contact.caring_style,
            "secret_profile": contact.secret_profile,
            "true_motivation": contact.true_motivation,
            "inner_conflict": contact.inner_conflict,
            "secret_layers": [
                {
                    "dimension": str(secret.get("dimension", "")),
                    "shadow_hint": str(secret.get("shadow_hint", "")),
                    "full_secret": str(secret.get("full_secret", "")),
                }
                for secret in secret_layers
            ],
            "core_tag_profile": contact.core_tag_profile,
            "topic_profile": contact.topic_profile,
            "availability_profile": contact.availability_profile,
            "plotline_recommendations": contact.plotline_recommendations,
            "past_key_events": contact.past_key_events,
            "visibility_boundary": contact.visibility_boundary,
            "asset_profile": contact.asset_profile,
            "metadata": contact.metadata,
        },
        "chat_partner_profile": {
            "nickname": user_nickname,
            "gender": user_gender,
        },
        "social_and_short_memory": {
            "current_time": current_time,
            "time_rule": "每条消息和动态的时间都是真实上下文；几天前的话不要当作刚刚说的，除非对方明确续接。",
            "visible_signals": [
                {"source": signal.source, "time": signal.time_label, "summary": signal.summary}
                for signal in visible_signals[:6]
            ],
            "known_people": [
                {
                    "name": person.name,
                    "relationship_type": person.relationship_type,
                    "public_summary": person.public_summary,
                    "private_bias": person.private_bias,
                }
                for person in known_people[:6]
            ],
            "recent_visible_chat": [
                {
                    "sender": message.sender,
                    "content_type": message.content_type,
                    "text": message.text if message.content_type == "text" else _non_text_message_label(message),
                    "time": format_time_context(message.created_at, display_time=message.time),
                }
                for message in list(recent_visible_messages)[-16:]
                if message.visible_to_npc and message.sender != "system"
            ],
        },
        "tools_list": [
            {
                "name": tool.name,
                "enabled": tool.enabled,
                "label": tool.label,
            }
            for tool in (tool_capabilities or [])
        ],
        "relationship_memory": {
            "perception_of_user": memory.ta_perception,
            "latest_memory_summary": _relationship_memory_summary(memory.summary),
            "memory_entries": list(_relationship_memory_entries(memory.memory_entries)[-SINGLE_AGENT_MEMORY_ENTRY_LIMIT:]),
        },
        "latest_chat_partner_message": latest_chat_partner_message,
    }


def build_strategist_context_text(
    *,
    contact: RuntimeContact,
    current_time: str,
    memory: MemorySnapshot,
    secret_layers: list[dict[str, object]],
    visible_signals: list[VisibleSignalSnapshot],
    known_people: list[KnownPersonSnapshot],
    recent_visible_messages: Iterable[ChatMessage],
    tool_capabilities: list[ToolCapability] | None = None,
    user_profile: UserProfileSnapshot | None = None,
    latest_chat_partner_message: str = "",
) -> str:
    user_nickname = (user_profile.nickname or "还没告诉你") if user_profile else "还没告诉你"
    user_gender = (user_profile.gender or "未知") if user_profile else "未知"
    display_tags = _string_list(contact.core_tag_profile.get("display_tags"))
    personality_tags = _string_list(contact.core_tag_profile.get("personality_tags"))
    desire_tags = _string_list(contact.core_tag_profile.get("desire_tags"))
    relationship_tags = _string_list(contact.core_tag_profile.get("relationship_tags"))
    voice_tags = _string_list(contact.core_tag_profile.get("voice_tags"))
    key_tags = _dedupe_preserve_order(display_tags + personality_tags + desire_tags + relationship_tags)
    sections = [
        "[你的完整角色卡]",
        f"你是{contact.name}，{contact.age}岁，{contact.gender or '性别未知'}，身份是{contact.role or '普通人'}，角色标签是{contact.role_label or '未定义'}。",
        f"公开身份：{contact.public_identity or '暂无'}",
        f"背景故事：{contact.background_story or '暂无'}",
        f"两性社交：{contact.social_presence or '暂无'}",
        f"视觉印象：{contact.visual_impression or '暂无'}",
        f"互动方式：{contact.interaction_style or '暂无'}",
        f"照顾方式：{contact.caring_style or '暂无'}",
        f"真实动机：{contact.true_motivation or '暂无'}",
        f"内在冲突：{contact.inner_conflict or '暂无'}",
        f"关键标签：{' / '.join(key_tags[:10])}" if key_tags else "关键标签：暂无",
        f"说话气口：{' / '.join(voice_tags[:6])}" if voice_tags else None,
        _format_optional_line("隐藏经历", _format_secret_profile_for_prompt(contact.secret_profile)),
        f"话题画像：{_format_mapping_summary(contact.topic_profile)}",
        f"可用时间画像：{_format_mapping_summary(contact.availability_profile)}",
        f"剧情建议：{_format_sequence_summary(contact.plotline_recommendations)}",
        _format_optional_line("性格形成事件", _format_past_events_for_prompt(contact.past_key_events)),
        f"素材设定：{_format_asset_summary(contact)}",
        f"补充元数据：{_format_metadata_summary(contact)}",
        "",
        "[聊天对象资料]",
        f"对方昵称：{user_nickname}",
        f"对方性别：{user_gender}",
        "",
        "[当前局势与短期记忆]",
        f"当前时间：{current_time}",
        "时间判断：每条消息和动态的时间都是真实上下文；几天前的话不要当作刚刚说的，除非对方明确续接。",
        "最近可见外部线索：",
        _format_visible_signals(visible_signals),
        "共同可见人物：",
        _format_known_people(known_people),
        "最近可见聊天：",
        _format_recent_chat(recent_visible_messages),
        "",
        "[用户眼中的TA]",
        memory.ta_perception or "还在继续观察。",
        "",
        "[TA的记忆]",
        _format_memory_entries(_relationship_memory_entries(memory.memory_entries)[-SINGLE_AGENT_MEMORY_ENTRY_LIMIT:], max_entries=SINGLE_AGENT_MEMORY_ENTRY_LIMIT),
        "",
        "[隐藏层与推进边界]",
        _format_secret_layers(secret_layers),
        "",
        "[可用动作]",
        _format_tool_list(tool_capabilities or []),
    ]
    latest_message = latest_chat_partner_message.strip()
    if latest_message and not _recent_chat_already_contains_last_message(recent_visible_messages, latest_message):
        sections.extend(["", "[聊天对象刚刚说的话]", latest_message])
    return "\n".join(section for section in sections if section is not None).strip()


def build_history_messages(messages: Iterable[ChatMessage], *, max_turns: int = 12) -> list[dict[str, str]]:
    history: list[dict[str, str]] = []
    for message in list(messages)[-max_turns:]:
        if message.sender == "system":
            continue
        if message.content_type not in {"text", "image", "sticker", "red_packet", "contact_card", "shared_post"}:
            continue
        role = "user" if message.sender == "user" else "assistant"
        if message.content_type == "text":
            content = message.text
        else:
            content = _non_text_message_label(message)
        history.append({"role": role, "content": content})
    return history


def build_stable_character_prefix(contact: RuntimeContact) -> str:
    cache_key = f"{contact.id}:v{contact.version}"
    return character_context_cache.get_or_set(cache_key, lambda: _render_compact_character_prefix(contact))


def _single_agent_strategy_prompt(contact: RuntimeContact, user_profile: UserProfileSnapshot | None) -> str:
    npc_gender = _normalize_gender(contact.gender)
    user_gender = _normalize_gender(user_profile.gender if user_profile else "")
    if not npc_gender or not user_gender:
        return _single_agent_strategy_prompt_fallback()
    if npc_gender == user_gender:
        return load_prompt(SAME_GENDER_NEXT_STEP_PROMPT, fallback=_single_agent_strategy_prompt_fallback())
    if npc_gender == "女":
        return load_prompt(FEMALE_NEXT_STEP_PROMPT, fallback=_single_agent_strategy_prompt_fallback())
    return load_prompt(MALE_NEXT_STEP_PROMPT, fallback=_single_agent_strategy_prompt_fallback())


def _normalize_gender(value: object) -> str:
    """性别归一化，按长度降序匹配防止误判。

    单字符 'f'/'m' 仅在 text 完全等于该值时才匹配，
    避免 "staff" 匹配到 "f"、"team" 匹配到 "m" 的假阳性。
    """
    text = str(value or "").strip().lower()
    if not text:
        return ""
    # 长字符串优先匹配（子串检查）
    _female_tokens = ("女性", "女生", "女孩", "女人", "female", "woman", "girl")
    _male_tokens = ("男性", "男生", "男人", "male", "man", "boy")
    if any(token in text for token in _female_tokens):
        return "女"
    if any(token in text for token in _male_tokens):
        return "男"
    # 单字符仅精确匹配
    if text in ("女", "f"):
        return "女"
    if text in ("男", "m"):
        return "男"
    return ""


def _single_agent_strategy_prompt_fallback() -> str:
    return (
        "先判断对方这一轮真正需要什么，再决定回复节奏、气泡数量和是否使用非文本动作。"
        "优先保持角色真实感和微信聊天节奏；默认文字回复，图片、贴纸、红包、分享动态等动作只在非常自然时使用。"
    )


def _render_compact_character_prefix(contact: RuntimeContact) -> str:
    display_tags = _string_list(contact.core_tag_profile.get("display_tags"))
    personality_tags = _string_list(contact.core_tag_profile.get("personality_tags"))
    sections = [
        "[角色定义]",
        f"你是{contact.name}，{contact.role or '一个普通人'}",
        f"给你的印象标签：{' / '.join(display_tags[:4])}" if display_tags else None,
        f"性格底色：{' / '.join(personality_tags[:4])}" if personality_tags else None,
        f"公开气质：{contact.public_identity}" if contact.public_identity else None,
        f"底层背景：{contact.background_story}" if contact.background_story else None,
        f"两性社交：{contact.social_presence}" if contact.social_presence else None,
        _format_optional_line("隐藏经历", _format_secret_profile_for_prompt(contact.secret_profile)),
        _format_optional_line("性格形成事件", _format_past_events_for_prompt(contact.past_key_events, max_items=1)),
    ]
    return "\n".join(section for section in sections if section is not None).strip()


def _single_agent_prompt_fallback() -> str:
    return (
        "你是 NPC 本体，只能通过当前上下文说话，不要提及系统、策略层或军师。"
        "你需要同时做角色扮演、局面判断、工具选择和回复编排。"
        "必须严格输出 JSON 计划，messages 是按发送顺序排列的最终微信气泡。"
        "不要直接输出普通文本或把 JSON 发给聊天对象。"
        "不要输出多余解释，不要泄露秘密，不要显式谈论规则。"
    )


def _format_visible_signals(signals: list[VisibleSignalSnapshot]) -> str:
    if not signals:
        return "- 暂时没有明显的新外部线索。"
    return "\n".join(f"- {signal.source} {signal.time_label}：{signal.summary}" for signal in signals[:4])


def _format_known_people(people: list[KnownPersonSnapshot]) -> str:
    if not people:
        return "- 暂时没有需要特别提起的人。"
    return "\n".join(
        f"- {person.name}：{person.relationship_type or '认识的人'}；公开印象：{person.public_summary or '暂无'}；私下偏见：{person.private_bias or '暂无'}"
        for person in people[:4]
    )


def _format_recent_chat(messages: Iterable[ChatMessage], *, max_messages: int = 12) -> str:
    rows: list[str] = []
    for message in list(messages)[-max_messages:]:
        if not message.visible_to_npc:
            continue
        if message.content_type not in {"text", "image", "sticker", "red_packet", "contact_card", "shared_post"}:
            continue
        contact_label = "聊天对象" if message.sender == "user" else "你"
        if message.sender == "system":
            continue
        if message.content_type == "text":
            content = message.text
        else:
            content = _non_text_message_label(message)
        time_context = format_time_context(message.created_at, display_time=message.time)
        rows.append(f"- {time_context} {contact_label}：{content}")
    return "\n".join(rows) if rows else "- 暂时没有可见聊天。"


def _format_memory_entries(entries: Iterable[str], *, max_entries: int = 5) -> str:
    values = [item.strip() for item in entries if item and item.strip()]
    if not values:
        return "- 暂无"
    return "\n".join(f"{index + 1}. {item}" for index, item in enumerate(values[-max_entries:]))


def _relationship_memory_entries(entries: Iterable[str]) -> list[str]:
    return [
        item.strip()
        for item in entries
        if item and item.strip() and not item.strip().startswith(MOMENT_MEMORY_ENTRY_PREFIX)
    ]


def _relationship_memory_summary(summary: str) -> str:
    value = summary.strip()
    if value.startswith(MOMENT_MEMORY_ENTRY_PREFIX):
        return ""
    return value


def _format_asset_summary(contact: RuntimeContact) -> str:
    if not isinstance(contact.asset_profile, dict) or not contact.asset_profile:
        return "暂无"
    items: list[str] = []
    starter = str(contact.asset_profile.get("starter_message", "")).strip()
    if starter:
        items.append(f"开场语：{starter}")
    life_scene_tags = _string_list(contact.asset_profile.get("life_scene_tags"))
    photo_motifs = _string_list(contact.asset_profile.get("photo_motifs"))
    image_tone = str(contact.asset_profile.get("image_tone", "")).strip()
    avatar_url = str(contact.asset_profile.get("avatar_url", "")).strip()
    if life_scene_tags:
        items.append(f"生活场景：{' / '.join(life_scene_tags[:6])}")
    if photo_motifs:
        items.append(f"画面母题：{' / '.join(photo_motifs[:6])}")
    if image_tone:
        items.append(f"画面气质：{image_tone}")
    if avatar_url:
        items.append(f"头像：{avatar_url}")
    return "；".join(items) if items else "暂无"


def _format_metadata_summary(contact: RuntimeContact) -> str:
    if not isinstance(contact.metadata, dict) or not contact.metadata:
        return "暂无"
    skip_keys = {"tagline", "definition_source", "display_order"}
    items: list[str] = []
    tagline = str(contact.metadata.get("tagline", "")).strip()
    if tagline and tagline not in {contact.public_identity, contact.background_story, contact.role_label}:
        items.append(f"附加钩子：{tagline}")
    city = str(contact.metadata.get("city", "")).strip()
    if city:
        items.append(f"城市：{city}")
    for key, value in contact.metadata.items():
        if key in {"city", "tagline"} | skip_keys:
            continue
        rendered = _format_scalar_summary(value)
        if rendered:
            items.append(f"{key}：{rendered}")
    return "；".join(items) if items else "暂无"


def _recent_chat_already_contains_last_message(messages: Iterable[ChatMessage], latest_chat_partner_message: str) -> bool:
    latest = latest_chat_partner_message.strip()
    if not latest:
        return False
    for message in reversed(list(messages)[-16:]):
        if not message.visible_to_npc:
            continue
        if message.sender != "user" or message.content_type != "text":
            continue
        return message.text.strip() == latest
    return False


def _dedupe_preserve_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw_value in values:
        value = raw_value.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def _format_scalar_summary(value: object) -> str:
    if isinstance(value, dict):
        return _format_mapping_summary(value, max_items=4)
    if isinstance(value, list):
        return _format_sequence_summary(value, max_items=4)
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, bool)):
        return str(value)
    if value is None:
        return ""
    return json.dumps(value, ensure_ascii=False)


def _format_secret_layers(secret_layers: list[dict[str, object]]) -> str:
    if not secret_layers:
        return "- 暂无"
    rows: list[str] = []
    for index, secret in enumerate(secret_layers[:4], start=1):
        dimension = str(secret.get("dimension", "")).strip() or f"维度{index}"
        shadow_hint = str(secret.get("shadow_hint", "")).strip() or "暂无表层线索"
        full_secret = str(secret.get("full_secret", "")).strip() or "暂无完整秘密"
        rows.append(f"{index}. {dimension}：表层线索：{shadow_hint}；完整秘密：{full_secret}")
    return "\n".join(rows)


def _format_tool_list(tool_capabilities: list[ToolCapability]) -> str:
    if not tool_capabilities:
        return "- 暂无"
    rows: list[str] = []
    for tool in tool_capabilities:
        row = f"- {tool.label or tool.name}（name={tool.name}，{'可用' if tool.enabled else '不可用'}）"
        if tool.name == "schedule_moment_task":
            row += "：只作为后台朋友圈任务能力存在；聊天回复里不要直接调用，极简 `class=moment` 触发器会交给后台补全。"
        rows.append(row)
    return "\n".join(rows)


def _format_optional_line(label: str, value: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    return f"{label}：{value}"


def _format_secret_profile_for_prompt(value: object) -> str:
    if isinstance(value, dict):
        for key in ("secret_event", "private_event", "core_secret"):
            rendered = _format_scalar_summary(value.get(key))
            if rendered:
                return rendered
    return _format_scalar_summary(value)


def _format_past_events_for_prompt(value: object, *, max_items: int = 2) -> str:
    if not isinstance(value, list) or not value:
        return ""
    items: list[str] = []
    for item in value[:max_items]:
        if isinstance(item, dict):
            title = str(item.get("title", "")).strip()
            when = str(item.get("when", "")).strip()
            summary = _format_scalar_summary(item.get("summary"))
            impact = _format_scalar_summary(item.get("impact"))
            pieces: list[str] = []
            if title and when:
                pieces.append(f"{title}（{when}）")
            elif title:
                pieces.append(title)
            elif when:
                pieces.append(when)
            if summary:
                pieces.append(summary)
            if impact:
                pieces.append(f"影响：{impact}")
            rendered = "；".join(pieces)
        else:
            rendered = _format_scalar_summary(item)
        if rendered:
            items.append(rendered)
    return " / ".join(items)


def _format_mapping_summary(value: object, *, max_items: int = 6) -> str:
    if not isinstance(value, dict) or not value:
        return "暂无"
    items: list[str] = []
    for index, (key, raw_value) in enumerate(value.items()):
        if index >= max_items:
            items.append("其余略")
            break
        rendered = _format_scalar_summary(raw_value)
        if rendered:
            items.append(f"{key}：{rendered}")
    return "；".join(items) if items else "暂无"


def _format_sequence_summary(value: object, *, max_items: int = 6) -> str:
    if not isinstance(value, list) or not value:
        return "暂无"
    items: list[str] = []
    for item in value[:max_items]:
        rendered = _format_scalar_summary(item)
        if rendered:
            items.append(rendered)
    return " / ".join(items) if items else "暂无"


def _non_text_message_label(message: ChatMessage) -> str:
    if message.content_type == "image":
        details = message.text.strip() or message.asset_label or "图片消息"
        return f"[图片] {details}"
    if message.content_type == "sticker":
        return f"[贴纸] {message.payload.get('sticker_name', message.asset_label or '表情包')}"
    if message.content_type == "red_packet":
        return f"[红包] {message.payload.get('blessing', '发来一个红包')}"
    if message.content_type == "contact_card":
        return f"[名片] {message.payload.get('contact_name', '分享了一张名片')}"
    if message.content_type == "shared_post":
        return f"[分享动态] {message.payload.get('title', message.asset_label or '分享了一条动态')}"
    return message.text or "[非文本消息]"


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]
