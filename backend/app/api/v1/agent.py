from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import Review
from app.schemas.agent import (
    AgentRunRequest,
    AgentRunResponse,
    ReviewClaimsResponse,
)
from app.services.agent_service import AgentReviewService
from app.services.llm_service import LLMServiceError

router = APIRouter()


@router.post("/reviews/{review_id}/analyze", response_model=AgentRunResponse)
async def run_agent_review(
    review_id: str,
    payload: Optional[AgentRunRequest] = None,
    repo_path_override: Optional[str] = Query(
        None,
        description="Local repository directory path to analyze",
    ),
    db: AsyncSession = Depends(get_db),
):
    """
    Executes the Phase 3 LangGraph Agent Core workflow:
    Repository Analyzer -> README Claim Extractor -> Code Evidence Analyzer -> Review Coordinator.
    Persists structured findings (PENDING human approval) and execution traces.
    """
    query = select(Review).where(Review.id == review_id)
    result = await db.execute(query)
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with id '{review_id}' not found.",
        )

    target_path = repo_path_override if repo_path_override else review.repo_url

    service = AgentReviewService()
    try:
        return await service.run_review_workflow(
            db=db,
            review_id=review_id,
            repo_path=target_path,
            request=payload,
        )
    except LLMServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent workflow execution error: {exc}",
        )


@router.get("/reviews/{review_id}/claims", response_model=ReviewClaimsResponse)
async def get_review_claims_and_evidence(
    review_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Returns repository inventory, extracted README claims, code evidence
    evaluations, and LangGraph node traces for a review.
    """
    service = AgentReviewService()
    try:
        return await service.get_review_claims_audit(db=db, review_id=review_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )
