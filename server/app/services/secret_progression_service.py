from __future__ import annotations

from app.services.llm_adapter import llm_adapter
from app.services.npc_definition_service import SecretProgressionDecision, get_npc_secret_layers
from app.services.prompt_loader import load_prompt


SECRET_PROGRESS_PROMPT = load_prompt(
    "npc/secret_progression_agent.txt",
    fallback="你是秘密推进 agent，输出 JSON。",
)


async def evaluate_secret_progression(
    *,
    npc_id: str,
    recent_dialogue: list[str],
    narrative_state: dict,
    unlocked_secret_ids: list[str],
) -> SecretProgressionDecision:
    secret_layers = await get_npc_secret_layers(npc_id)
    if not secret_layers:
        return SecretProgressionDecision(relevant_unlocked_secret_ids=[], suggest_unlock_secret_ids=[])
    payload = {
        "npc_id": npc_id,
        "recent_dialogue": recent_dialogue[-6:],
        "narrative_state": narrative_state,
        "unlocked_secret_ids": unlocked_secret_ids,
        "secret_layers": [
            {
                "id": secret["id"],
                "dimension": secret["dimension"],
                "shadow_hint": secret["shadow_hint"],
                "full_secret": secret["full_secret"],
            }
            for secret in secret_layers
        ],
    }
    result = await llm_adapter.agenerate_structured_json(
        task_name="secret_progression",
        system_prompt=SECRET_PROGRESS_PROMPT,
        user_payload=payload,
        max_output_tokens=220,
        temperature=0.6,
    )
    if not isinstance(result, dict):
        return SecretProgressionDecision(
            relevant_unlocked_secret_ids=[secret_id for secret_id in unlocked_secret_ids if secret_id],
            suggest_unlock_secret_ids=[],
        )
    relevant = _normalize_ids(result.get("relevant_unlocked_secret_ids"))
    suggested = _normalize_ids(result.get("suggest_unlock_secret_ids"))[:1]
    return SecretProgressionDecision(
        relevant_unlocked_secret_ids=relevant,
        suggest_unlock_secret_ids=[secret_id for secret_id in suggested if secret_id not in unlocked_secret_ids][:1],
        reason=str(result.get("reason", "")).strip(),
    )


async def build_secret_context(
    *,
    npc_id: str,
    recent_dialogue: list[str],
    narrative_state: dict,
    unlocked_secret_ids: list[str],
) -> tuple[str, list[str]]:
    secret_layers = await get_npc_secret_layers(npc_id)
    if not secret_layers:
        return "暂无额外秘密线索。", []
    decision = await evaluate_secret_progression(
        npc_id=npc_id,
        recent_dialogue=recent_dialogue,
        narrative_state=narrative_state,
        unlocked_secret_ids=unlocked_secret_ids,
    )
    lines: list[str] = []
    relevant_unlocked = set(decision.relevant_unlocked_secret_ids)
    for secret in secret_layers:
        if secret["id"] in relevant_unlocked and secret["id"] in unlocked_secret_ids:
            lines.append(f"[你知道的秘密] {secret['full_secret']}")
        else:
            lines.append(f"[你自己注意到的习惯] {secret['shadow_hint']}")
    return "\n".join(lines[:4]), decision.suggest_unlock_secret_ids


def _normalize_ids(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]
