from fastapi import APIRouter
from app.api.v1.health import router as health_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.findings import router as findings_router
from app.api.v1.sandbox import router as sandbox_router
from app.api.v1.agent import router as agent_router
from app.api.v1.github import router as github_router
from app.api.v1.repository import router as repository_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.catalog import router as catalog_router
from app.api.v1.projects import router as projects_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["Health"])
api_router.include_router(inventory_router)
api_router.include_router(catalog_router)
api_router.include_router(projects_router)
api_router.include_router(reviews_router, prefix="/reviews", tags=["Reviews"])
api_router.include_router(findings_router, prefix="/findings", tags=["Findings"])
api_router.include_router(sandbox_router, prefix="/sandbox", tags=["Sandbox"])
api_router.include_router(agent_router, prefix="/agent", tags=["Agent Core"])
api_router.include_router(github_router, prefix="/github", tags=["GitHub Integration"])
api_router.include_router(repository_router, prefix="/repository", tags=["Repository Analysis"])
