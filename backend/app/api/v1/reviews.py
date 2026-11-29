import logging
import shutil
import tempfile
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.db.models import Review, Finding, BOMRecord, GitHubIssueDraft
from app.schemas.review import (
    ReviewCreate,
    ReviewSummaryResponse,
    ReviewDetailResponse,
    ReviewerDecisionRequest,
    ReviewStatus,
)
from app.schemas.agent import (
    AgentRunRequest,
    AgentRunResponse,
    BOMVerificationSummary,
    ReviewProgressResponse,
    ReviewReportResponse,
)
from app.schemas.finding import FindingResponse
from app.schemas.bom import BOMRecordResponse
from app.schemas.issue import GitHubIssueDraftResponse
from app.services.agent_service import AgentReviewService
from app.services.github_service import GitHubService, GitHubServiceError
from app.services.llm_service import LLMServiceError

logger = logging.getLogger("partspilot.api.reviews")

router = APIRouter()


@router.post("", response_model=ReviewSummaryResponse, status_code=status.HTTP_201_CREATED)
async def create_review(payload: ReviewCreate, db: AsyncSession = Depends(get_db)):
    """
    Submits a new repository for evaluation.
    Creates a new Review record.
    """
    new_review = Review(
        repo_url=str(payload.repo_url),
        commit_sha=payload.commit_sha,
        status=ReviewStatus.PENDING.value,
    )
    db.add(new_review)
    await db.commit()
    await db.refresh(new_review)

    return ReviewSummaryResponse(
        id=new_review.id,
        repo_url=new_review.repo_url,
        commit_sha=new_review.commit_sha,
        status=new_review.status,
        project_type=new_review.project_type,
        build_status=new_review.build_status,
        test_status=new_review.test_status,
        verdict=new_review.verdict,
        verdict_summary=new_review.verdict_summary,
        findings_count=0,
        created_at=new_review.created_at,
        updated_at=new_review.updated_at,
    )


@router.get("", response_model=List[ReviewSummaryResponse])
async def list_reviews(
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    """Lists recent repository reviews with summary metrics."""
    query = (
        select(Review)
        .options(selectinload(Review.findings))
        .order_by(desc(Review.created_at))
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(query)
    reviews = result.scalars().all()

    summaries = []
    for r in reviews:
        summaries.append(
            ReviewSummaryResponse(
                id=r.id,
                repo_url=r.repo_url,
                commit_sha=r.commit_sha,
                status=r.status,
                project_type=r.project_type,
                build_status=r.build_status,
                test_status=r.test_status,
                verdict=r.verdict,
                verdict_summary=r.verdict_summary,
                findings_count=len(r.findings),
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
        )
    return summaries


@router.get("/{review_id}", response_model=ReviewDetailResponse)
async def get_review_detail(review_id: str, db: AsyncSession = Depends(get_db)):
    """Retrieves full details of a specific review."""
    query = (
        select(Review)
        .options(
            selectinload(Review.findings),
            selectinload(Review.logs),
            selectinload(Review.bom_records),
            selectinload(Review.issue_drafts),
        )
        .where(Review.id == review_id)
    )
    result = await db.execute(query)
    review = result.scalar_one_or_none()

    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with id '{review_id}' not found.",
        )
    return review


@router.post("/{review_id}/start", response_model=AgentRunResponse)
async def start_review(
    review_id: str,
    payload: Optional[AgentRunRequest] = None,
    db: AsyncSession = Depends(get_db),
):
    """
    Starts the full review execution workflow.
    Clones remote GitHub repositories or points to local directories,
    then triggers the 7-node LangGraph agent core.
    """
    query = select(Review).where(Review.id == review_id)
    result = await db.execute(query)
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with id '{review_id}' not found.",
        )

    target_path = review.repo_url
    temp_dir = None

    if target_path.startswith(("http://", "https://")):
        review.status = ReviewStatus.CLONING.value
        await db.commit()
        await db.refresh(review)

        gh_service = GitHubService()
        try:
            temp_dir = tempfile.mkdtemp(prefix="partspilot_repo_")
            cloned_dir = gh_service.clone_repository(
                repo_url=target_path,
                destination_dir=Path(temp_dir),
            )
            target_path = str(cloned_dir)
        except Exception as exc:
            review.status = ReviewStatus.FAILED.value
            review.error_message = f"Cloning repository failed: {exc}"
            await db.commit()
            if temp_dir and Path(temp_dir).exists():
                shutil.rmtree(temp_dir, ignore_errors=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Failed to clone repository: {exc}",
            )

    service = AgentReviewService()
    try:
        req = payload or AgentRunRequest()
        return await service.run_review_workflow(
            db=db,
            review_id=review_id,
            repo_path=target_path,
            request=req,
        )
    except LLMServiceError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        logger.exception("Review execution failed for %s", review_id)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Workflow failed: {exc}")
    finally:
        if temp_dir and Path(temp_dir).exists():
            shutil.rmtree(temp_dir, ignore_errors=True)


@router.post("/{review_id}/cancel")
async def cancel_review(review_id: str, db: AsyncSession = Depends(get_db)):
    """Cancels an in-progress review."""
    query = select(Review).where(Review.id == review_id)
    result = await db.execute(query)
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with id '{review_id}' not found.",
        )

    terminal_statuses = [
        ReviewStatus.AWAITING_REVIEWER.value,
        ReviewStatus.APPROVED.value,
        ReviewStatus.REJECTED.value,
        ReviewStatus.PUBLISHED.value,
    ]
    if review.status in terminal_statuses:
        return {"review_id": review_id, "status": review.status, "message": "Review has already concluded."}

    review.status = ReviewStatus.FAILED.value
    review.error_message = "Review was cancelled by reviewer."
    await db.commit()
    return {"review_id": review_id, "status": review.status, "message": "Review cancelled successfully."}


