"""
Starts review agents in the background and keeps track of running ones.

Reviews run as asyncio tasks inside the API process. A semaphore caps how many run at once
(MAX_CONCURRENT_REVIEWS) and each review has an overall time limit. If the server restarts while
reviews are running, they are marked FAILED on the next startup instead of staying "in progress" forever.
"""

import asyncio
import logging
import shutil
from pathlib import Path
from typing import Callable, Dict, Optional

from sqlalchemy import update

from app.agents.context import ReviewContext, load_past_decisions
from app.agents.graph import build_review_graph
from app.config import settings
from app.db import database
from app.db.models import Review
from app.services.notify import notify_review

logger = logging.getLogger("partspilot.agent")

ACTIVE = ("PENDING", "CLONING", "ANALYZING", "BUILDING", "TESTING", "AUDITING")
MAX_REVIEW_SECONDS = 30 * 60

_tasks: Dict[str, asyncio.Task] = {}
_semaphore: Optional[asyncio.Semaphore] = None
_session_factory_override: Optional[Callable] = None


def configure_session_factory(factory: Optional[Callable]) -> None:
    """Lets tests point background reviews at their own database."""
    global _session_factory_override
    _session_factory_override = factory


def _session_factory() -> Callable:
    return _session_factory_override or database.async_session_factory


def session_factory() -> Callable:
    """The session factory background work should use (tests can override it)."""
    return _session_factory()


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(max(1, settings.MAX_CONCURRENT_REVIEWS))
    return _semaphore


def is_review_running(review_id: str) -> bool:
    task = _tasks.get(review_id)
    return task is not None and not task.done()


def start_review(review_id: str, **ctx_overrides) -> asyncio.Task:
    """Schedules the agent for a review. Returns the asyncio task."""
    task = asyncio.get_running_loop().create_task(run_review(review_id, **ctx_overrides))
    _tasks[review_id] = task
    task.add_done_callback(lambda t: _tasks.pop(review_id, None) if _tasks.get(review_id) is t else None)
    return task


async def run_review(review_id: str, **ctx_overrides) -> None:
    factory = _session_factory()
    async with factory() as db:
        review = await db.get(Review, review_id)
        if review is None:
            return
        repo_url, commit, rubric, owner_id = review.repo_url, review.commit_sha, review.rubric, review.owner_id

    workdir = Path(settings.SANDBOX_WORKSPACE_DIR).resolve() / review_id
    async with _get_semaphore():
        ctx = ReviewContext(
            review_id=review_id,
            repo_url=repo_url,
            commit=commit,
            rubric=rubric,
            workdir=workdir,
            session_factory=factory,
            past_decisions=await load_past_decisions(factory, owner_id, review_id),
            **ctx_overrides,
        )
        try:
            await ctx.emit("START", f"Review started (reasoning: {ctx.llm.mode})")
            graph = build_review_graph(ctx)
            await asyncio.wait_for(graph.ainvoke({}, {"recursion_limit": 50}), timeout=MAX_REVIEW_SECONDS)
        except asyncio.TimeoutError:
            await ctx.emit("ERROR", f"Review stopped after {MAX_REVIEW_SECONDS // 60} minutes (time limit)", level="ERROR")
            await ctx.fail(f"The review took longer than {MAX_REVIEW_SECONDS // 60} minutes and was stopped.")
        except asyncio.CancelledError:
            await ctx.fail("The review was cancelled.")
            raise
        except Exception as e:  # never leave a review stuck "in progress"
            logger.exception("Review %s crashed", review_id)
            try:
                await ctx.emit("ERROR", f"Unexpected error: {e}", level="ERROR")
                await ctx.fail(f"Unexpected error during review: {e}")
            except Exception:
                logger.exception("Could not record failure for review %s", review_id)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    # Tell n8n (if configured) that the review is ready for approval or has failed
    try:
        async with factory() as db:
            final = await db.get(Review, review_id)
            final_status = final.status if final else None
        if final_status == "AWAITING_REVIEWER":
            await notify_review(factory, review_id, "review.completed")
        elif final_status == "FAILED":
            await notify_review(factory, review_id, "review.failed")
    except Exception:
        logger.exception("Could not send notification for review %s", review_id)


async def wait_for_review(review_id: str, timeout: float = 600) -> None:
    task = _tasks.get(review_id)
    if task is not None:
        await asyncio.wait_for(asyncio.shield(task), timeout=timeout)


async def recover_interrupted_reviews() -> int:
    """Marks reviews that were running when the server stopped as FAILED (they can be re-run)."""
    async with _session_factory()() as db:
        result = await db.execute(
            update(Review)
            .where(Review.status.in_(ACTIVE))
            .values(status="FAILED", error_message="The server restarted while this review was running. Re-run it.")
        )
        await db.commit()
        return result.rowcount or 0
