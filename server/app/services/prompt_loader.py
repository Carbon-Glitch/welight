from __future__ import annotations

from functools import lru_cache
from pathlib import Path


PROMPTS_ROOT = Path(__file__).resolve().parents[2] / "prompts"


@lru_cache
def load_prompt(relative_path: str, fallback: str = "") -> str:
    prompt_path = PROMPTS_ROOT / relative_path
    try:
        return prompt_path.read_text(encoding="utf-8")
    except OSError:
        return fallback
