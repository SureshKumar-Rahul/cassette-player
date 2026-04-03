"""Application settings loaded from environment variables / .env file."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "sqlite:///./cassette.db"
    ollama_url: str = "http://localhost:11434/v1"
    upload_dir: str = "data/uploads"


settings = AppSettings()
