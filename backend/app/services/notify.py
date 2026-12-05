"""
Outgoing events to n8n (or any webhook).

PartsPilot POSTs a JSON event to N8N_WEBHOOK_URL when a review is ready for approval, fails, or is
published. The n8n workflow in n8n/workflows/ turns these into emails. Every request carries the shared
secret N8N_WEBHOOK_TOKEN in the X-PartsPilot-Token header so n8n can reject anything else.

Notifications are best-effort: a failure is recorded on the review's timeline but never breaks a review.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db.models import AgentEvent, Review, User

logger = logging.getLogger("partspilot.notify")

EVENTS = {"review.completed", "review.failed", "review.approved", "review.published", "test"}


def build_payload(event: str, review: Optional[Review], reviewer: Optional[User],
                  issues: Optional[List[Dict[str, str]]] = None,
                  extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "event": event,
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "app_url": settings.APP_BASE_URL.rstrip("/"),
        "reviewer": {"name": reviewer.full_name, "email": reviewer.email} if reviewer else None,
    }
    if review is not None:
        findings = list(review.findings or [])
        payload["review"] = {
            "id": review.id,
            "url": f"{settings.APP_BASE_URL.rstrip('/')}/reviews/{review.id}",
            "repo_url": review.repo_url,
            "status": review.status,
            "verdict": review.verdict,
            "verdict_summary": review.verdict_summary,
            "project_type": review.project_type,
            "build_status": review.build_status,
            "test_status": review.test_status,
            "error_message": review.error_message,
            "findings_total": len(findings),
            "findings_verified": sum(1 for f in findings if f.classification == "VERIFIED"),
            "findings_approved": sum(1 for f in findings if f.reviewer_status in ("APPROVED", "MODIFIED")),
            "submitter_name": review.submitter_name,
            "submitter_email": review.submitter_email,
            "source": review.source,
        }
        if event == "review.approved":
            # What the student needs to fix: only the findings the reviewer approved or edited
            order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
            approved = [f for f in findings if f.reviewer_status in ("APPROVED", "MODIFIED")]
            approved.sort(key=lambda f: order.get((f.severity or "").upper(), 9))
            payload["approved_findings"] = [
                {"title": f.title, "severity": f.severity, "category": f.category,
                 "description": (f.description or "")[:400]}
                for f in approved
            ]
    if issues is not None:
        payload["issues"] = issues
    if extra:
        payload.update(extra)
    return payload


async def post_event(payload: Dict[str, Any]) -> Tuple[bool, str]:
    """Sends one event. Returns (ok, message); never raises."""
    if not settings.n8n_enabled:
        return False, "N8N_WEBHOOK_URL is not set, so notifications are off."
    headers = {"Content-Type": "application/json", "User-Agent": "PartsPilot"}
    if settings.N8N_WEBHOOK_TOKEN:
        headers["X-PartsPilot-Token"] = settings.N8N_WEBHOOK_TOKEN
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(settings.N8N_WEBHOOK_URL, json=payload, headers=headers)
        if res.status_code >= 400:
            hint = ""
            if res.status_code == 404:
                hint = " Is the 'PartsPilot - Notifications' workflow imported and active in n8n?"
            elif res.status_code in (401, 403):
                hint = " Check that N8N_WEBHOOK_TOKEN matches in PartsPilot and n8n."
            return False, f"n8n answered HTTP {res.status_code}.{hint}"
        return True, f"Sent '{payload['event']}' to n8n."
    except httpx.HTTPError as e:
        return False, f"Could not reach n8n at {settings.N8N_WEBHOOK_URL} ({e.__class__.__name__}). Is n8n running?"


async def notify_review(session_factory: Callable, review_id: str, event: str,
                        issues: Optional[List[Dict[str, str]]] = None,
                        extra: Optional[Dict[str, Any]] = None) -> Tuple[bool, str]:
    """Loads the review, sends the event and records the outcome on the review's timeline."""
    if not settings.n8n_enabled:
        return False, "Notifications are off."
    async with session_factory() as db:
        review = (
            await db.execute(select(Review).options(selectinload(Review.findings)).where(Review.id == review_id))
        ).scalar_one_or_none()
        if review is None:
            return False, "Review not found."
        reviewer = await db.get(User, review.owner_id) if review.owner_id else None
        payload = build_payload(event, review, reviewer, issues, extra)

    ok, message = await post_event(payload)
    if not ok:
        logger.warning("n8n notification failed: %s", message)
    async with session_factory() as db:
        seq = (await db.execute(select(func.max(AgentEvent.sequence)).where(AgentEvent.review_id == review_id))).scalar()
        db.add(AgentEvent(review_id=review_id, sequence=(seq or 0) + 1, step="NOTIFY",
                          level="SUCCESS" if ok else "WARNING", message=message))
        await db.commit()
    return ok, message
