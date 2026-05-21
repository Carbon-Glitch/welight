from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from random import Random
from typing import Any, Iterable, Mapping

from app.services.image_pipeline_service import generate_and_store_image
from app.services.prompt_loader import load_prompt


@dataclass(frozen=True)
class PersonaArchetype:
    key: str
    role_pool: tuple[str, ...]
    mood_pool: tuple[str, ...]
    city_pool: tuple[str, ...]
    vibe_pool: tuple[str, ...]
    like_pool: tuple[str, ...]
    dislike_pool: tuple[str, ...]
    allergy_pool: tuple[str, ...]
    hobby_pool: tuple[str, ...]
    expertise_pool: tuple[str, ...]
    unfamiliar_pool: tuple[str, ...]
    preferred_style_pool: tuple[str, ...]
    scene_pool: tuple[str, ...]
    photo_pool: tuple[str, ...]
    starter_templates: tuple[str, ...]
    active_hours: tuple[int, int]
    image_tone: str
    avatar_style_pool: tuple[str, ...]
    response_hints: dict[str, str] = field(default_factory=dict)
    fallback_scenes: tuple[str, ...] = ()
    fallback_photo_motifs: tuple[str, ...] = ()
    fallback_tone: str = "moody"


def _load_archetypes() -> dict[str, PersonaArchetype]:
    import json as _json
    from pathlib import Path
    data_path = Path(__file__).resolve().parents[2] / "app" / "data" / "npc_archetypes.json"
    try:
        with data_path.open("r", encoding="utf-8") as file:
            raw = _json.load(file)
    except (OSError, _json.JSONDecodeError):
        raw = {}

    result: dict[str, PersonaArchetype] = {}
    for key, item in raw.items():
        result[key] = PersonaArchetype(
            key=str(item.get("key", key)),
            role_pool=tuple(item.get("role_pool", [])),
            mood_pool=tuple(item.get("mood_pool", [])),
            city_pool=tuple(item.get("city_pool", [])),
            vibe_pool=tuple(item.get("vibe_pool", [])),
            like_pool=tuple(item.get("like_pool", [])),
            dislike_pool=tuple(item.get("dislike_pool", [])),
            allergy_pool=tuple(item.get("allergy_pool", [])),
            hobby_pool=tuple(item.get("hobby_pool", [])),
            expertise_pool=tuple(item.get("expertise_pool", [])),
            unfamiliar_pool=tuple(item.get("unfamiliar_pool", [])),
            preferred_style_pool=tuple(item.get("preferred_style_pool", [])),
            scene_pool=tuple(item.get("scene_pool", [])),
            photo_pool=tuple(item.get("photo_pool", [])),
            starter_templates=tuple(item.get("starter_templates", [])),
            active_hours=tuple(item.get("active_hours", [10, 23])),
            image_tone=str(item.get("image_tone", "moody")),
            avatar_style_pool=tuple(item.get("avatar_style_pool", [])),
            response_hints=dict(item.get("response_hints", {})),
            fallback_scenes=tuple(item.get("fallback_scenes", [])),
            fallback_photo_motifs=tuple(item.get("fallback_photo_motifs", [])),
            fallback_tone=str(item.get("fallback_tone", "moody")),
        )
    return result


ARCHETYPES: dict[str, PersonaArchetype] = _load_archetypes()

GENERATED_NPC_SPECS: tuple[tuple[str, int, str], ...] = (
    ("npcgen_11", 11, "city_observer"),
    ("npcgen_23", 23, "night_shift"),
    ("npcgen_37", 37, "office_wanderer"),
)

SURNAMES = ("许", "沈", "宋", "温", "何", "顾", "梁", "季", "岑", "周")
GIVEN_NAMES = ("知遥", "砚秋", "青禾", "照野", "予安", "闻溪", "栖迟", "允墨", "时雨", "晚宁")

_THOUGHT_FRAGMENTS_RAW = load_prompt(
    "channel/thought_fragments.txt",
    fallback=(
        "那句没说出口的话\n"
        "白天压着没处理的反应\n"
        "一个人回家以后才冒出来的情绪\n"
        "其实早就该承认的疲惫\n"
    ),
)
THOUGHT_FRAGMENTS = tuple(line.strip() for line in _THOUGHT_FRAGMENTS_RAW.splitlines() if line.strip())


