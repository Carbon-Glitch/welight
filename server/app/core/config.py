from typing import List

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.runtime_model_config import apply_runtime_model_config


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
    xai_image_model: str = "grok-imagine-image-quality"
    xai_image_response_format: str = "b64_json"
    xai_image_timeout_seconds: int = 90
    doubao_api_key: str = ""
    doubao_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    doubao_chat_model: str = "doubao-seed-2-0-pro-260215"
    doubao_summary_model: str = "doubao-seed-2-0-pro-260215"
    backend_model: str = "deepseek/deepseek-v4-pro"
    doubao_temperature: float = 0.8
    doubao_top_p: float = 0.8
    doubao_frequency_penalty: float = 0.0
    doubao_presence_penalty: float = 0.35
    doubao_thinking: str = "enabled"  # enabled / disabled
    doubao_reasoning_effort: str = ""  # minimal / low / medium / high
    doubao_parallel_tool_calls: bool = False
    doubao_max_output_tokens: int = 1200
    doubao_summary_max_output_tokens: int = 420
    doubao_timeout_seconds: int = 60
    chat_agent_mode: str = "single"
    single_agent_chat_temperature: float = 0.85
    single_agent_chat_top_p: float = 0.9
    single_agent_chat_reasoning_effort: str = "high"
    chat_provider: str = "doubao"
    summary_provider: str = "openrouter"
    minimax_api_key: str = ""
    minimax_base_url: str = "https://api.minimax.io/v1"
    minimax_chat_model: str = "MiniMax-M2-Her"
    minimax_summary_model: str = "MiniMax-M2.7"
    minimax_temperature: float = 0.7
    minimax_max_output_tokens: int = 220
    minimax_summary_max_output_tokens: int = 320
    minimax_timeout_seconds: int = 60
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "deepseek/deepseek-v4-flash"
    openrouter_summary_model: str = "deepseek/deepseek-v4-pro"
    openrouter_temperature: float = 0.6
    openrouter_top_p: float = 0.8
    openrouter_frequency_penalty: float = 0.2
    openrouter_presence_penalty: float = 0.1
    openrouter_parallel_tool_calls: bool = False
    openrouter_max_output_tokens: int = 1000
    openrouter_timeout_seconds: int = 60
    next_step_provider: str = "openrouter"
    next_step_model: str = "deepseek/deepseek-v4-pro"
    recommendation_cache_ttl_seconds: int = 86400
    recommendation_self_consistency_samples: int = 1
    moments_image_generation_enabled: bool = True
    moments_visual_degradation_enabled: bool = True
    moments_max_images_per_post: int = 6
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
    settings = Settings()
    apply_runtime_model_config(settings)
    return settings
