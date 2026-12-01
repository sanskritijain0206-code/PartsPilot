from pathlib import Path
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.agents.tools.repo import is_inside, parse_repo_url, samples_dir
from app.auth.deps import get_current_user
from app.config import settings
from app.db.database import get_db
from app.db.models import Review, ExecutionLog, User
from app.schemas.sandbox import (
    ProjectDetectionResponse,
    ExecuteReviewRequest,
    SandboxExecutionReport,
)
from app.schemas.review import ExecutionLogResponse
from app.services.sandbox_service import SandboxService

router = APIRouter()


class DetectPathRequest(BaseModel):
    path: str = Field(..., description="Server path (inside sample_projects/ or the sandbox workspace) to inspect")


def _allowed_path(raw: str) -> Path:
    """Only bundled samples and the agent's own workspace may be inspected; never arbitrary server paths."""
    path = Path(raw)
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Path '{raw}' does not exist on server.",
        )
    roots = [samples_dir(), Path(settings.SANDBOX_WORKSPACE_DIR).resolve()]
    if not any(is_inside(root, path) for root in roots):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only sample projects and the PartsPilot workspace can be inspected.",
        )
    return path.resolve()


@router.post("/detect", response_model=ProjectDetectionResponse)
async def detect_repository_technology(payload: DetectPathRequest, user: User = Depends(get_current_user)):
    """
    Analyzes a directory to determine programming language, build system,
    test framework, and recommended runner image.
    """
    repo_path = _allowed_path(payload.path)
    return SandboxService(runner=_NoDockerRunner()).detect_repository(repo_path)


class _NoDockerRunner:
    """Detection doesn't need Docker; avoid connecting to the daemon."""

    is_available = False


@router.post("/reviews/{review_id}/execute", response_model=SandboxExecutionReport)
async def execute_review_in_sandbox(
    review_id: str,
    payload: Optional[ExecuteReviewRequest] = None,
    repo_path_override: Optional[str] = Query(None, description="Optional sample/workspace path override for testing/demo"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Executes build and test phases inside isolated, hardened Docker containers.
    Enforces network_mode='none', resource constraints, and captures raw execution logs.
    """
    service = SandboxService()
    if not service.runner.is_available:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker daemon is not available on host. Container execution cannot proceed.",
        )

    review = (
        await db.execute(select(Review).where(Review.id == review_id, Review.owner_id == user.id))
    ).scalar_one_or_none()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with id '{review_id}' not found.",
        )

    # Determine local repo path: explicit override, or the bundled sample referenced by the review
    if repo_path_override:
        target_path = _allowed_path(repo_path_override)
    else:
        try:
            ref = parse_repo_url(review.repo_url)
        except ValueError:
            ref = None
        if ref is None or ref.local_path is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Repository source code is not available locally. Use the review agent (POST /reviews) instead.",
            )
        target_path = ref.local_path

    try:
        report = await service.execute_review(
            db=db,
            review_id=review_id,
            repo_path=target_path,
            request=payload,
        )
        return report
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Sandbox execution error: {str(e)}",
        )


@router.get("/reviews/{review_id}/logs", response_model=List[ExecutionLogResponse])
async def get_review_execution_logs(
    review_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieves execution logs for a review, including stage, stdout, stderr,
    exit codes, and environment failure flags.
    """
    query = (
        select(ExecutionLog)
        .join(Review, Review.id == ExecutionLog.review_id)
        .where(ExecutionLog.review_id == review_id, Review.owner_id == user.id)
        .order_by(ExecutionLog.created_at.asc())
    )
    result = await db.execute(query)
    logs = result.scalars().all()
    return logs