_GENERATED_SYSTEM_PROMPT_TEMPLATE = load_prompt(
    "npc/generated_system_prompt_template.txt",
    fallback=(
        "你是{name}，{city}的{role}。你的整体气质是：{vibe}。"
        "你喜欢的话题包括：{likes}；"
        "你明显不喜欢：{dislikes}。"
        "你会像真人一样发生活动态，也会根据对方是否踩中舒服区来决定回复温度。"
    ),
)


def _build_generated_system_prompt(
    *,
    name: str,
    city: str,
    role: str,
    vibe: str,
    likes: list[str],
    dislikes: list[str],
    inner_conflict: str = "",
    interaction_style: str = "",
    caring_style: str = "",
) -> str:
    return _GENERATED_SYSTEM_PROMPT_TEMPLATE.format(
        name=name,
        city=city,
        role=role,
        vibe=vibe,
        likes="、".join(likes[:3]),
        dislikes="、".join(dislikes[:2]),
        inner_conflict=inner_conflict or "暂无补充。",
        interaction_style=interaction_style or "保持像真人微信聊天的语气和节奏。",
        caring_style=caring_style or "暂无补充。",
    )


def build_generated_npc_payloads() -> list[dict[str, Any]]:
    return [build_generated_npc_payload(seed=seed, npc_id=npc_id, archetype_key=archetype_key) for npc_id, seed, archetype_key in GENERATED_NPC_SPECS]


def build_generated_npc_payload(
    *,
    seed: int,
    npc_id: str,
    archetype_key: str | None = None,
) -> dict[str, Any]:
    rng = Random(seed)
    archetype = ARCHETYPES[archetype_key or rng.choice(tuple(ARCHETYPES.keys()))]
    name = f"{rng.choice(SURNAMES)}{rng.choice(GIVEN_NAMES)}"
    role = rng.choice(archetype.role_pool)
    mood = rng.choice(archetype.mood_pool)
    city = rng.choice(archetype.city_pool)
    vibe = rng.choice(archetype.vibe_pool)
    likes = _sample_many(rng, archetype.like_pool, 4)
    dislikes = _sample_many(rng, archetype.dislike_pool, 3)
    allergies = _sample_many(rng, archetype.allergy_pool, 3)
    hobbies = _sample_many(rng, archetype.hobby_pool, 3)
    expertise_domains = _sample_many(rng, archetype.expertise_pool, 3)
    unfamiliar_domains = _sample_many(rng, archetype.unfamiliar_pool, 3)
    preferred_style = rng.choice(archetype.preferred_style_pool)
    starter_message = rng.choice(archetype.starter_templates)
    trust = round(rng.uniform(0.14, 0.28), 3)

    return {
        "id": npc_id,
        "name": name,
        "role": role,
        "mood": mood,
        "avatar_url": "",
        "unread": 0,
        "relationship_stage": "Stage 1",
        "last_message": "",
        "online_status": "刚出现",
        "response_hint": _response_hint_for(preferred_style, role),
        "trust": round(trust, 2),
        "likes": likes,
        "dislikes": dislikes,
        "allergies": allergies,
        "hobbies": hobbies,
        "expertise_domains": expertise_domains,
        "unfamiliar_domains": unfamiliar_domains,
        "preferred_style": preferred_style,
        "system_prompt": _build_generated_system_prompt(name=name, city=city, role=role, vibe=vibe, likes=likes, dislikes=dislikes),
        "starter_message": starter_message,
        "state": {
            "trust": trust,
            "value": round(rng.uniform(0.22, 0.44), 3),
            "availability": round(rng.uniform(0.16, 0.36), 3),
            "dopamine": round(rng.uniform(0.24, 0.46), 3),
            "cortisol": round(rng.uniform(0.28, 0.48), 3),
            "oxytocin": round(rng.uniform(0.12, 0.24), 3),
            "serotonin": round(rng.uniform(0.32, 0.54), 3),
            "fear_of_loss": round(rng.uniform(0.06, 0.16), 3),
        },
        "channel_active_hours": archetype.active_hours,
        "channel_style": vibe,
        "life_scene_tags": _sample_many(rng, archetype.scene_pool, 3),
        "photo_motifs": _sample_many(rng, archetype.photo_pool, 3),
        "image_tone": archetype.image_tone,
        "avatar_style": rng.choice(archetype.avatar_style_pool),
        "avatar_prompt": "",
        "archetype_key": archetype.key,
    }


