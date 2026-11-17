import docker
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.db.database import get_db
from app.config import settings

router = APIRouter()


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """
    System health probe.
    Verifies database connectivity and Docker daemon availability.
    """
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    docker_status = "unknown"
    try:
        client = docker.from_env()
        ping_res = client.ping()
        docker_status = "ok" if ping_res else "unreachable"
    except Exception as e:
        docker_status = f"unavailable: {str(e)}"

    return {
        "status": "healthy" if db_status == "ok" else "degraded",
        "app_name": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "database": db_status,
        "docker": docker_status,
        "llm_provider": settings.LLM_PROVIDER,
        "llm_model": settings.LLM_MODEL,
        "github_token_configured": bool(settings.GITHUB_TOKEN),
    }
