from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.core.runtime_model_config import save_runtime_model_config
from app.schemas.model_config import ModelConfigResponse, UpdateModelConfigRequest

router = APIRouter(prefix="/admin", tags=["admin"])


def _mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return key[:4] + "****" + key[-4:]


def _is_masked_key(value: str) -> bool:
    return "****" in value


def _active_chat_model(settings) -> str:
    if settings.chat_provider == "doubao":
        return settings.doubao_chat_model
    if settings.chat_provider == "minimax":
        return settings.minimax_chat_model
    if settings.chat_provider == "openrouter":
        return settings.openrouter_model
    return settings.xai_model


def _active_summary_model(settings) -> str:
    if settings.summary_provider == "doubao":
        return settings.doubao_summary_model
    if settings.summary_provider == "minimax":
        return settings.minimax_summary_model
    if settings.summary_provider == "openrouter":
        return settings.openrouter_summary_model
    return settings.xai_model


def _set_active_chat_model(settings, model: str) -> None:
    if settings.chat_provider == "doubao":
        settings.doubao_chat_model = model
    elif settings.chat_provider == "minimax":
        settings.minimax_chat_model = model
    elif settings.chat_provider == "openrouter":
        settings.openrouter_model = model
    elif settings.chat_provider == "grok":
        settings.xai_model = model


def _set_active_summary_model(settings, model: str) -> None:
    if settings.summary_provider == "doubao":
        settings.doubao_summary_model = model
    elif settings.summary_provider == "minimax":
        settings.minimax_summary_model = model
    elif settings.summary_provider == "openrouter":
        settings.openrouter_summary_model = model
    elif settings.summary_provider == "grok":
        settings.xai_model = model
    settings.backend_model = model


@router.get("/model-config", response_model=ModelConfigResponse)
def get_model_config() -> ModelConfigResponse:
    settings = get_settings()
    return ModelConfigResponse(
        chat_agent_mode=settings.chat_agent_mode,
        chat_provider=settings.chat_provider,
        chat_model=_active_chat_model(settings),
        summary_provider=settings.summary_provider,
        summary_model=_active_summary_model(settings),
        backend_model=settings.backend_model,
        image_provider="grok" if settings.xai_api_key else "",
        image_model=settings.xai_image_model,
        doubao_api_key=_mask_key(settings.doubao_api_key),
        xai_api_key=_mask_key(settings.xai_api_key),
        minimax_api_key=_mask_key(settings.minimax_api_key),
        openrouter_api_key=_mask_key(settings.openrouter_api_key),
    )


@router.post("/model-config", response_model=ModelConfigResponse)
def update_model_config(payload: UpdateModelConfigRequest) -> ModelConfigResponse:
    settings = get_settings()
    if payload.chat_agent_mode is not None:
        settings.chat_agent_mode = payload.chat_agent_mode
    if payload.chat_provider is not None:
        settings.chat_provider = payload.chat_provider
    if payload.chat_model is not None:
        _set_active_chat_model(settings, payload.chat_model)
    if payload.summary_provider is not None:
        settings.summary_provider = payload.summary_provider
    if payload.summary_model is not None:
        _set_active_summary_model(settings, payload.summary_model)
    if payload.backend_model is not None:
        if payload.summary_provider is not None:
            settings.summary_provider = payload.summary_provider
        _set_active_summary_model(settings, payload.backend_model)
    if payload.summary_provider is not None and payload.summary_model is None and payload.backend_model is None:
        settings.backend_model = _active_summary_model(settings)
    if payload.image_model is not None:
        settings.xai_image_model = payload.image_model
    if payload.doubao_api_key is not None and payload.doubao_api_key.strip() and not _is_masked_key(payload.doubao_api_key):
        settings.doubao_api_key = payload.doubao_api_key
    if payload.xai_api_key is not None and payload.xai_api_key.strip() and not _is_masked_key(payload.xai_api_key):
        settings.xai_api_key = payload.xai_api_key
    if payload.minimax_api_key is not None and payload.minimax_api_key.strip() and not _is_masked_key(payload.minimax_api_key):
        settings.minimax_api_key = payload.minimax_api_key
    if payload.openrouter_api_key is not None and payload.openrouter_api_key.strip() and not _is_masked_key(payload.openrouter_api_key):
        settings.openrouter_api_key = payload.openrouter_api_key

    try:
        save_runtime_model_config(settings)
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Model config persistence failed.") from exc

    return get_model_config()
