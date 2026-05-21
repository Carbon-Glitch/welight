from __future__ import annotations

from app.core.config import get_settings


DOUBAO_SEED_2_0_PRO_MODEL = "doubao-seed-2-0-pro-260215"
DOUBAO_SEED_2_0_LITE_MODEL = "doubao-seed-2-0-lite-260428"
OPENROUTER_SEED_2_0_LITE_MODEL = "bytedance-seed/seed-2.0-lite"
OPENROUTER_DEEPSEEK_V4_FLASH_MODEL = "deepseek/deepseek-v4-flash"
OPENROUTER_DEEPSEEK_V4_PRO_MODEL = "deepseek/deepseek-v4-pro"
OPENROUTER_STRUCTURED_CHAT_MODELS = {
    OPENROUTER_SEED_2_0_LITE_MODEL,
    OPENROUTER_DEEPSEEK_V4_FLASH_MODEL,
    OPENROUTER_DEEPSEEK_V4_PRO_MODEL,
}
OPENROUTER_DEEPSEEK_CHAT_MODELS = {
    OPENROUTER_DEEPSEEK_V4_FLASH_MODEL,
    OPENROUTER_DEEPSEEK_V4_PRO_MODEL,
}


def chat_agent_mode() -> str:
    mode = str(get_settings().chat_agent_mode or "").strip().lower()
    if mode in {"single", "single_agent", "single-model", "single_model"}:
        return "single"
    return "dual"


def is_single_agent_mode() -> bool:
    return chat_agent_mode() == "single"


def active_chat_provider_model(settings: object) -> tuple[str, str]:
    provider = getattr(settings, "chat_provider", "")
    if provider == "doubao":
        return provider, getattr(settings, "doubao_chat_model", "")
    if provider == "minimax":
        return provider, getattr(settings, "minimax_chat_model", "")
    if provider == "openrouter":
        return provider, getattr(settings, "openrouter_model", "")
    return provider, getattr(settings, "xai_model", "")


def is_doubao_lite_chat_model(model: str) -> bool:
    return model.strip() == DOUBAO_SEED_2_0_LITE_MODEL


def is_openrouter_structured_chat_model(provider: str, model: str) -> bool:
    return provider.strip().lower() == "openrouter" and model.strip() in OPENROUTER_STRUCTURED_CHAT_MODELS


def is_openrouter_deepseek_chat_model(provider: str, model: str) -> bool:
    return provider.strip().lower() == "openrouter" and model.strip() in OPENROUTER_DEEPSEEK_CHAT_MODELS


def is_openrouter_deepseek_v4_flash_model(provider: str, model: str) -> bool:
    return provider.strip().lower() == "openrouter" and model.strip() == OPENROUTER_DEEPSEEK_V4_FLASH_MODEL


def is_openrouter_deepseek_v4_pro_model(provider: str, model: str) -> bool:
    return provider.strip().lower() == "openrouter" and model.strip() == OPENROUTER_DEEPSEEK_V4_PRO_MODEL

