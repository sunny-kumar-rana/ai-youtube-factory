
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    DATABASE_URL: str

    STORAGE_ROOT: Path = PROJECT_ROOT / "storage"
    WORKER_ID: str = "ayf-worker-1"
    WORKER_HEARTBEAT_INTERVAL: int = 15
    WORKER_LEASE_TIMEOUT: int = 90
    WORKER_POLL_INTERVAL: int = 3
    PIPER_BINARY: str | None = None
    PIPER_MODEL: str | None = None
    PIPER_CONFIG: str | None = None
    PIPER_VOICE: str = "default"
    ESPEAK_VOICE: str = "en-us"
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = ""
    OLLAMA_TIMEOUT_SECONDS: int = 900

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
