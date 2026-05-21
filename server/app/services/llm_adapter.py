from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional

from pydantic import BaseModel

from app.core.config import get_settings
from app.services.doubao_client import (
    DoubaoClient,
    extract_text as extract_doubao_text,
    extract_tool_calls as extract_doubao_tool_calls,
    extract_usage as extract_doubao_usage,
)
from app.services.grok_client import GrokClient
from app.services.memory_service import MemoryReflection, build_memory_reflection_messages
from app.services.minimax_client import MiniMaxClient, extract_text as extract_minimax_text, extract_usage
from app.services.openrouter_client import (
    OpenRouterClient,
    extract_text as extract_openrouter_text,
    extract_tool_calls as extract_openrouter_tool_calls,
    extract_usage as extract_openrouter_usage,
    extract_reasoning as extract_openrouter_reasoning,
)
from app.services.chat_mode import (
    is_doubao_lite_chat_model,
    is_openrouter_deepseek_v4_flash_model,
    is_openrouter_deepseek_v4_pro_model,
    is_openrouter_deepseek_chat_model,
)
from app.services.structured_output import validate_structured_payload


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMTextResult:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    preexecuted_used_tools: list[str] = field(default_factory=list)
    preexecuted_metadata: dict[str, Any] = field(default_factory=dict)
    reasoning: str | None = None
    reasoning_details: Any | None = None



