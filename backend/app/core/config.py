from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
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
    whisper_model: str = "base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    diffusion_model_id: str = "stable-diffusion-v1-5/stable-diffusion-v1-5"
    diffusion_device: str = "cpu"
    diffusion_dtype: str = "float32"
    diffusion_height: int = 512
    diffusion_width: int = 512
    diffusion_steps: int = 25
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
