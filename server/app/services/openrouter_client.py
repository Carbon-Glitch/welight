from __future__ import annotations

import json
from typing import Any
from urllib import error, request

from app.core.config import get_settings


class OpenRouterClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.openrouter_api_key)

    def generate_chat(
        self,
        *,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float,
        max_output_tokens: int,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        top_p: float | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        reasoning_effort: str | None = None,
        reasoning: dict[str, Any] | None = None,
        parallel_tool_calls: bool | None = None,
        response_format: dict[str, Any] | None = None,
        provider: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("OPENROUTER_API_KEY is not configured.")

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_output_tokens,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice or "auto"
        if top_p is not None:
            payload["top_p"] = top_p
        if frequency_penalty is not None:
            payload["frequency_penalty"] = frequency_penalty
        if presence_penalty is not None:
            payload["presence_penalty"] = presence_penalty
        if reasoning is not None:
            payload["reasoning"] = reasoning
        elif reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        if tools and parallel_tool_calls is not None:
            payload["parallel_tool_calls"] = parallel_tool_calls
        if response_format is not None:
            payload["response_format"] = response_format
        if provider is not None or response_format is not None:
            provider_payload = dict(provider or {})
            if response_format is not None:
                provider_payload.setdefault("require_parameters", True)
            payload["provider"] = provider_payload

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.settings.openrouter_base_url}/chat/completions",
            data=body,
            method="POST",
            headers=self._headers(),
        )

        try:
            with request.urlopen(req, timeout=self.settings.openrouter_timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"OpenRouter API HTTP error: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"OpenRouter API network error: {exc.reason}") from exc

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.settings.openrouter_api_key}",
            "HTTP-Referer": "http://localhost:5173",
            "X-Title": self.settings.app_name,
        }


def extract_text(payload: dict[str, Any]) -> str:
    for choice in payload.get("choices", []):
        message = choice.get("message", {})
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
    return ""


def extract_usage(payload: dict[str, Any]) -> tuple[int, int]:
    usage = payload.get("usage", {})
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    return prompt_tokens, completion_tokens


def extract_tool_calls(payload: dict[str, Any]) -> list[dict[str, Any]]:
    for choice in payload.get("choices", []):
        message = choice.get("message", {})
        tool_calls = message.get("tool_calls")
        if isinstance(tool_calls, list):
            return [dict(item) for item in tool_calls if isinstance(item, dict)]
    return []


def extract_reasoning(payload: dict[str, Any]) -> tuple[str | None, Any | None]:
    """Extract reasoning and reasoning_details from OpenRouter response."""
    for choice in payload.get("choices", []):
        message = choice.get("message", {})
        if not isinstance(message, dict):
            continue

        reasoning = message.get("reasoning")
        if not isinstance(reasoning, str) or not reasoning.strip():
            reasoning = message.get("reasoning_content")

        final_reasoning = reasoning.strip() if isinstance(reasoning, str) and reasoning.strip() else None
        reasoning_details = message.get("reasoning_details")
        final_details = reasoning_details if isinstance(reasoning_details, (dict, list)) else None

        if final_reasoning is not None or final_details is not None:
            return final_reasoning, final_details

    return None, None
