from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


PERSISTED_MODEL_CONFIG_FIELDS = {
    "chat_agent_mode",
    "chat_provider",
    "doubao_chat_model",
    "minimax_chat_model",
    "openrouter_model",
    "openrouter_summary_model",
    "xai_model",
    "summary_provider",
    "doubao_summary_model",
    "minimax_summary_model",
    "backend_model",
    "xai_image_model",
    "doubao_api_key",
    "xai_api_key",
    "minimax_api_key",
    "openrouter_api_key",
}


def runtime_model_config_path() -> Path:
    configured = os.environ.get("EGOSANDBOX_RUNTIME_MODEL_CONFIG_FILE", "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[2] / ".runtime" / "model_config.json"


def load_runtime_model_config() -> dict[str, str]:
    path = runtime_model_config_path()
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    return {
        key: str(value)
        for key, value in payload.items()
        if key in PERSISTED_MODEL_CONFIG_FIELDS and value is not None
    }


def apply_runtime_model_config(settings: Any) -> None:
    for key, value in load_runtime_model_config().items():
        if hasattr(settings, key):
            setattr(settings, key, value)


def save_runtime_model_config(settings: Any) -> None:
    path = runtime_model_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        key: getattr(settings, key)
        for key in sorted(PERSISTED_MODEL_CONFIG_FIELDS)
        if hasattr(settings, key)
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
