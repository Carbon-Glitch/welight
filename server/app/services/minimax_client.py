from __future__ import annotations

import json
from typing import Any, Iterator
from urllib import error, request

from app.core.config import get_settings


class MiniMaxClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.minimax_api_key)

    def generate_chat(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_output_tokens: int,
    ) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("MINIMAX_API_KEY is not configured.")

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_output_tokens,
            "stream": False,
        }
        return self._post_json("/chat/completions", payload)

    def generate_chat_stream(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_output_tokens: int,
    ) -> Iterator[str]:
        if not self.enabled:
            raise RuntimeError("MINIMAX_API_KEY is not configured.")

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_output_tokens,
            "stream": True,
        }
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.settings.minimax_base_url}/chat/completions",
            data=body,
            method="POST",
            headers=self._headers(),
        )

        saw_token = False
        try:
            with request.urlopen(req, timeout=self.settings.minimax_timeout_seconds) as response:
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[len("data:") :].strip()
                    if data == "[DONE]":
                        return
                    try:
                        payload = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    delta = _extract_chunk_text(payload)
                    if delta:
                        saw_token = True
                        yield delta
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"MiniMax API HTTP error: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"MiniMax API network error: {exc.reason}") from exc

        if not saw_token:
            raise RuntimeError("MiniMax API returned no streamed text.")

    def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.settings.minimax_base_url}{path}",
            data=body,
            method="POST",
            headers=self._headers(),
        )

        try:
            with request.urlopen(req, timeout=self.settings.minimax_timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"MiniMax API HTTP error: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"MiniMax API network error: {exc.reason}") from exc

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.settings.minimax_api_key}",
        }


def extract_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices", [])
    for choice in choices:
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


def _extract_chunk_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices", [])
    fragments: list[str] = []
    for choice in choices:
        delta = choice.get("delta", {})
        content = delta.get("content")
        if isinstance(content, str):
            fragments.append(content)
    return "".join(fragments)
