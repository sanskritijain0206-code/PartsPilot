import docker
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.database import get_db

router = APIRouter()

RUNNER_IMAGES = [
    "partspilot-runner-python:latest",
    "partspilot-runner-node:latest",
    "partspilot-runner-embedded:latest",
]


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    System health probe: database, Docker daemon, sandbox runner images, LLM and GitHub configuration.
    Never returns secrets, only whether they are configured.
    """
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    docker_status = "unknown"
    images = {name: False for name in RUNNER_IMAGES}
    try:
        client = docker.from_env()
        docker_status = "ok" if client.ping() else "unreachable"
        for name in RUNNER_IMAGES:
            try:
                client.images.get(name)
                images[name] = True
            except Exception:
                images[name] = False
    except Exception as e:
        docker_status = f"unavailable: {str(e)[:200]}"

    return {
        "status": "healthy" if db_status == "ok" else "degraded",
        "app_name": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "database": db_status,
        "docker": docker_status,
        "runner_images": images,
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": settings.LLM_MODEL,
        "llm_ready": settings.llm_enabled,
        "github_token_configured": settings.github_enabled,
        "agent_enabled": settings.AGENT_ENABLED,
        "n8n_webhook_configured": settings.n8n_enabled,
    }
