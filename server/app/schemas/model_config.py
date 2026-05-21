from __future__ import annotations

from pydantic import BaseModel, Field


class ModelConfigResponse(BaseModel):
    chat_agent_mode: str = "single"
    chat_provider: str
    chat_model: str
    summary_provider: str
    summary_model: str
    backend_model: str
    image_provider: str
    image_model: str
    doubao_api_key: str = Field(default="", description="Masked if present")
    xai_api_key: str = Field(default="", description="Masked if present")
    minimax_api_key: str = Field(default="", description="Masked if present")
    openrouter_api_key: str = Field(default="", description="Masked if present")


class UpdateModelConfigRequest(BaseModel):
    chat_agent_mode: str | None = None
    chat_provider: str | None = None
    chat_model: str | None = None
    summary_provider: str | None = None
    summary_model: str | None = None
    backend_model: str | None = None
    image_provider: str | None = None
    image_model: str | None = None
    doubao_api_key: str | None = None
    xai_api_key: str | None = None
    minimax_api_key: str | None = None
    openrouter_api_key: str | None = None