def build_dynamic_channel_post_payloads(
    contacts: Iterable[Mapping[str, Any]],
    *,
    unlocked_contact_ids: set[str],
    slot_key: str,
    max_posts: int = 3,
) -> list[dict[str, Any]]:
    contact_list = list(contacts)
    now = datetime.now(timezone.utc)
    candidates: list[tuple[float, Mapping[str, Any]]] = []

    for contact in contact_list:
        contact_rng = Random(f"{slot_key}:{contact['id']}")
        score = _post_score(contact, contact_rng, now, unlocked_contact_ids)
        if contact_rng.random() <= min(0.92, score):
            candidates.append((score + contact_rng.random() * 0.2, contact))

    if not candidates:
        if not contact_list:
            return []
        fallback = max(
            contact_list,
            key=lambda item: _post_score(item, Random(f"fallback:{slot_key}:{item['id']}"), now, unlocked_contact_ids),
        )
        candidates.append((1.0, fallback))

    selected = [item for _, item in sorted(candidates, key=lambda row: row[0], reverse=True)[:max_posts]]
    payloads = [_build_single_post_payload(contact, slot_key, unlocked_contact_ids) for contact in selected]
    return sorted(payloads, key=lambda item: item["created_at"], reverse=True)


def channel_slot_key(now: datetime | None = None, *, slot_minutes: int = 45) -> str:
    current = now or datetime.now(timezone.utc)
    slot = current.minute // slot_minutes
    return f"{current:%Y%m%d%H}:{slot}"


def _build_single_post_payload(contact: Mapping[str, Any], slot_key: str, unlocked_contact_ids: set[str]) -> dict[str, Any]:
    rng = Random(f"post:{slot_key}:{contact['id']}")
    life_scenes = list(contact.get("life_scene_tags") or _fallback_scenes(str(contact.get("role", ""))))
    photo_motifs = list(contact.get("photo_motifs") or _fallback_photo_motifs(str(contact.get("role", ""))))
    scene = rng.choice(life_scenes)
    photo = rng.choice(photo_motifs)
    now = datetime.now(timezone.utc)
    created_at = now - timedelta(minutes=rng.randint(2, 36))
    image_tone = str(contact.get("image_tone") or _fallback_tone(str(contact.get("mood", ""))))
    include_image = rng.random() < 0.48
    content = _build_post_copy(
        contact_name=str(contact.get("name", "")),
        role=str(contact.get("role", "")),
        scene=scene,
        thought=rng.choice(THOUGHT_FRAGMENTS),
        band=_time_band(created_at.hour),
        rng=rng,
    )

    is_unlocked = str(contact["id"]) in unlocked_contact_ids
    unlock_npc_id = None if is_unlocked else str(contact["id"])

    payload = {
        "id": f"agent-{slot_key.replace(':', '-')}-{contact['id']}",
        "author_npc_id": contact["id"],
        "emotion": contact.get("mood", "🙂"),
        "time_label": _time_label(created_at),
        "created_at": created_at,
        "content": content,
        "teaser": _teaser_for(str(contact.get("response_hint", "")), str(contact.get("preferred_style", ""))),
        "reactions": [
            {"emoji": rng.choice(("🫶", "👀", "🖤", "🔥", "☕", "🎧", "📷")), "count": rng.randint(1, 9)},
            {"emoji": rng.choice(("🥲", "🫂", "🌙", "👍", "💭")), "count": rng.randint(1, 6)},
        ],
        "greet_label": "去私聊" if is_unlocked else "打个招呼，认识一下",
        "unlock_npc_id": unlock_npc_id,
        "content_type": "image" if include_image else "text",
        "asset_emoji": _image_visual_emoji(contact, photo) if include_image else "",
        "asset_label": _image_label_for(scene, photo) if include_image else "",
        "asset_tone": image_tone if include_image else "",
        "image_url": "",
        "image_prompt": "",
    }
    if include_image:
        _attach_generated_channel_image(
            payload=payload,
            contact=contact,
            scene=scene,
            photo=photo,
            content=content,
            tone=image_tone,
            created_at=created_at,
        )
    return payload


def _attach_generated_channel_image(
    *,
    payload: dict[str, Any],
    contact: Mapping[str, Any],
    scene: str,
    photo: str,
    content: str,
    tone: str,
    created_at: datetime,
) -> None:
    prompt = _build_channel_image_prompt(
        contact=contact,
        scene=scene,
        photo=photo,
        content=content,
        tone=tone,
        created_at=created_at,
    )
    payload["image_prompt"] = prompt

    try:
        result = generate_and_store_image(prompt=prompt, key_prefix=f"channel-images/{contact['id']}")
    except RuntimeError:
        return

    image_url = str(result.get("image_url", "")).strip()
    if image_url:
        payload["image_url"] = image_url
    revised_prompt = str(result.get("image_prompt", "")).strip()
    if revised_prompt:
        payload["image_prompt"] = revised_prompt


