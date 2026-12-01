"""
Publishes approved findings to GitHub as issues, plus one review-note issue.

Only runs after the reviewer approved the review. Uses GITHUB_TOKEN from the environment
(never stored in the database or committed). Drafts that were already published are skipped,
so publishing twice never creates duplicate issues.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.tools.repo import parse_repo_url
from app.config import settings
from app.db.models import GitHubIssueDraft, Review
from app.schemas.review import PublishResponse, PublishResultItem, ReviewStatus
from app.services.report import (
    APPROVED_STATUSES,
    issue_body_for_finding,
    issue_labels_for_finding,
    review_note_body,
)

logger = logging.getLogger("partspilot.github")


class GitHubPublishError(Exception):
    pass


def _create_issue(repo_full_name: str, title: str, body: str, labels: List[str]) -> str:
    """Creates one issue and returns its URL. Runs in a worker thread (PyGithub is synchronous)."""
    from github import Auth, Github, GithubException

    gh = Github(auth=Auth.Token(settings.GITHUB_TOKEN), timeout=30)
    try:
        repo = gh.get_repo(repo_full_name)
        try:
            issue = repo.create_issue(title=title[:256], body=body, labels=labels)
        except GithubException as e:
            # Labels need extra permission on some repos; retry without them
            if e.status in (403, 422) and labels:
                issue = repo.create_issue(title=title[:256], body=body)
            else:
                raise
        return issue.html_url
    except GithubException as e:
        message = (e.data or {}).get("message") if isinstance(e.data, dict) else str(e)
        if e.status == 401:
            raise GitHubPublishError("GitHub rejected the token (GITHUB_TOKEN is invalid or expired).")
        if e.status == 404:
            raise GitHubPublishError(f"Repository {repo_full_name} not found, or the token can't access it.")
        if e.status == 410:
            raise GitHubPublishError(f"Issues are disabled on {repo_full_name}.")
        if e.status == 403:
            raise GitHubPublishError(f"The token isn't allowed to create issues on {repo_full_name}: {message}")
        raise GitHubPublishError(f"GitHub API error {e.status}: {message}")
    finally:
        gh.close()


def _sync_drafts(review: Review) -> List[GitHubIssueDraft]:
    """Makes sure every approved finding has an up-to-date draft, and drafts the review note."""
    by_finding = {d.finding_id: d for d in review.issue_drafts if d.finding_id}
    to_publish: List[GitHubIssueDraft] = []
    for f in review.findings:
        draft = by_finding.get(f.id)
        if f.reviewer_status not in APPROVED_STATUSES:
            continue
        if draft is None:
            draft = GitHubIssueDraft(review_id=review.id, finding_id=f.id, kind="ISSUE", title=f.title,
                                     body="", labels=issue_labels_for_finding(f))
            review.issue_drafts.append(draft)
        if not draft.published:
            draft.title = f.title
            draft.body = issue_body_for_finding(f, review.repo_url, review.commit_sha)
            draft.labels = issue_labels_for_finding(f)
        to_publish.append(draft)

    note = next((d for d in review.issue_drafts if d.kind == "NOTE"), None)
    if note is None:
        note = GitHubIssueDraft(review_id=review.id, kind="NOTE", title="", body="", labels=["partspilot", "review"])
        review.issue_drafts.append(note)
    if not note.published:
        note.title = f"PartsPilot review: {(review.verdict or 'N/A').replace('_', ' ').title()}"
        note.body = review_note_body(review, review.findings)
    to_publish.append(note)
    return to_publish


async def publish_review(db: AsyncSession, review: Review) -> PublishResponse:
    ref = parse_repo_url(review.repo_url)
    if ref.kind != "github":
        raise GitHubPublishError("Sample projects can't be published to GitHub. Use 'Download report' instead.")
    if not settings.github_enabled:
        raise GitHubPublishError(
            "GITHUB_TOKEN is not set on the server. Add a token with 'Issues: write' permission to your .env "
            "file and restart the backend."
        )

    drafts = _sync_drafts(review)
    await db.commit()

    result = PublishResponse(review_id=review.id)
    full_name = f"{ref.owner}/{ref.name}"
    for draft in drafts:
        item = PublishResultItem(draft_id=draft.id, title=draft.title, kind=draft.kind)
        if draft.published:
            item.url = draft.github_issue_url
            result.published.append(item)
            continue
        try:
            url = await asyncio.to_thread(_create_issue, full_name, draft.title, draft.body, list(draft.labels or []))
        except GitHubPublishError as e:
            item.error = str(e)
            result.failed.append(item)
            # Auth/permission problems will fail for every issue; stop early with a clear message
            if not result.published:
                await db.commit()
                raise
            continue
        except Exception as e:  # network errors etc.
            logger.exception("GitHub publish failed")
            item.error = f"Could not reach GitHub: {e}"
            result.failed.append(item)
            continue
        draft.published = True
        draft.github_issue_url = url
        draft.published_at = datetime.now(timezone.utc)
        item.url = url
        result.published.append(item)
        await db.commit()

    if not result.failed:
        review.status = ReviewStatus.PUBLISHED.value
    await db.commit()
    return result
