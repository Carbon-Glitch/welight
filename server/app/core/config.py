from typing import List

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "EgoSandbox Server"
    api_prefix: str = ""
    debug: bool = True
    web_origin: str = "http://localhost:5173"
    web_origins: str = ""
    database_url: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/egosandbox"
    redis_url: str = "redis://127.0.0.1:6379/0"
    queue_name: str = "egosandbox:jobs"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20
    infra_required: bool = False
    xai_api_key: str = ""
    xai_base_url: str = "https://api.x.ai/v1"
    xai_model: str = "grok-4.20"
    xai_temperature: float = 0.8
    xai_max_output_tokens: int = 220
    xai_timeout_seconds: int = 60
    xai_image_model: str = "grok-imagine-image"
    xai_image_response_format: str = "b64_json"
    xai_image_timeout_seconds: int = 90
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    r2_public_base_url: str = ""
    r2_region: str = "auto"

    model_config = SettingsConfigDict(env_file=".env", env_prefix="EGOSANDBOX_")

    @property
    def allowed_web_origins(self) -> List[str]:
        configured = [item.strip() for item in self.web_origins.split(",") if item.strip()]
        defaults = [
            self.web_origin,
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        ]
        merged: list[str] = []
        for origin in configured + defaults:
            if origin and origin not in merged:
                merged.append(origin)
        return merged


@lru_cache
def get_settings() -> Settings:
    return Settings()