_CHANNEL_IMAGE_PROMPT_TEMPLATE = load_prompt(
    "image/channel_image_prompt.txt",
    fallback=(
        "Generate a realistic smartphone photo for a social feed post by an adult named {name}, who works as {role}. "
        "The scene should feel {tone}, intimate, believable, and naturally lived-in. "
        "Time of day: {band}. Main place or situation: {scene_hint}. "
        "Visual focus: {photo_hint}. Personal interests tied to the scene: {likes}. "
        "Additional visual motifs: {motifs}. "
        "The emotional context of the post is: {content_hint}. "
        "The result should look like a genuine朋友圈/Instagram-style life snapshot taken on a phone, "
        "with natural lighting, slight imperfection, no collage, no multiple panels, no UI, no subtitles, no visible text, and no watermark. "
        "Keep it safe for work and clearly depict only adults."
    ),
)


def _build_channel_image_prompt(
    *,
    contact: Mapping[str, Any],
    scene: str,
    photo: str,
    content: str,
    tone: str,
    created_at: datetime,
) -> str:
    name = str(contact.get("name", ""))
    role = str(contact.get("role", ""))
    likes = "、".join(list(contact.get("likes") or [])[:3]) or "生活细节"
    motifs = "、".join(list(contact.get("photo_motifs") or [])[:3]) or photo
    band = _time_band(created_at.hour)
    scene_hint = scene.strip() or "真实生活片段"
    photo_hint = photo.strip() or "手机随手拍"
    content_hint = " ".join(content.split())[:180] or "a personal moment from daily life"

    return _CHANNEL_IMAGE_PROMPT_TEMPLATE.format(
        name=name,
        role=role,
        tone=tone,
        band=band,
        scene_hint=scene_hint,
        photo_hint=photo_hint,
        likes=likes,
        motifs=motifs,
        content_hint=content_hint,
    )


_POST_COPY_TEMPLATES_RAW = load_prompt(
    "channel/post_copy_templates.txt",
    fallback=(
        "[MORNING]\n"
        "早上经过{scene}的时候，突然觉得一天的状态往往在第一眼就已经露出来了。\n"
        "{scene}这种时刻很神奇，明明只是开始，但{thought}已经先浮上来了。\n\n"
        "[AFTERNOON]\n"
        "下午卡在{scene}里太久，人会开始分不清是空气闷，还是自己先闷了。\n"
        "在{scene}待了一会儿，才发现真正消耗人的往往不是事，是那种一直没说破的拧巴。\n\n"
        "[EVENING]\n"
        "{scene}结束以后，脑子反而比白天更吵。最难消化的通常不是事，是{thought}。\n"
        "今天作为{role}最累的瞬间，不是在忙，而是在{scene}以后还得把表情收好。\n\n"
        "[NIGHT]\n"
        "夜里路过{scene}的时候，会误以为自己已经想明白了，其实只是风比较会骗人。\n"
        "{contact_name} 现在这个点还醒着，多半不是因为精神，是{thought}还没安静下来。\n"
    ),
)


