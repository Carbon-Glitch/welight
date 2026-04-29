from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.services.grok_client import GrokClient
from app.services.r2_storage_service import r2_storage_service


grok_client = GrokClient()


def generate_and_store_image(*, prompt: str, key_prefix: str) -> dict[str, str]:
    result = grok_client.generate_image(prompt=prompt)
    revised_prompt = str(result.get("image_prompt", "")).strip() or prompt

    if not r2_storage_service.enabled:
        image_url = str(result.get("image_url", "")).strip()
        return {
            "image_url": image_url,
            "image_prompt": revised_prompt,
        }

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    object_key = f"{key_prefix.strip('/')}/{timestamp}-{uuid4().hex}"
    image_url = r2_storage_service.upload_generated_image(generated=result, key=object_key)
    return {
        "image_url": image_url,
        "image_prompt": revised_prompt,
    }
