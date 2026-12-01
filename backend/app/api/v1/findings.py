from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.db.models import Finding, GitHubIssueDraft, Review, User
from app.schemas.finding import FindingResponse, FindingUpdate, ReviewerStatus
from app.services.report import issue_body_for_finding

router = APIRouter()

EDITABLE_REVIEW_STATUSES = {"AWAITING_REVIEWER", "APPROVED", "REJECTED", "FAILED"}


async def _get_owned_finding(db: AsyncSession, finding_id: str, user: User) -> Finding:
    query = (
        select(Finding)
        .join(Review, Review.id == Finding.review_id)
        .where(Finding.id == finding_id, Review.owner_id == user.id)
    )
    finding = (await db.execute(query)).scalar_one_or_none()
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Finding with id '{finding_id}' not found.")
    return finding


@router.get("/{finding_id}", response_model=FindingResponse)
async def get_finding(finding_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Retrieves a single finding."""
    return await _get_owned_finding(db, finding_id, user)


@router.patch("/{finding_id}", response_model=FindingResponse)
async def update_finding(
    finding_id: str,
    payload: FindingUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Reviewer moderation: approve, reject (drop) or edit a finding.
    Editing the title, description or severity marks the finding MODIFIED and updates its draft issue.
    """
    finding = await _get_owned_finding(db, finding_id, user)
    review = await db.get(Review, finding.review_id)
    if review is not None and review.status not in EDITABLE_REVIEW_STATUSES:
        detail = (
            "This review was already published to GitHub."
            if review.status == "PUBLISHED"
            else "Wait for the agent to finish before moderating findings."
        )
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

    content_changed = False
    if payload.title is not None and payload.title != finding.title:
        finding.title = payload.title.strip()
        content_changed = True
    if payload.description is not None and payload.description != finding.description:
        finding.description = payload.description.strip()
        content_changed = True
    if payload.severity is not None and payload.severity.value != finding.severity:
        finding.severity = payload.severity.value
        content_changed = True
    if payload.reviewer_notes is not None:
        finding.reviewer_notes = payload.reviewer_notes.strip() or None

    if payload.reviewer_status is not None:
        finding.reviewer_status = payload.reviewer_status.value
    elif content_changed and finding.reviewer_status in (ReviewerStatus.PENDING.value, ReviewerStatus.APPROVED.value):
        finding.reviewer_status = ReviewerStatus.MODIFIED.value

    # Keep the drafted GitHub issue in sync with the reviewer's edits
    draft = (
        await db.execute(select(GitHubIssueDraft).where(GitHubIssueDraft.finding_id == finding.id))
    ).scalar_one_or_none()
    if draft is not None and not draft.published:
        draft.title = finding.title
        draft.body = issue_body_for_finding(finding, review.repo_url if review else "")

    await db.commit()
    await db.refresh(finding)
    return finding
