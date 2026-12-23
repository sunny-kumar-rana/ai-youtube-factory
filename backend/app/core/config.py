
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]

DEFAULT_RSS_FEEDS = [
    "https://www.nasa.gov/blogs/feed/",
    "https://www.sciencedaily.com/rss/all.xml",
    "https://spectrum.ieee.org/feeds/feed.rss",
    "https://publicdomainreview.org/feed/",
]


class Settings(BaseSettings):
    DATABASE_URL: str

    STORAGE_ROOT: Path = PROJECT_ROOT / "storage"
    WORKER_ID: str = "ayf-worker-1"
    WORKER_HEARTBEAT_INTERVAL: int = 15
    WORKER_LEASE_TIMEOUT: int = 90
    WORKER_POLL_INTERVAL: int = 3
    DISCOVERY_RSS_FEEDS: list[str] = DEFAULT_RSS_FEEDS
    RESEARCH_RSS_FEEDS: list[str] = DEFAULT_RSS_FEEDS

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
