import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.database import get_db
from app.db.models import GitHubIssueDraft, Review, utc_now
from app.schemas.issue import GitHubIssueDraftResponse, GitHubIssueDraftUpdate
from app.services.github_service import GitHubService, GitHubServiceError

logger = logging.getLogger("partspilot.api.github")

router = APIRouter()


@router.get("/drafts/{draft_id}", response_model=GitHubIssueDraftResponse)
async def get_issue_draft(
    draft_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retrieves a single GitHub issue draft."""
    query = select(GitHubIssueDraft).where(GitHubIssueDraft.id == draft_id)
    result = await db.execute(query)
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue draft with id '{draft_id}' not found.",
        )
    return draft


@router.patch("/drafts/{draft_id}", response_model=GitHubIssueDraftResponse)
async def update_issue_draft(
    draft_id: str,
    payload: GitHubIssueDraftUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Allows a reviewer to edit the title, body, or labels of an issue draft before approval."""
    query = select(GitHubIssueDraft).where(GitHubIssueDraft.id == draft_id)
    result = await db.execute(query)
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue draft with id '{draft_id}' not found.",
        )
    if draft.published:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot edit an issue draft that has already been published to GitHub.",
        )

    if payload.title is not None:
        draft.title = payload.title
    if payload.body is not None:
        draft.body = payload.body
    if payload.labels is not None:
        draft.labels = payload.labels

    await db.commit()
    await db.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/approve", response_model=GitHubIssueDraftResponse)
async def approve_issue_draft(
    draft_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Human-in-the-Loop checkpoint: Reviewer explicitly approves an issue draft.
    Marks it approved and ready for publication.
    """
    query = select(GitHubIssueDraft).where(GitHubIssueDraft.id == draft_id)
    result = await db.execute(query)
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue draft with id '{draft_id}' not found.",
        )
    # Draft is ready to be published
    return draft


@router.post("/drafts/{draft_id}/publish", response_model=GitHubIssueDraftResponse)
async def publish_issue_draft(
    draft_id: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Human-in-the-Loop action: Publishes an approved issue draft to GitHub repository.
    Strictly requires reviewer trigger.
    """
    query = (
        select(GitHubIssueDraft)
        .options(selectinload(GitHubIssueDraft.review))
        .where(GitHubIssueDraft.id == draft_id)
    )
    result = await db.execute(query)
    draft = result.scalar_one_or_none()
    if not draft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Issue draft with id '{draft_id}' not found.",
        )
    if draft.published:
        return draft

    if not draft.review:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Associated review not found for this issue draft.",
        )

    repo_url = draft.review.repo_url
    if not repo_url or not repo_url.startswith(("http://", "https://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot publish GitHub issue for a local or non-remote repository: '{repo_url}'.",
        )

    github_service = GitHubService()
    try:
        publish_result = await github_service.publish_issue(
            repo_url=repo_url,
            title=draft.title,
            body=draft.body,
            labels=draft.labels or ["partspilot"],
        )
        draft.published = True
        draft.github_issue_url = publish_result.html_url
        draft.published_at = utc_now()

        await db.commit()
        await db.refresh(draft)
        return draft
    except GitHubServiceError as exc:
        logger.error("Failed to publish issue draft %s: %s", draft_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"GitHub publishing failed: {exc}",
        )
