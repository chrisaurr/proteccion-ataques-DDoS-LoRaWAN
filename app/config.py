"""
Configuration settings for the webhook application
"""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings"""

    # Redis configuration
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0

    # Rate limiting configuration
    MAX_REQUESTS_PER_WINDOW: int = 15  # Max requests per device
    WINDOW_SECONDS: int = 600  # 10 minutes
    BLOCK_DURATION_SECONDS: int = 900  # 15 minutes block

    # Global circuit breaker
    GLOBAL_MAX_RPS: int = 100  # Max requests per second globally

    # Application
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()