from typing import List

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.runner import is_review_running, start_review
from app.agents.tools.repo import list_samples, parse_repo_url
from app.auth.deps import get_current_user
from app.config import settings
from app.db.database import get_db
from app.db.models import Review, User
from app.schemas.review import (
    PublishResponse,
    ReviewCreate,
    ReviewDetailResponse,
    ReviewerDecisionRequest,
    ReviewStatus,
    ReviewSummaryResponse,
    SampleProject,
)
from app.services.github_service import GitHubPublishError, publish_review
from app.services.notify import notify_review
from app.services.report import build_markdown_report
from app.agents.runner import session_factory

router = APIRouter()

ACTIVE_STATUSES = {
    ReviewStatus.PENDING.value,
    ReviewStatus.CLONING.value,
    ReviewStatus.ANALYZING.value,
    ReviewStatus.BUILDING.value,
    ReviewStatus.TESTING.value,
    ReviewStatus.AUDITING.value,
}


def _summary(r: Review) -> ReviewSummaryResponse:
    return ReviewSummaryResponse(
        id=r.id,
        repo_url=r.repo_url,
        commit_sha=r.commit_sha,
        status=r.status,
        project_type=r.project_type,
        build_status=r.build_status,
        test_status=r.test_status,
        verdict=r.verdict,
        verdict_summary=r.verdict_summary,
        current_step=r.current_step,
        error_message=r.error_message,
        submitter_name=r.submitter_name,
        submitter_email=r.submitter_email,
        source=r.source or "web",
        findings_count=len(r.findings),
        pending_count=sum(1 for f in r.findings if f.reviewer_status == "PENDING"),
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


async def get_owned_review(db: AsyncSession, review_id: str, user: User) -> Review:
    query = (
        select(Review)
        .options(
            selectinload(Review.findings),
            selectinload(Review.logs),
            selectinload(Review.bom_records),
            selectinload(Review.issue_drafts),
            selectinload(Review.events),
        )
        .where(Review.id == review_id, Review.owner_id == user.id)
        .execution_options(populate_existing=True)
    )
    review = (await db.execute(query)).scalar_one_or_none()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Review with id '{review_id}' not found.")
    return review


@router.get("/samples", response_model=List[SampleProject])
async def get_sample_projects(user: User = Depends(get_current_user)):
    """Bundled sample repositories that can be reviewed without internet access (good for demos)."""
    return list_samples()


@router.post("", response_model=ReviewSummaryResponse, status_code=status.HTTP_201_CREATED)
async def create_review(
    payload: ReviewCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    user_agent: str | None = Header(default=None, alias="User-Agent"),
):
    """
    Submits a repository for review and starts the agent in the background.
    Also used by the n8n intake workflow (authenticated with an X-API-Key).
    """
    try:
        ref = parse_repo_url(payload.repo_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))

    review = Review(
        owner_id=user.id,
        repo_url=ref.url,
        commit_sha=(payload.commit_sha or "").strip() or None,
        status=ReviewStatus.PENDING.value,
        rubric=(payload.rubric or "").strip() or user.rubric,
        submitter_name=(payload.submitter_name or "").strip() or None,
        submitter_email=payload.submitter_email,
        source=("n8n" if "n8n" in (user_agent or "").lower() else "api") if x_api_key else "web",
    )
    db.add(review)
    await db.commit()
    review = await get_owned_review(db, review.id, user)

    if settings.AGENT_ENABLED:
        start_review(review.id)
    return _summary(review)


