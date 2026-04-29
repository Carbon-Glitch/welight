from __future__ import annotations

import base64
from mimetypes import guess_extension
from urllib import error, request

import boto3

from app.core.config import get_settings


class R2StorageService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None

    @property
    def enabled(self) -> bool:
        return all(
            [
                self.settings.r2_account_id,
                self.settings.r2_access_key_id,
                self.settings.r2_secret_access_key,
                self.settings.r2_bucket,
                self.settings.r2_public_base_url,
            ]
        )

    def upload_generated_image(self, *, generated: dict[str, str], key: str) -> str:
        if not self.enabled:
            raise RuntimeError("R2 is not configured.")

        content_type, body = self._extract_image_bytes(generated)
        object_key = self._normalize_key(key=key, content_type=content_type)

        self.client.put_object(
            Bucket=self.settings.r2_bucket,
            Key=object_key,
            Body=body,
            ContentType=content_type,
            CacheControl="public, max-age=31536000, immutable",
        )
        return f"{self.settings.r2_public_base_url.rstrip('/')}/{object_key}"

    @property
    def client(self):
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=f"https://{self.settings.r2_account_id}.r2.cloudflarestorage.com",
                aws_access_key_id=self.settings.r2_access_key_id,
                aws_secret_access_key=self.settings.r2_secret_access_key,
                region_name=self.settings.r2_region,
            )
        return self._client

    def _extract_image_bytes(self, generated: dict[str, str]) -> tuple[str, bytes]:
        image_base64 = str(generated.get("image_base64", "")).strip()
        if image_base64:
            content_type = str(generated.get("image_content_type", "")).strip() or "image/jpeg"
            try:
                return content_type, base64.b64decode(image_base64)
            except ValueError as exc:
                raise RuntimeError("Invalid base64 image payload from image model.") from exc

        image_url = str(generated.get("image_url", "")).strip()
        if image_url.startswith("data:"):
            header, encoded = image_url.split(",", 1)
            content_type = header.split(";", 1)[0].removeprefix("data:") or "image/jpeg"
            try:
                return content_type, base64.b64decode(encoded)
            except ValueError as exc:
                raise RuntimeError("Invalid data URL image payload from image model.") from exc

        if not image_url:
            raise RuntimeError("Image model returned no uploadable image payload.")

        try:
            with request.urlopen(image_url, timeout=60) as response:
                content_type = response.headers.get_content_type() or "image/jpeg"
                body = response.read()
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            raise RuntimeError(f"Failed to download generated image: {exc.code} {detail}") from exc
        except error.URLError as exc:
            raise RuntimeError(f"Failed to download generated image: {exc.reason}") from exc

        return content_type, body

    def _normalize_key(self, *, key: str, content_type: str) -> str:
        stripped = key.strip().strip("/")
        if "." in stripped.rsplit("/", 1)[-1]:
            return stripped

        guessed = guess_extension(content_type, strict=False)
        if guessed:
            return f"{stripped}{guessed}"

        return f"{stripped}.jpg"


r2_storage_service = R2StorageService()
