from __future__ import annotations

import asyncio
import json
from typing import Any, Iterator
from urllib import error, request

from app.core.config import get_settings


class GrokClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.xai_api_key)

    def generate_reply(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_message: str,
        npc_name: str,
    ) -> tuple[str, str]:
        if not self.enabled:
            raise RuntimeError("XAI_API_KEY is not configured.")

        payload = {
            "model": self.settings.xai_model,
            "store": False,
            "temperature": self.settings.xai_temperature,
            "max_output_tokens": self.settings.xai_max_output_tokens,
            "input": [
                {"role": "system", "content": system_prompt},
                *history,
                {"role": "user", "content": user_message},
            ],
        }

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.settings.xai_base_url}/responses",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.xai_api_key}",
            },
        )

        try:
            with request.urlopen(req, timeout=self.settings.xai_timeout_seconds) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Grok API HTTP error: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Grok API network error: {exc.reason}") from exc

        text = _extract_output_text(raw)
        if not text:
            raise RuntimeError(f"Grok API returned no text for {npc_name}.")

        return text.strip(), "grok"

    def generate_reply_stream(
        self,
        *,
        system_prompt: str,
        history: list[dict[str, str]],
        user_message: str,
        npc_name: str,
    ) -> Iterator[str]:
        if not self.enabled:
            raise RuntimeError("XAI_API_KEY is not configured.")

        payload = {
            "model": self.settings.xai_model,
            "temperature": self.settings.xai_temperature,
            "max_tokens": self.settings.xai_max_output_tokens,
            "stream": True,
            "messages": [
                {"role": "system", "content": system_prompt},
                *history,
                {"role": "user", "content": user_message},
            ],
        }

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.settings.xai_base_url}/chat/completions",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.xai_api_key}",
            },
        )

        saw_token = False

        try:
            with request.urlopen(req, timeout=self.settings.xai_timeout_seconds) as response:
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
            raise RuntimeError(f"Grok API HTTP error: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Grok API network error: {exc.reason}") from exc

        if not saw_token:
            raise RuntimeError(f"Grok API returned no streamed text for {npc_name}.")

    def generate_image(
        self,
        *,
        prompt: str,
        aspect_ratio: str = "1:1",
        resolution: str = "1k",
        image_url: str | None = None,
    ) -> dict[str, str]:
        if not self.enabled:
            raise RuntimeError("XAI_API_KEY is not configured.")

        payload: dict[str, Any] = {
            "model": self.settings.xai_image_model,
            "prompt": prompt,
            "response_format": self.settings.xai_image_response_format,
            "aspect_ratio": aspect_ratio,
            "resolution": resolution,
        }
        if image_url:
            payload["image"] = {"url": image_url, "type": "image_url"}

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            url=f"{self.settings.xai_base_url}/images/generations",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.settings.xai_api_key}",
            },
        )

        try:
            with request.urlopen(req, timeout=self.settings.xai_image_timeout_seconds) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Grok image API HTTP error: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Grok image API network error: {exc.reason}") from exc

        image = _extract_generated_image(raw)
        if not image:
            raise RuntimeError("Grok image API returned no image payload.")
        return image

    async def generate_image_async(
        self,
        *,
        prompt: str,
        aspect_ratio: str = "1:1",
        resolution: str = "1k",
        image_url: str | None = None,
    ) -> dict[str, str]:
        """Async wrapper around sync generate_image using asyncio.to_thread."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            lambda: self.generate_image(
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                resolution=resolution,
                image_url=image_url,
            ),
        )

    async def generate_images_batch(
        self,
        *,
        prompts: list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        """Generate multiple images concurrently. Each dict in prompts must have:
        prompt, aspect_ratio (optional), resolution (optional), image_url (optional).
        Returns list of image result dicts in same order.
        """
        if not self.enabled:
            raise RuntimeError("XAI_API_KEY is not configured.")

        async def _generate_one(index: int, item: dict[str, Any]) -> tuple[int, dict[str, str]]:
            try:
                result = await self.generate_image_async(
                    prompt=item["prompt"],
                    aspect_ratio=item.get("aspect_ratio", "1:1"),
                    resolution=item.get("resolution", "1k"),
                    image_url=item.get("image_url"),
                )
                return index, result
            except Exception as exc:
                return index, {"error": str(exc), "image_url": "", "image_prompt": ""}

        tasks = [_generate_one(i, p) for i, p in enumerate(prompts)]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        output: list[dict[str, str]] = [{} for _ in prompts]
        for result in results:
            if isinstance(result, Exception):
                continue
            index, image_result = result
            output[index] = image_result
        return output


def _extract_output_text(payload: dict[str, Any]) -> str:
    output = payload.get("output", [])
    fragments: list[str] = []

    for item in output:
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                fragments.append(content.get("text", ""))

    return "\n".join(fragment for fragment in fragments if fragment).strip()


def _extract_chunk_text(payload: dict[str, Any]) -> str:
    choices = payload.get("choices", [])
    fragments: list[str] = []

    for choice in choices:
        delta = choice.get("delta", {})
        content = delta.get("content")
        if isinstance(content, str):
            fragments.append(content)

    return "".join(fragments)


def _extract_generated_image(payload: dict[str, Any]) -> dict[str, str]:
    data = payload.get("data", [])
    if not isinstance(data, list):
        return {}

    for item in data:
        if not isinstance(item, dict):
            continue
        b64_json = item.get("b64_json")
        if isinstance(b64_json, str) and b64_json:
            revised_prompt = item.get("revised_prompt", "")
            return {
                "image_url": f"data:image/jpeg;base64,{b64_json}",
                "image_base64": b64_json,
                "image_content_type": "image/jpeg",
                "image_prompt": str(revised_prompt or ""),
            }
        image_url = item.get("url")
        if isinstance(image_url, str) and image_url:
            revised_prompt = item.get("revised_prompt", "")
            return {
                "image_url": image_url,
                "image_prompt": str(revised_prompt or ""),
            }
    return {}
