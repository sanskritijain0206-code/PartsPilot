from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.db.models import Review, Finding, ExecutionLog, BOMRecord, GitHubIssueDraft
from app.schemas.review import (
    ReviewCreate,
    ReviewSummaryResponse,
    ReviewDetailResponse,
    ReviewerDecisionRequest,
    ReviewStatus,
)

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
    db: AsyncSession = Depends(get_db)
):
    """
    Lists recent repository reviews with summary metrics.
    """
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
    """
    Retrieves full details of a specific review, including all logs, findings,
    BOM records, and draft issues.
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

    return review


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
    """
    Deletes a review and all associated child entities.
    """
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
