import logging
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("partspilot.config")

# backend/app/config.py -> repository root is two levels above backend/
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INSECURE_DEFAULT_SECRET = "dev-insecure-secret-change-me"


class Settings(BaseSettings):
    """
    Application settings, loaded from environment variables and a `.env` file.
    The `.env` file may live in the repository root or in `backend/`.
    """

    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Core application
    APP_NAME: str = "PartsPilot"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./partspilot.db"

    # Authentication
    SECRET_KEY: str = INSECURE_DEFAULT_SECRET
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    # LLM provider: "gemini" uses Google Gemini, "mock" uses built-in heuristics (no API key needed)
    LLM_PROVIDER: str = "gemini"
    LLM_MODEL: str = "gemini-3.8-flash"
    # Used automatically when LLM_MODEL is overloaded (HTTP 503/429)
    LLM_FALLBACK_MODEL: Optional[str] = "gemini-3.5-flash-lite"
    GEMINI_API_KEY: Optional[str] = None
    LLM_TIMEOUT_SECONDS: int = 60
    LLM_MAX_CALLS_PER_REVIEW: int = 30

    # GitHub integration (used only to post approved issues; never committed)
    GITHUB_TOKEN: Optional[str] = None

    # n8n integration (intake + notifications). Leave N8N_WEBHOOK_URL empty to turn notifications off.
    N8N_WEBHOOK_URL: Optional[str] = None
    N8N_WEBHOOK_TOKEN: Optional[str] = None
    APP_BASE_URL: str = "http://localhost:8000"

    # Agent behaviour
    AGENT_ENABLED: bool = True
    MAX_CONCURRENT_REVIEWS: int = 2
    MAX_STEP_RETRIES: int = 2
    CLONE_TIMEOUT_SECONDS: int = 120
    MAX_REPO_SIZE_MB: int = 200
    SAMPLE_PROJECTS_DIR: str = str(REPO_ROOT / "sample_projects")

    # Execution & sandbox limits
    DOCKER_TIMEOUT_SECONDS: int = 120
    SANDBOX_SETUP_TIMEOUT_SECONDS: int = 300
    SANDBOX_ALLOW_DEPENDENCY_INSTALL: bool = True
    SANDBOX_MAX_MEMORY: str = "2g"
    SANDBOX_MAX_CPUS: float = 2.0
    SANDBOX_WORKSPACE_DIR: str = "./sandbox_runs"

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def llm_enabled(self) -> bool:
        return self.LLM_PROVIDER.lower() == "gemini" and bool(self.GEMINI_API_KEY)

    @property
    def n8n_enabled(self) -> bool:
        return bool(self.N8N_WEBHOOK_URL)

    @property
    def github_enabled(self) -> bool:
        return bool(self.GITHUB_TOKEN)


# Global settings instance
settings = Settings()

if settings.SECRET_KEY == INSECURE_DEFAULT_SECRET and settings.ENVIRONMENT != "development":
    logger.warning("SECRET_KEY is using the insecure default. Set SECRET_KEY in your .env file.")
