"""
Configuration settings loaded from environment variables.
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # MongoDB
    mongo_url: str = "mongodb://mongo:27017"
    mongo_db: str = "ims_signals"
    mongo_collection: str = "raw_signals"

    # PostgreSQL
    postgres_url: str = "postgresql+asyncpg://ims_user:ims_pass@postgres:5432/ims_db"

    # Redis
    redis_url: str = "redis://redis:6379"

    # Ingestion
    max_queue_size: int = 100_000          # In-memory buffer cap
    debounce_window_seconds: int = 10      # Debounce window per component
    debounce_threshold: int = 100          # Signals before creating work item
    rate_limit_per_second: int = 15_000   # Max signals/sec from single client

    # Worker
    worker_batch_size: int = 200           # Batch flush size
    worker_flush_interval: float = 0.5    # Seconds between flushes

    class Config:
        env_file = ".env"


settings = Settings()
