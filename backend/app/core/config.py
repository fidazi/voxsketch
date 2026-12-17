from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "VoxSketch API"
    environment: str = "development"
    debug: bool = False
    api_prefix: str = "/api"
    database_url: str = "postgresql+psycopg://voxsketch:voxsketch_dev@localhost:5432/voxsketch"
    cors_origins: list[str] = ["http://localhost:5173"]
    storage_root: str = "storage"
    mock_mode: bool = True
    max_audio_bytes: int = 25 * 1024 * 1024
    min_audio_bytes: int = 512
    ffmpeg_binary: str = "ffmpeg"
    ffmpeg_timeout_seconds: int = Field(default=90, ge=5, le=600)
    whisper_model: str = "base"
    whisper_device: str = "cpu"
    # Retained for compatibility with older .env files; local Whisper uses FP32.
    whisper_compute_type: str = "float32"
    whisper_language: str | None = None
    attribute_extractor: Literal["auto", "ai", "rules"] = "auto"
    attribute_ai_model_id: str = Field(default="Qwen/Qwen2.5-0.5B-Instruct", min_length=1)
    attribute_ai_device: str = "cpu"
    attribute_ai_max_input_tokens: int = Field(default=4096, ge=256, le=24576)
    attribute_ai_max_new_tokens: int = Field(default=700, ge=1, le=8192)
    attribute_ai_fallback_to_rules: bool = True
    diffusion_model_id: str = "stable-diffusion-v1-5/stable-diffusion-v1-5"
    diffusion_device: str = "cpu"
    diffusion_dtype: str = "float32"
    diffusion_height: int = 512
    diffusion_width: int = 512
    diffusion_steps: int = 25
    diffusion_guidance_scale: float = Field(default=8.5, ge=1, le=20)
    secret_key: str = "development-only-change-me"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip().startswith("["):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def storage_path(self) -> Path:
        return Path(self.storage_root).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
