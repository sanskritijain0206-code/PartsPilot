import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import api_router
from app.config import REPO_ROOT, settings
from app.db.database import init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("partspilot")

FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure database schema exists and clean up reviews interrupted by a restart
    await init_db()
    if settings.AGENT_ENABLED:
        from app.agents.runner import recover_interrupted_reviews

        recovered = await recover_interrupted_reviews()
        if recovered:
            logger.warning("Marked %d interrupted review(s) as FAILED", recovered)
    Path(settings.SANDBOX_WORKSPACE_DIR).mkdir(parents=True, exist_ok=True)
    yield


def create_application() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="PartsPilot: Agentic AI System for Hardware & Software Project Submissions",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.API_PREFIX)

    if (FRONTEND_DIST / "index.html").is_file():
        # Production mode: serve the built React app from the same server
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa(full_path: str):
            candidate = (FRONTEND_DIST / full_path).resolve()
            if full_path and candidate.is_file() and FRONTEND_DIST.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")
    else:

        @app.get("/")
        async def root():
            return {
                "app": settings.APP_NAME,
                "version": "1.0.0",
                "docs": "/docs",
                "health": f"{settings.API_PREFIX}/health",
            }

    return app


app = create_application()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
