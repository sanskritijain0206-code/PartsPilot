from pathlib import Path
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.db.models import Review, ExecutionLog
from app.schemas.sandbox import (
    ProjectDetectionResponse,
    ExecuteReviewRequest,
    SandboxExecutionReport,
)
from app.schemas.review import ExecutionLogResponse
from app.services.sandbox_service import SandboxService

router = APIRouter()


class DetectPathRequest(BaseModel):
    path: str = Field(..., description="Local path to repository directory for technology inspection")


@router.post("/detect", response_model=ProjectDetectionResponse)
async def detect_repository_technology(payload: DetectPathRequest):
    """
    Analyzes a directory to determine programming language, build system,
    test framework, and recommended runner image.
    """
    service = SandboxService()
    repo_path = Path(payload.path)
    if not repo_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Path '{payload.path}' does not exist on server.",
        )
    return service.detect_repository(repo_path)


@router.post("/reviews/{review_id}/execute", response_model=SandboxExecutionReport)
async def execute_review_in_sandbox(
    review_id: str,
    payload: Optional[ExecuteReviewRequest] = None,
    repo_path_override: Optional[str] = Query(None, description="Optional local path override for testing/demo"),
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

    # Determine local repo path (either override or sample project path)
    target_path = Path(repo_path_override) if repo_path_override else None
    if target_path is None or not target_path.exists():
        # Fallback to sample or check if repo_url is a local path
        query = select(Review).where(Review.id == review_id)
        result = await db.execute(query)
        review = result.scalar_one_or_none()
        if not review:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Review with id '{review_id}' not found.",
            )

        if Path(review.repo_url).exists():
            target_path = Path(review.repo_url)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Repository source code is not cloned locally. Pass 'repo_path_override' or ensure repo directory exists.",
            )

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
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieves execution logs for a review, including stage, stdout, stderr,
    exit codes, and environment failure flags.
    """
    query = (
        select(ExecutionLog)
        .where(ExecutionLog.review_id == review_id)
        .order_by(ExecutionLog.created_at.asc())
    )
    result = await db.execute(query)
    logs = result.scalars().all()
    return logs
