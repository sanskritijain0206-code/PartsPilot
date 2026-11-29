import os
from typing import List, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application Settings loaded from environment variables and .env file.
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Core Application
    APP_NAME: str = "PartsPilot"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./partspilot.db"

    # LLM Provider Configuration
    LLM_PROVIDER: str = "gemini"  # gemini, openai, anthropic, mock
    LLM_MODEL: str = "gemini-2.0-flash"
    GEMINI_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None

    # GitHub Integration
    GITHUB_TOKEN: Optional[str] = None

    # Execution & Sandbox Limits
    DOCKER_TIMEOUT_SECONDS: int = 120
    SANDBOX_MAX_MEMORY: str = "2g"
    SANDBOX_MAX_CPUS: float = 2.0
    SANDBOX_WORKSPACE_DIR: str = "./sandbox_runs"

    # Runner Image Configurations
    RUNNER_IMAGE_EMBEDDED: str = "partspilot-runner-embedded:latest"
    RUNNER_IMAGE_PYTHON: str = "partspilot-runner-python:latest"
    RUNNER_IMAGE_NODE: str = "partspilot-runner-node:latest"

    # Agent Analysis Security & Resource Limits
    AGENT_MAX_FILES: int = 500
    AGENT_MAX_FILE_SIZE_BYTES: int = 262144  # 256 KB per file
    AGENT_MAX_README_CHARS: int = 50000
    AGENT_MAX_CLAIMS: int = 50

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


# Global cached settings instance
settings = Settings()