@router.get("", response_model=List[ReviewSummaryResponse])
async def list_reviews(
    skip: int = 0,
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Lists the signed-in reviewer's reviews, newest first."""
    limit = max(1, min(limit, 200))
    query = (
        select(Review)
        .options(selectinload(Review.findings))
        .where(Review.owner_id == user.id)
        .order_by(desc(Review.created_at))
        .offset(max(skip, 0))
        .limit(limit)
    )
    reviews = (await db.execute(query)).scalars().all()
    return [_summary(r) for r in reviews]


@router.get("/{review_id}", response_model=ReviewDetailResponse)
async def get_review_detail(
    review_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Full review: agent timeline, findings, logs, BOM comparison and drafted issues."""
    return await get_owned_review(db, review_id, user)


@router.post("/{review_id}/rerun", response_model=ReviewSummaryResponse)
async def rerun_review(
    review_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Discards previous results and runs the agent again on the same repository."""
    review = await get_owned_review(db, review_id, user)
    if is_review_running(review.id) or review.status in ACTIVE_STATUSES - {ReviewStatus.PENDING.value}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This review is still running.")
    if review.status == ReviewStatus.PUBLISHED.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Published reviews can't be re-run.")

    review.findings.clear()
    review.logs.clear()
    review.bom_records.clear()
    review.issue_drafts.clear()
    review.events.clear()
    for attr in ("project_type", "verdict", "verdict_summary", "justification_report", "error_message", "current_step"):
        setattr(review, attr, None)
    review.build_status = "PENDING"
    review.test_status = "PENDING"
    review.raw_metadata = {}
    review.rubric = user.rubric if not review.rubric else review.rubric
    review.status = ReviewStatus.PENDING.value
    await db.commit()

    if settings.AGENT_ENABLED:
        start_review(review.id)
    review = await get_owned_review(db, review_id, user)
    return _summary(review)


@router.post("/{review_id}/decision", response_model=ReviewDetailResponse)
async def submit_reviewer_decision(
    review_id: str,
    payload: ReviewerDecisionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Human-in-the-loop checkpoint: approve, reject or reopen the whole review (optionally overriding the verdict)."""
    review = await get_owned_review(db, review_id, user)
    if review.status in ACTIVE_STATUSES:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Wait for the agent to finish first.")
    if review.status == ReviewStatus.PUBLISHED.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This review was already published.")

    decision = payload.action.upper()
    if decision == "APPROVE":
        review.status = ReviewStatus.APPROVED.value
    elif decision == "REJECT":
        review.status = ReviewStatus.REJECTED.value
    elif decision == "REQUEST_CHANGES":
        review.status = ReviewStatus.AWAITING_REVIEWER.value
    else:
        raise HTTPException(status_code=422, detail="action must be APPROVE, REJECT or REQUEST_CHANGES.")

    if payload.verdict is not None:
        review.verdict = payload.verdict.value
    if payload.notes:
        existing_report = review.justification_report or ""
        review.justification_report = f"{existing_report}\n\n### Reviewer Notes\n{payload.notes.strip()}".strip()

    await db.commit()
    if decision == "APPROVE":
        # Tell the student the result right away (n8n email); GitHub issues follow only if the reviewer publishes
        await notify_review(session_factory(), review.id, "review.approved",
                            extra={"reviewer_notes": (payload.notes or "").strip()})
    return await get_owned_review(db, review_id, user)


@router.post("/{review_id}/publish", response_model=PublishResponse)
async def publish_review_to_github(
    review_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Opens a GitHub issue for every approved finding and posts the review note. Requires an approved review."""
    review = await get_owned_review(db, review_id, user)
    if review.status not in (ReviewStatus.APPROVED.value, ReviewStatus.PUBLISHED.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approve the review first. Nothing is posted to GitHub without reviewer approval.",
        )
    try:
        result = await publish_review(db, review)
    except GitHubPublishError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if result.published and not result.failed:
        issues = [{"title": p.title, "url": p.url or "", "kind": p.kind} for p in result.published]
        await notify_review(session_factory(), review.id, "review.published", issues)
    return result


@router.get("/{review_id}/report", response_class=PlainTextResponse)
async def download_report(
    review_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Markdown report with verdict, justification and every finding (verified vs suggested)."""
    review = await get_owned_review(db, review_id, user)
    report = build_markdown_report(review)
    filename = f"partspilot-review-{review.id[:8]}.md"
    return PlainTextResponse(
        report,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_review(
    review_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Deletes a review and everything attached to it."""
    review = await get_owned_review(db, review_id, user)
    if is_review_running(review.id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This review is still running.")
    await db.delete(review)
    await db.commit()
    return None