@router.get("/{review_id}/progress", response_model=ReviewProgressResponse)
async def get_review_progress(review_id: str, db: AsyncSession = Depends(get_db)):
    """Pollable live progress endpoint for the review workspace."""
    service = AgentReviewService()
    try:
        return await service.get_review_progress(db=db, review_id=review_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/{review_id}/report", response_model=ReviewReportResponse)
async def get_review_report(review_id: str, db: AsyncSession = Depends(get_db)):
    """Returns the comprehensive synthesized final report for a completed review."""
    service = AgentReviewService()
    try:
        return await service.get_review_report(db=db, review_id=review_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@router.get("/{review_id}/findings", response_model=List[FindingResponse])
async def list_review_findings(
    review_id: str,
    severity: Optional[str] = Query(None, description="Filter by severity: LOW, MEDIUM, HIGH, CRITICAL"),
    category: Optional[str] = Query(None, description="Filter by category"),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves all findings for a review with optional severity and category filtering."""
    query = select(Finding).where(Finding.review_id == review_id)
    if severity:
        query = query.where(Finding.severity == severity.upper())
    if category:
        query = query.where(Finding.category == category.upper())
    query = query.order_by(Finding.created_at)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{review_id}/bom", response_model=List[BOMRecordResponse])
async def list_review_bom(review_id: str, db: AsyncSession = Depends(get_db)):
    """Retrieves all bill of materials records verified for this review."""
    query = select(BOMRecord).where(BOMRecord.review_id == review_id).order_by(BOMRecord.created_at)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{review_id}/bom/verification", response_model=BOMVerificationSummary)
async def get_bom_verification_summary(review_id: str, db: AsyncSession = Depends(get_db)):
    """Returns the full hardware BOM verification summary with mismatch details."""
    query = select(Review).where(Review.id == review_id)
    result = await db.execute(query)
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Review with id '{review_id}' not found.")

    raw_bom = (review.raw_metadata or {}).get("agent_workflow", {}).get("bom_summary")
    if not raw_bom:
        return BOMVerificationSummary(
            total_components=0,
            verified_count=0,
            mismatched_count=0,
            not_found_count=0,
            needs_manual_count=0,
            items=[],
            source_files=[],
        )
    return BOMVerificationSummary.model_validate(raw_bom)


@router.get("/{review_id}/github/drafts", response_model=List[GitHubIssueDraftResponse])
async def list_review_issue_drafts(review_id: str, db: AsyncSession = Depends(get_db)):
    """Retrieves all drafted GitHub issues awaiting human approval."""
    query = (
        select(GitHubIssueDraft)
        .where(GitHubIssueDraft.review_id == review_id)
        .order_by(GitHubIssueDraft.created_at)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/{review_id}/github/drafts", response_model=List[GitHubIssueDraftResponse])
async def generate_review_issue_drafts(review_id: str, db: AsyncSession = Depends(get_db)):
    """Generates issue drafts for high-severity or contradicted findings if not already present."""
    query = (
        select(Review)
        .options(selectinload(Review.issue_drafts), selectinload(Review.findings))
        .where(Review.id == review_id)
    )
    result = await db.execute(query)
    review = result.scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Review with id '{review_id}' not found.")

    if review.issue_drafts:
        return review.issue_drafts

    created: List[GitHubIssueDraft] = []
    for f in review.findings:
        if f.severity in ["HIGH", "CRITICAL"]:
            draft = GitHubIssueDraft(
                review_id=review.id,
                title=f"[PartsPilot] Discrepancy: {f.title}",
                body=(
                    f"## Issue Description\n{f.description}\n\n"
                    f"**Severity:** {f.severity}\n"
                    f"**Evidence:**\n{f.evidence or 'None'}\n\n"
                    f"**Recommended Fix:**\nReview component usage or code implementation."
                ),
                labels=["partspilot", "bug", f"severity:{f.severity.lower()}"],
                published=False,
            )
            db.add(draft)
            created.append(draft)

    if created:
        await db.commit()
        for d in created:
            await db.refresh(d)
        return created
    return []


@router.post("/{review_id}/decision", response_model=ReviewDetailResponse)
async def submit_reviewer_decision(
    review_id: str,
    payload: ReviewerDecisionRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Human-in-the-Loop checkpoint: Reviewer approves, rejects, or requests changes.
    """
    query = (
        select(Review)
        .options(
            selectinload(Review.findings),
            selectinload(Review.logs),
            selectinload(Review.bom_records),
            selectinload(Review.issue_drafts),
        )
        .where(Review.id == review_id)
    )
    result = await db.execute(query)
    review = result.scalar_one_or_none()

    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with id '{review_id}' not found.",
        )

    decision = payload.action.upper()
    if decision == "APPROVE":
        review.status = ReviewStatus.APPROVED.value
    elif decision == "REJECT":
        review.status = ReviewStatus.REJECTED.value
    else:
        review.status = ReviewStatus.AWAITING_REVIEWER.value

    if payload.notes:
        existing_report = review.justification_report or ""
        review.justification_report = f"{existing_report}\n\n### Reviewer Notes\n{payload.notes}".strip()

    await db.commit()
    await db.refresh(review)
    return review


@router.delete("/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(review_id: str, db: AsyncSession = Depends(get_db)):
    """Deletes a review and all associated child entities."""
    query = select(Review).where(Review.id == review_id)
    result = await db.execute(query)
    review = result.scalar_one_or_none()

    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review with id '{review_id}' not found.",
        )

    await db.delete(review)
    await db.commit()
    return None