class LLMAdapter:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.doubao = DoubaoClient()
        self.grok = GrokClient()
        self.minimax = MiniMaxClient()
        self.openrouter = OpenRouterClient()

    def generate_reply(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: Any,
        npc_name: str,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        reasoning_effort: str | None = None,
        parallel_tool_calls: bool | None = None,
        response_format: dict[str, Any] | type[BaseModel] | None = None,
    ) -> LLMTextResult:
        last_error: Optional[RuntimeError] = None
        providers = self._chat_provider_order()
        if tools or tool_choice or response_format:
            providers = [provider for provider in providers if provider in {"doubao", "openrouter"}]
        for provider in providers:
            try:
                if provider == "doubao":
                    return self._generate_doubao_reply(
                        system_prompt=system_prompt,
                        history=history,
                        user_message=user_message,
                        tools=tools,
                        tool_choice=tool_choice,
                        temperature=temperature,
                        top_p=top_p,
                        reasoning_effort=reasoning_effort,
                        parallel_tool_calls=parallel_tool_calls,
                        response_format=response_format,
                    )
                if provider == "minimax":
                    return self._generate_minimax_reply(
                        system_prompt=system_prompt,
                        history=[self._coerce_text_message(item) for item in history],
                        user_message=self._flatten_content(user_message),
                    )
                if provider == "openrouter":
                    return self._generate_openrouter_reply(
                        system_prompt=system_prompt,
                        history=[self._coerce_structured_message(item) for item in history],
                        user_message=user_message,
                        tools=tools,
                        tool_choice=tool_choice,
                        temperature=temperature,
                        top_p=top_p,
                        reasoning_effort=reasoning_effort,
                        parallel_tool_calls=parallel_tool_calls,
                        response_format=response_format,
                    )
                return self._generate_grok_reply(
                    system_prompt=system_prompt,
                    history=[self._coerce_text_message(item) for item in history],
                    user_message=self._flatten_content(user_message),
                    npc_name=npc_name,
                )
            except RuntimeError as exc:
                last_error = exc
                logger.warning("llm_reply_fallback provider=%s error=%s", provider, exc)
        raise last_error or RuntimeError("No chat LLM provider is available.")

    def generate_reply_stream(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: str,
        npc_name: str,
    ) -> tuple[Iterator[str], str]:
        result = self.generate_reply(
            system_prompt=system_prompt,
            history=history,
            user_message=user_message,
            npc_name=npc_name,
        )
        return _chunk_text(result.text), result.provider

    def generate_memory_reflection(
        self,
        *,
        contact_name: str,
        relationship_stage: str,
        state: dict[str, float],
        messages: list[dict[str, str]],
    ) -> MemoryReflection | None:
        for provider in self._summary_provider_order():
            try:
                prompt_messages = build_memory_reflection_messages(
                    contact_name=contact_name,
                    relationship_stage=relationship_stage,
                    state=state,
                    messages=messages,
                )
                if provider == "doubao":
                    model = self.settings.backend_model
                    started_at = time.perf_counter()
                    payload = self.doubao.generate_chat(
                        messages=prompt_messages,
                        model=model,
                        temperature=self.settings.doubao_temperature,
                        max_output_tokens=self.settings.doubao_summary_max_output_tokens,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = extract_doubao_text(payload)
                    prompt_tokens, completion_tokens = extract_doubao_usage(payload)
                    logger.info(
                        "llm_memory_refresh provider=doubao model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    reflection = _parse_memory_reflection_json(text)
                    if reflection is not None:
                        return reflection
                if provider == "minimax":
                    model = self.settings.backend_model
                    started_at = time.perf_counter()
                    payload = self.minimax.generate_chat(
                        messages=prompt_messages,
                        model=model,
                        temperature=self.settings.minimax_temperature,
                        max_output_tokens=self.settings.minimax_summary_max_output_tokens,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = extract_minimax_text(payload)
                    prompt_tokens, completion_tokens = extract_usage(payload)
                    logger.info(
                        "llm_memory_refresh provider=minimax model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    reflection = _parse_memory_reflection_json(text)
                    if reflection is not None:
                        return reflection
                if provider == "grok":
                    system_prompt = prompt_messages[0]["content"]
                    user_message = prompt_messages[-1]["content"]
                    started_at = time.perf_counter()
                    text, _ = self.grok.generate_reply(
                        system_prompt=system_prompt,
                        history=[],
                        user_message=user_message,
                        npc_name=contact_name,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    logger.info(
                        "llm_memory_refresh provider=grok model=%s latency_ms=%s prompt_tokens=0 completion_tokens=0",
                        self.settings.backend_model,
                        latency_ms,
                    )
                    reflection = _parse_memory_reflection_json(text)
                    if reflection is not None:
                        return reflection
            except RuntimeError as exc:
                logger.warning("llm_memory_refresh_fallback provider=%s error=%s", provider, exc)
        return None

    def generate_structured_json(
        self,
        *,
        task_name: str,
        system_prompt: str,
        user_payload: dict[str, object],
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        force_provider: str | None = None,
        model: str | None = None,
        response_format: dict[str, Any] | None = None,
        response_model: type[BaseModel] | None = None,
        thinking: str | None = None,
    ) -> Optional[dict[str, object]]:
        encoded_payload = json.dumps(user_payload, ensure_ascii=False)
        providers = self._enabled_unique_providers([force_provider]) if force_provider else self._summary_provider_order()
        for provider in providers:
            try:
                if provider == "doubao":
                    selected_model = self._summary_model_for_provider("doubao", model)
                    started_at = time.perf_counter()
                    payload = self.doubao.generate_chat(
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": encoded_payload},
                        ],
                        model=selected_model,
                        temperature=self.settings.doubao_temperature if temperature is None else temperature,
                        max_output_tokens=max_output_tokens or self.settings.doubao_summary_max_output_tokens,
                        response_format=response_format,
                        thinking=thinking,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = extract_doubao_text(payload)
                    prompt_tokens, completion_tokens = extract_doubao_usage(payload)
                    logger.info(
                        "llm_structured provider=doubao task=%s model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        task_name,
                        selected_model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    result = _parse_json_dict(text, response_model=response_model)
                    if result is not None:
                        return result
                if provider == "minimax":
                    selected_model = self._summary_model_for_provider("minimax", model)
                    started_at = time.perf_counter()
                    payload = self.minimax.generate_chat(
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": encoded_payload},
                        ],
                        model=selected_model,
                        temperature=self.settings.minimax_temperature if temperature is None else temperature,
                        max_output_tokens=max_output_tokens or self.settings.minimax_summary_max_output_tokens,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = extract_minimax_text(payload)
                    prompt_tokens, completion_tokens = extract_usage(payload)
                    logger.info(
                        "llm_structured provider=minimax task=%s model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        task_name,
                        selected_model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    result = _parse_json_dict(text, response_model=response_model)
                    if result is not None:
                        return result
                if provider == "grok":
                    started_at = time.perf_counter()
                    text, _ = self.grok.generate_reply(
                        system_prompt=system_prompt,
                        history=[],
                        user_message=encoded_payload,
                        npc_name=task_name,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    logger.info(
                        "llm_structured provider=grok task=%s model=%s latency_ms=%s prompt_tokens=0 completion_tokens=0",
                        task_name,
                        self.settings.backend_model,
                        latency_ms,
                    )
                    result = _parse_json_dict(text, response_model=response_model)
                    if result is not None:
                        return result
                if provider == "openrouter":
                    selected_model = self._summary_model_for_provider("openrouter", model)
                    started_at = time.perf_counter()
                    openrouter_reasoning = _openrouter_reasoning_payload(
                        thinking,
                        provider="openrouter",
                        model=selected_model,
                    )
                    payload = self.openrouter.generate_chat(
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": encoded_payload},
                        ],
                        model=selected_model,
                        temperature=self.settings.openrouter_temperature if temperature is None else temperature,
                        max_output_tokens=max_output_tokens or self.settings.openrouter_max_output_tokens,
                        response_format=response_format,
                        reasoning=openrouter_reasoning,
                        provider={"require_parameters": True} if response_format is not None else None,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = extract_openrouter_text(payload)
                    prompt_tokens, completion_tokens = extract_openrouter_usage(payload)
                    logger.info(
                        "llm_structured provider=openrouter task=%s model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        task_name,
                        selected_model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    result = _parse_json_dict(text, response_model=response_model)
                    if result is not None:
                        return result
            except RuntimeError as exc:
                logger.warning("llm_structured_fallback provider=%s task=%s error=%s", provider, task_name, exc)
        return None

    def generate_text_task(
        self,
        *,
        task_name: str,
        system_prompt: str,
        user_payload: dict[str, object] | str,
        max_output_tokens: int | None = None,
        temperature: float | None = None,
        force_provider: str | None = None,
        model: str | None = None,
    ) -> LLMTextResult:
        encoded_payload = user_payload if isinstance(user_payload, str) else json.dumps(user_payload, ensure_ascii=False)
        providers = self._enabled_unique_providers([force_provider]) if force_provider else self._summary_provider_order()
        last_error: Optional[RuntimeError] = None
        for provider in providers:
            try:
                if provider == "doubao":
                    selected_model = self._summary_model_for_provider("doubao", model)
                    started_at = time.perf_counter()
                    payload = self.doubao.generate_chat(
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": encoded_payload},
                        ],
                        model=selected_model,
                        temperature=self.settings.doubao_temperature if temperature is None else temperature,
                        max_output_tokens=max_output_tokens or self.settings.doubao_summary_max_output_tokens,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = extract_doubao_text(payload).strip()
                    prompt_tokens, completion_tokens = extract_doubao_usage(payload)
                    logger.info(
                        "llm_text_task provider=doubao task=%s model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        task_name,
                        selected_model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    if text:
                        return LLMTextResult(
                            text=text,
                            provider="doubao",
                            model=selected_model,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                        )
                    raise RuntimeError("Doubao API returned no text.")
                if provider == "minimax":
                    selected_model = self._summary_model_for_provider("minimax", model)
                    started_at = time.perf_counter()
                    payload = self.minimax.generate_chat(
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": encoded_payload},
                        ],
                        model=selected_model,
                        temperature=self.settings.minimax_temperature if temperature is None else temperature,
                        max_output_tokens=max_output_tokens or self.settings.minimax_summary_max_output_tokens,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = _strip_reasoning_artifacts(extract_minimax_text(payload))
                    prompt_tokens, completion_tokens = extract_usage(payload)
                    logger.info(
                        "llm_text_task provider=minimax task=%s model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        task_name,
                        selected_model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    if text:
                        return LLMTextResult(
                            text=text,
                            provider="minimax",
                            model=selected_model,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                        )
                    raise RuntimeError("MiniMax API returned no text.")
                if provider == "grok":
                    started_at = time.perf_counter()
                    text, provider_name = self.grok.generate_reply(
                        system_prompt=system_prompt,
                        history=[],
                        user_message=encoded_payload,
                        npc_name=task_name,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    logger.info(
                        "llm_text_task provider=%s task=%s model=%s latency_ms=%s prompt_tokens=0 completion_tokens=0",
                        provider_name,
                        task_name,
                        self.settings.xai_model,
                        latency_ms,
                    )
                    if text.strip():
                        return LLMTextResult(text=text.strip(), provider=provider_name, model=self.settings.xai_model)
                    raise RuntimeError("Grok API returned no text.")
                if provider == "openrouter":
                    selected_model = self._summary_model_for_provider("openrouter", model)
                    started_at = time.perf_counter()
                    payload = self.openrouter.generate_chat(
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": encoded_payload},
                        ],
                        model=selected_model,
                        temperature=self.settings.openrouter_temperature if temperature is None else temperature,
                        max_output_tokens=max_output_tokens or self.settings.openrouter_max_output_tokens,
                    )
                    latency_ms = int((time.perf_counter() - started_at) * 1000)
                    text = extract_openrouter_text(payload).strip()
                    prompt_tokens, completion_tokens = extract_openrouter_usage(payload)
                    logger.info(
                        "llm_text_task provider=openrouter task=%s model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
                        task_name,
                        selected_model,
                        latency_ms,
                        prompt_tokens,
                        completion_tokens,
                    )
                    if text:
                        return LLMTextResult(
                            text=text,
                            provider="openrouter",
                            model=selected_model,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                        )
                    raise RuntimeError("OpenRouter API returned no text.")
            except RuntimeError as exc:
                last_error = exc
                logger.warning("llm_text_task_fallback provider=%s task=%s error=%s", provider, task_name, exc)
        raise last_error or RuntimeError("No text task LLM provider is available.")

    def _generate_doubao_reply(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: Any,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        reasoning_effort: str | None = None,
        parallel_tool_calls: bool | None = None,
        response_format: dict[str, Any] | type[BaseModel] | None = None,
    ) -> LLMTextResult:
        messages = [
            {"role": "system", "content": system_prompt},
            *[self._coerce_structured_message(item) for item in history],
            {"role": "user", "content": user_message},
        ]
        started_at = time.perf_counter()
        # doubao_client.generate_chat 内部自动判断：
        # - response_format 为 Pydantic 模型 → instructor MD_JSON 模式
        # - response_format 为 dict/None → 原生 HTTP 调用
        payload = self.doubao.generate_chat(
            messages=messages,
            model=self.settings.doubao_chat_model,
            temperature=self.settings.doubao_temperature if temperature is None else temperature,
            max_output_tokens=self.settings.doubao_max_output_tokens,
            tools=tools,
            tool_choice=tool_choice,
            top_p=self.settings.doubao_top_p if top_p is None else top_p,
            frequency_penalty=None if _should_disable_sampling_penalties(self.settings.doubao_chat_model, response_format) else self.settings.doubao_frequency_penalty,
            presence_penalty=None if _should_disable_sampling_penalties(self.settings.doubao_chat_model, response_format) else self.settings.doubao_presence_penalty,
            reasoning_effort=_normalize_reasoning_effort_for_chat(self.settings.doubao_chat_model, reasoning_effort, response_format),
            parallel_tool_calls=self.settings.doubao_parallel_tool_calls if parallel_tool_calls is None else parallel_tool_calls,
            response_format=response_format,
            thinking=_normalize_thinking_for_chat(self.settings.doubao_chat_model, self.settings.doubao_thinking, response_format),
        )
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        text = extract_doubao_text(payload)
        tool_calls = extract_doubao_tool_calls(payload)
        prompt_tokens, completion_tokens = extract_doubao_usage(payload)
        logger.info(
            "llm_chat provider=doubao model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s tool_calls=%s",
            self.settings.doubao_chat_model,
            latency_ms,
            prompt_tokens,
            completion_tokens,
            len(tool_calls),
        )
        if not text and not tool_calls:
            raise RuntimeError("Doubao API returned neither text nor auxiliary tool calls.")
        return LLMTextResult(
            text=text.strip(),
            provider="doubao",
            model=self.settings.doubao_chat_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tool_calls=tool_calls,
        )

    def _generate_grok_reply(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_message: str,
        npc_name: str,
    ) -> LLMTextResult:
        started_at = time.perf_counter()
        text, provider = self.grok.generate_reply(
            system_prompt=system_prompt,
            history=history,
            user_message=user_message,
            npc_name=npc_name,
        )
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        logger.info(
            "llm_chat provider=%s model=%s latency_ms=%s prompt_tokens=0 completion_tokens=0",
            provider,
            self.settings.xai_model,
            latency_ms,
        )
        return LLMTextResult(text=text, provider=provider, model=self.settings.xai_model)

    def _generate_minimax_reply(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_message: str,
    ) -> LLMTextResult:
        messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": user_message}]
        started_at = time.perf_counter()
        payload = self.minimax.generate_chat(
            messages=messages,
            model=self.settings.minimax_chat_model,
            temperature=self.settings.minimax_temperature,
            max_output_tokens=self.settings.minimax_max_output_tokens,
        )
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        text = extract_minimax_text(payload)
        prompt_tokens, completion_tokens = extract_usage(payload)
        logger.info(
            "llm_chat provider=minimax model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s",
            self.settings.minimax_chat_model,
            latency_ms,
            prompt_tokens,
            completion_tokens,
        )
        if not text:
            raise RuntimeError("MiniMax API returned no text.")
        return LLMTextResult(
            text=_strip_reasoning_artifacts(text),
            provider="minimax",
            model=self.settings.minimax_chat_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    def _generate_openrouter_reply(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, Any]],
        user_message: Any,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        reasoning_effort: str | None = None,
        parallel_tool_calls: bool | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMTextResult:
        messages = [{"role": "system", "content": system_prompt}, *history, {"role": "user", "content": user_message}]
        started_at = time.perf_counter()
        use_native_schema = _is_native_json_schema_response_format(response_format)
        openrouter_reasoning = _openrouter_reasoning_payload(
            reasoning_effort,
            provider="openrouter",
            model=self.settings.openrouter_model,
        ) if (not use_native_schema or is_openrouter_deepseek_chat_model("openrouter", self.settings.openrouter_model)) else None
        payload = self.openrouter.generate_chat(
            messages=messages,
            model=self.settings.openrouter_model,
            temperature=self.settings.openrouter_temperature if temperature is None else temperature,
            max_output_tokens=self.settings.openrouter_max_output_tokens,
            tools=tools,
            tool_choice=tool_choice,
            top_p=None if use_native_schema else self.settings.openrouter_top_p if top_p is None else top_p,
            frequency_penalty=None if use_native_schema else self.settings.openrouter_frequency_penalty,
            presence_penalty=None if use_native_schema else self.settings.openrouter_presence_penalty,
            reasoning=openrouter_reasoning,
            parallel_tool_calls=self.settings.openrouter_parallel_tool_calls if parallel_tool_calls is None else parallel_tool_calls,
            response_format=response_format,
            provider={"require_parameters": True} if response_format is not None else None,
        )
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        text = extract_openrouter_text(payload)
        tool_calls = extract_openrouter_tool_calls(payload)
        prompt_tokens, completion_tokens = extract_openrouter_usage(payload)
        reasoning, reasoning_details = extract_openrouter_reasoning(payload)
        logger.info(
            "llm_chat provider=openrouter model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s tool_calls=%s reasoning=%s",
            self.settings.openrouter_model,
            latency_ms,
            prompt_tokens,
            completion_tokens,
            len(tool_calls),
            bool(reasoning),
        )
        if not text and not tool_calls:
            raise RuntimeError("OpenRouter API returned neither text nor auxiliary tool calls.")
        return LLMTextResult(
            text=text.strip(),
            provider="openrouter",
            model=self.settings.openrouter_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            tool_calls=tool_calls,
            reasoning=reasoning,
            reasoning_details=reasoning_details,
        )

    def _chat_provider_order(self) -> list[str]:
        configured = self.settings.chat_provider
        providers = ["doubao", "minimax", "openrouter", "grok"] if configured == "auto" else [configured, "doubao", "minimax", "openrouter", "grok"]
        return self._enabled_unique_providers(providers)

    def _summary_provider_order(self) -> list[str]:
        configured = self.settings.summary_provider
        providers = ["doubao", "minimax", "openrouter", self.settings.chat_provider, "grok"] if configured == "auto" else [configured, "doubao", "minimax", "openrouter", "grok"]
        return self._enabled_unique_providers(providers)

    def _summary_model_for_provider(self, provider: str, explicit_model: str | None = None) -> str:
        if explicit_model:
            return explicit_model
        normalized_provider = provider.strip().lower()
        if normalized_provider == str(self.settings.summary_provider).strip().lower():
            return self.settings.backend_model
        if normalized_provider == "doubao":
            return self.settings.doubao_summary_model
        if normalized_provider == "minimax":
            return self.settings.minimax_summary_model
        if normalized_provider == "openrouter":
            return self.settings.openrouter_summary_model
        return self.settings.xai_model

    def _enabled_unique_providers(self, providers: list[str]) -> list[str]:
        ordered: list[str] = []
        for provider in providers:
            normalized = provider.strip().lower()
            if normalized == "auto" or not normalized or normalized in ordered:
                continue
            if normalized == "doubao" and self.doubao.enabled:
                ordered.append(normalized)
            if normalized == "minimax" and self.minimax.enabled:
                ordered.append(normalized)
            if normalized == "openrouter" and self.openrouter.enabled:
                ordered.append(normalized)
            if normalized == "grok" and self.grok.enabled:
                ordered.append(normalized)
        return ordered

    @staticmethod
    def _coerce_structured_message(message: dict[str, Any]) -> dict[str, Any]:
        role = str(message.get("role", "user"))
        content = message.get("content", "")
        if role == "assistant" and isinstance(message.get("tool_calls"), list):
            coerced = {"role": role, "content": content if isinstance(content, str) else ""}
            coerced["tool_calls"] = [dict(item) for item in message["tool_calls"] if isinstance(item, dict)]
            for key in ("reasoning", "reasoning_content", "reasoning_details"):
                if key in message:
                    coerced[key] = message[key]
            return coerced
        if role == "tool":
            coerced = {"role": role, "content": content if isinstance(content, str) else str(content)}
            if message.get("tool_call_id"):
                coerced["tool_call_id"] = str(message.get("tool_call_id"))
            if message.get("name"):
                coerced["name"] = str(message.get("name"))
            return coerced
        if isinstance(content, list):
            return {"role": role, "content": content}
        if isinstance(content, str):
            return {"role": role, "content": content}
        content = str(content)
        return {"role": role, "content": content}

    @classmethod
    def _coerce_text_message(cls, message: dict[str, Any]) -> dict[str, str]:
        role = str(message.get("role", "user"))
        content = cls._flatten_content(message.get("content", ""))
        return {"role": role, "content": content}

    @staticmethod
    def _flatten_content(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            rows: list[str] = []
            for item in content:
                if not isinstance(item, dict):
                    continue
                item_type = str(item.get("type", "")).strip()
                if item_type == "text":
                    text = str(item.get("text", "")).strip()
                    if text:
                        rows.append(text)
                elif item_type == "image_url":
                    rows.append("[图片]")
            return "\n".join(rows).strip()
        return str(content or "")

    # ── Async wrappers: offload blocking HTTP to thread pool ──

    async def agenerate_reply(self, **kwargs: Any) -> LLMTextResult:
        return await asyncio.to_thread(self.generate_reply, **kwargs)

    async def agenerate_structured_json(self, **kwargs: Any) -> Optional[dict[str, object]]:
        return await asyncio.to_thread(self.generate_structured_json, **kwargs)

    async def agenerate_text_task(self, **kwargs: Any) -> LLMTextResult:
        return await asyncio.to_thread(self.generate_text_task, **kwargs)

    async def agenerate_memory_reflection(self, **kwargs: Any) -> Any:
        return await asyncio.to_thread(self.generate_memory_reflection, **kwargs)


def _parse_memory_reflection_json(text: str) -> Optional[MemoryReflection]:
    if not text.strip():
        return None
    cleaned = _extract_json_object(text)
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    return MemoryReflection(
        summary=str(payload.get("summary", "")).strip(),
        user_facts=[str(item).strip() for item in payload.get("user_facts", []) if str(item).strip()],
        relationship_note=str(payload.get("relationship_note", "")).strip(),
        impression_tags=[str(item).strip() for item in payload.get("impression_tags", []) if str(item).strip()],
        ta_perception=str(payload.get("ta_perception", "")).strip(),
        memory_entry=str(payload.get("memory_entry", payload.get("summary", ""))).strip(),
    )


def _parse_json_dict(text: str, *, response_model: type[BaseModel] | None = None) -> Optional[dict[str, object]]:
    if not text.strip():
        return None
    cleaned = _extract_json_object(text)
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    if response_model is not None:
        return validate_structured_payload(payload, response_model)
    return payload


def _is_native_json_schema_response_format(response_format: dict[str, Any] | type[BaseModel] | None) -> bool:
    return isinstance(response_format, dict) and response_format.get("type") == "json_schema"


def _should_disable_sampling_penalties(model: str, response_format: dict[str, Any] | type[BaseModel] | None) -> bool:
    return is_doubao_lite_chat_model(model) and _is_native_json_schema_response_format(response_format)


def _normalize_reasoning_effort_for_chat(
    model: str,
    reasoning_effort: str | None,
    response_format: dict[str, Any] | type[BaseModel] | None,
) -> str | None:
    if is_doubao_lite_chat_model(model) and _is_native_json_schema_response_format(response_format):
        return None
    return reasoning_effort


def _openrouter_reasoning_payload(
    reasoning_effort: str | None,
    *,
    provider: str = "",
    model: str = "",
) -> dict[str, Any] | None:
    effort = str(reasoning_effort or "").strip().lower()
    if effort in {"none", "off", "disabled"}:
        return {"max_tokens": 0}
    if not effort:
        return None
    if is_openrouter_deepseek_v4_flash_model(provider, model) or is_openrouter_deepseek_v4_pro_model(provider, model):
        return {"effort": "xhigh"} if effort in {"xhigh", "max"} else {"effort": "high"}
    if effort in {"minimal", "low", "medium", "high", "xhigh"}:
        return {"effort": effort}
    if effort == "max":
        return {"effort": "xhigh"}
    return {"enabled": True}


def _normalize_thinking_for_chat(
    model: str,
    thinking: str | None,
    response_format: dict[str, Any] | type[BaseModel] | None,
) -> str | None:
    if is_doubao_lite_chat_model(model) and _is_native_json_schema_response_format(response_format):
        return "disabled"
    return thinking


def _extract_json_object(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def _strip_reasoning_artifacts(text: str) -> str:
    return re.sub(r"</?think>", "", text).strip()


def _chunk_text(text: str, chunk_size: int = 14) -> Iterator[str]:
    if not text:
        return iter(())
    def _iter() -> Iterator[str]:
        for start in range(0, len(text), chunk_size):
            yield text[start : start + chunk_size]
    return _iter()


llm_adapter = LLMAdapter()
