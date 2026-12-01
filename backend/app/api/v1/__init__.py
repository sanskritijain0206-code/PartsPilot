from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.findings import router as findings_router
from app.api.v1.health import router as health_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.sandbox import router as sandbox_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["Health"])
api_router.include_router(auth_router, prefix="/auth", tags=["Auth"])
api_router.include_router(reviews_router, prefix="/reviews", tags=["Reviews"])
api_router.include_router(findings_router, prefix="/findings", tags=["Findings"])
api_router.include_router(sandbox_router, prefix="/sandbox", tags=["Sandbox"])
api_router.include_router(integrations_router, prefix="/integrations", tags=["Integrations (n8n)"])
