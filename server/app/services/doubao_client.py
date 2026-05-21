from __future__ import annotations

import json
from typing import Any
from urllib import error, request

import instructor
from openai import OpenAI
from pydantic import BaseModel

from app.core.config import get_settings


class DoubaoClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._raw_client: OpenAI | None = None
        self._instructor_client: instructor.Instructor | None = None

        if self.enabled:
            self._raw_client = OpenAI(
                api_key=self.settings.doubao_api_key,
                base_url=self.settings.doubao_base_url,
            )
            # instructor MD_JSON 模式：不依赖方舟原生 response_format，
            # 通过 prompt 约束 + 自动提取 markdown JSON + Pydantic 校验 + 失败重试
            self._instructor_client = instructor.from_openai(
                self._raw_client,
                mode=instructor.Mode.MD_JSON,
            )

    @property
    def enabled(self) -> bool:
        return bool(self.settings.doubao_api_key)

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
        parallel_tool_calls: bool | None = None,
        response_format: dict[str, Any] | type[BaseModel] | None = None,
        thinking: str | None = None,
    ) -> dict[str, Any]:
        """统一 chat completions 入口。

        当 response_format 为 Pydantic 模型类时，使用 instructor 的 MD_JSON 模式：
        prompt 约束 → 提取 markdown JSON → Pydantic 校验 → 失败自动重试（带错误反馈）。
        """
        if not self.enabled:
            raise RuntimeError("DOUBAO_API_KEY is not configured.")

        # 结构化输出路径：instructor + Pydantic 模型
        if isinstance(response_format, type) and issubclass(response_format, BaseModel):
            if self._instructor_client is None:
                raise RuntimeError("Instructor client not initialized.")

            extra_body: dict[str, Any] = {}
            normalized_thinking = _normalize_thinking_type(thinking)
            if normalized_thinking:
                extra_body["thinking"] = {"type": normalized_thinking}
            if reasoning_effort and normalized_thinking == "enabled":
                extra_body["reasoning_effort"] = reasoning_effort
            resp = self._instructor_client.chat.completions.create(
                model=model,
                messages=messages,
                response_model=response_format,
                max_tokens=max_output_tokens,
                temperature=temperature,
                top_p=top_p,
                frequency_penalty=frequency_penalty,
                presence_penalty=presence_penalty,
                extra_body=extra_body if extra_body else None,
            )
            # 伪装成原始响应 dict，下游无需改动
            return {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": resp.model_dump_json(by_alias=True),
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0},
            }

        # 兼容旧路径：普通 chat completions（原生 HTTP）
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
        normalized_thinking = _normalize_thinking_type(thinking)
        if normalized_thinking:
            payload["thinking"] = {"type": normalized_thinking}
        if reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        if parallel_tool_calls is not None:
            payload["parallel_tool_calls"] = parallel_tool_calls
        if response_format is not None:
            payload["response_format"] = response_format

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.settings.doubao_base_url}/chat/completions",
            data=body,
            method="POST",
            headers=self._headers(),
        )

        try:
            with request.urlopen(req, timeout=self.settings.doubao_timeout_seconds) as response:
                return json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Doubao API HTTP error: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Doubao API network error: {exc.reason}") from exc

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.settings.doubao_api_key}",
        }


def extract_text(payload: dict[str, Any]) -> str:
    for choice in payload.get("choices", []):
        message = choice.get("message", {})
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
    return ""


def extract_tool_calls(payload: dict[str, Any]) -> list[dict[str, Any]]:
    for choice in payload.get("choices", []):
        message = choice.get("message", {})
        tool_calls = message.get("tool_calls")
        if isinstance(tool_calls, list):
            return [dict(item) for item in tool_calls if isinstance(item, dict)]
    return []


def extract_usage(payload: dict[str, Any]) -> tuple[int, int]:
    usage = payload.get("usage", {})
    return int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))


def _normalize_thinking_type(value: str | None) -> str:
    normalized = str(value or "").strip().lower()
    if not normalized:
        return ""
    if normalized in {"enabled", "disabled"}:
        return normalized
    if normalized == "auto":
        return "enabled"
    return "enabled"