def _parse_post_copy_templates(raw: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    current_key: str | None = None
    lines: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if current_key is not None and lines:
                result[current_key] = [ln.strip() for ln in lines if ln.strip()]
            current_key = stripped[1:-1]
            lines = []
        elif current_key is not None:
            lines.append(line)
    if current_key is not None and lines:
        result[current_key] = [ln.strip() for ln in lines if ln.strip()]
    return result


_POST_COPY_TEMPLATES = _parse_post_copy_templates(_POST_COPY_TEMPLATES_RAW)


def _build_post_copy(
    *,
    contact_name: str,
    role: str,
    scene: str,
    thought: str,
    band: str,
    rng: Random,
) -> str:
    pool = _POST_COPY_TEMPLATES.get(band.upper(), [])
    if not pool:
        pool = _POST_COPY_TEMPLATES.get("NIGHT", [])
    template = rng.choice(pool) if pool else "{contact_name} 发了一条新动态。"
    return template.format(contact_name=contact_name, role=role, scene=scene, thought=thought)


def _post_score(
    contact: Mapping[str, Any],
    rng: Random,
    now: datetime,
    unlocked_contact_ids: set[str],
) -> float:
    state = dict(contact.get("state") or {})
    active_hours = tuple(contact.get("channel_active_hours") or (10, 23))
    is_active = _is_within_active_hours(now.hour, active_hours)
    base = 0.28 if is_active else 0.1
    base += float(state.get("dopamine", 0.3)) * 0.35
    base += float(state.get("availability", 0.2)) * 0.2
    base -= float(state.get("cortisol", 0.3)) * 0.12
    if str(contact["id"]) not in unlocked_contact_ids:
        base += 0.08
    return max(0.12, min(0.88, base + rng.random() * 0.1))


def _time_label(created_at: datetime) -> str:
    now = datetime.now(timezone.utc)
    delta = now - created_at
    minutes = max(0, int(delta.total_seconds() // 60))
    if minutes < 2:
        return "刚刚"
    if minutes < 60:
        return f"{minutes} 分钟前"
    return created_at.astimezone().strftime("%m/%d %H:%M")


def _time_band(hour: int) -> str:
    if 6 <= hour < 12:
        return "morning"
    if 12 <= hour < 18:
        return "afternoon"
    if 18 <= hour < 24:
        return "evening"
    return "night"


def _response_hint_for(preferred_style: str, role: str) -> str:
    """从 archetype 数据读取互动提示，不做关键词嗅探。"""
    # 优先：archetype response_hints 中精确匹配 preferred_style
    for archetype in ARCHETYPES.values():
        hints = getattr(archetype, "response_hints", {})
        if preferred_style in hints:
            return hints[preferred_style].format(role=role)
    # 通用 fallback：基于 role 生成简洁提示
    return f"先给真实感受，再慢慢展开，更容易进入 {role} 的舒服区。"


def _teaser_for(response_hint: str, preferred_style: str) -> str:
    teaser = response_hint or preferred_style or "从真实生活细节切入，更容易接上这类人的频道。"
    return teaser if len(teaser) <= 24 else f"{teaser[:24]}..."


def _image_label_for(scene: str, photo: str) -> str:
    scene_short = scene[:10]
    if _looks_like_visual_token(photo):
        return scene_short
    return f"{photo} · {scene_short}"


def _image_visual_emoji(contact: Mapping[str, Any], photo: str) -> str:
    if _looks_like_visual_token(photo):
        return photo
    mood = str(contact.get("mood", ""))
    role = str(contact.get("role", ""))
    return _fallback_visual_emoji(mood, role)


def _fallback_scenes(role: str) -> tuple[str, ...]:
    for archetype in ARCHETYPES.values():
        if any(keyword in role for keyword in archetype.role_pool):
            return getattr(archetype, "fallback_scenes", ("傍晚路口", "便利店门口", "回家路上"))
    return ("傍晚路口", "便利店门口", "回家路上")


def _fallback_photo_motifs(role: str) -> tuple[str, ...]:
    for archetype in ARCHETYPES.values():
        if any(keyword in role for keyword in archetype.role_pool):
            return getattr(archetype, "fallback_photo_motifs", ("🌙", "🪟", "📍"))
    return ("🌙", "🪟", "📍")


def _fallback_tone(mood: str) -> str:
    for archetype in ARCHETYPES.values():
        if mood in archetype.mood_pool:
            return getattr(archetype, "fallback_tone", "moody")
    return "moody"


def _fallback_visual_emoji(mood: str, role: str) -> str:
    if mood:
        return mood
    for archetype in ARCHETYPES.values():
        if any(keyword in role for keyword in archetype.role_pool):
            return archetype.mood_pool[0] if archetype.mood_pool else "🖼️"
    return "🖼️"


def _looks_like_visual_token(value: str) -> bool:
    normalized = value.strip()
    if not normalized:
        return False
    if any("\u4e00" <= char <= "\u9fff" for char in normalized):
        return False
    return len(normalized) <= 4


def _is_within_active_hours(current_hour: int, active_hours: tuple[int, int]) -> bool:
    start, end = active_hours
    if start < end:
        return start <= current_hour < end
    return current_hour >= start or current_hour < end


def _sample_many(rng: Random, pool: tuple[str, ...], count: int) -> list[str]:
    if count >= len(pool):
        return list(pool)
    return rng.sample(list(pool), k=count)
