"""Per-review context shared by the agent's nodes: tools, LLM, memory and database persistence."""

import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import select

from app.agents.llm import LLMClient
from app.db.models import (
    AgentEvent,
    BOMRecord,
    ExecutionLog,
    Finding,
    GitHubIssueDraft,
    Review,
    generate_uuid,
)
from app.sandbox.runner import DockerSandboxRunner
from app.schemas.sandbox import ExecutionResult
from app.services.report import issue_body_for_finding, issue_labels_for_finding

logger = logging.getLogger("partspilot.agent")


class ReviewContext:
    def __init__(
        self,
        review_id: str,
        repo_url: str,
        commit: Optional[str],
        rubric: Optional[str],
        workdir: Path,
        session_factory: Callable,
        llm: Optional[LLMClient] = None,
        sandbox: Optional[DockerSandboxRunner] = None,
        past_decisions: Optional[List[Dict[str, Any]]] = None,
    ):
        self.review_id = review_id
        self.repo_url = repo_url
        self.commit = commit
        self.rubric = rubric
        self.workdir = workdir
        self.session_factory = session_factory
        self.llm = llm or LLMClient()
        self.sandbox = sandbox or DockerSandboxRunner()
        self.past_decisions = past_decisions or []
        self.metadata: Dict[str, Any] = {"llm_mode": self.llm.mode}
        self._sequence = 0
        self._sandbox_ok: Optional[bool] = None

    def sandbox_available(self) -> bool:
        if self._sandbox_ok is None:
            self._sandbox_ok = bool(self.sandbox.is_available)
        return self._sandbox_ok

    async def emit(self, step: str, message: str, level: str = "INFO", status: Optional[str] = None) -> None:
        """Records a timeline event (shown live in the UI) and optionally moves the review to a new status."""
        self._sequence += 1
        logger.info("[%s] %s: %s", self.review_id[:8], step, message)
        async with self.session_factory() as db:
            db.add(AgentEvent(review_id=self.review_id, sequence=self._sequence, step=step, level=level,
                              message=message[:4000]))
            review = await db.get(Review, self.review_id)
            if review is not None:
                review.current_step = step
                if status:
                    review.status = status
            await db.commit()

    async def update_review(self, **fields: Any) -> None:
        if "raw_metadata" in fields:
            self.metadata = {**self.metadata, **(fields["raw_metadata"] or {})}
            fields["raw_metadata"] = dict(self.metadata)
        async with self.session_factory() as db:
            review = await db.get(Review, self.review_id)
            if review is None:
                return
            for k, v in fields.items():
                setattr(review, k, v)
            await db.commit()

    async def save_log(self, stage: str, result: ExecutionResult) -> None:
        command_line = f"$ {result.command}\n" if result.command else ""
        async with self.session_factory() as db:
            db.add(ExecutionLog(
                review_id=self.review_id,
                stage=stage,
                exit_code=result.exit_code,
                stdout=(command_line + (result.stdout or ""))[-60000:],
                stderr=(result.stderr or "")[-60000:],
                duration_ms=result.duration_ms,
                is_env_failure=result.is_env_failure,
            ))
            await db.commit()

    async def persist_results(
        self,
        findings: List[Dict[str, Any]],
        bom_records: List[Dict[str, Any]],
        verdict: str,
        summary: str,
        justification: str,
        error_message: Optional[str],
        metadata: Dict[str, Any],
    ) -> None:
        async with self.session_factory() as db:
            review = await db.get(Review, self.review_id)
            if review is None:
                return
            for f in findings:
                finding = Finding(
                    id=generate_uuid(),
                    review_id=self.review_id,
                    title=f["title"][:256],
                    description=f["description"],
                    category=f["category"],
                    classification=f["classification"],
                    severity=f["severity"],
                    file_path=(f.get("file_path") or None) and str(f["file_path"])[:512],
                    line_number=f.get("line_number"),
                    code_snippet=f.get("code_snippet"),
                    evidence=(f.get("evidence") or None) and str(f["evidence"])[:20000],
                    memory_hint=f.get("memory_hint"),
                    reviewer_status="PENDING",
                )
                db.add(finding)
                db.add(GitHubIssueDraft(
                    review_id=self.review_id,
                    finding_id=finding.id,
                    kind="ISSUE",
                    title=finding.title,
                    body=issue_body_for_finding(finding, self.repo_url, review.commit_sha),
                    labels=issue_labels_for_finding(finding),
                ))
            for r in bom_records:
                db.add(BOMRecord(
                    review_id=self.review_id,
                    component_name=str(r.get("component_name") or "?")[:256],
                    part_number=(r.get("part_number") or None) and str(r["part_number"])[:128],
                    quantity=r.get("quantity"),
                    designator=(r.get("designator") or None) and str(r["designator"])[:64],
                    detected_in_code=bool(r.get("detected_in_code")),
                    code_references=r.get("code_references") or [],
                    discrepancy_type=r.get("discrepancy_type") or "NONE",
                    details=r.get("details"),
                ))
            review.verdict = verdict
            review.verdict_summary = summary
            review.justification_report = justification
            review.error_message = error_message
            self.metadata = {**self.metadata, **metadata, "llm_mode": self.llm.mode, "llm_calls": self.llm.calls}
            review.raw_metadata = dict(self.metadata)
            await db.commit()

    async def fail(self, message: str) -> None:
        async with self.session_factory() as db:
            review = await db.get(Review, self.review_id)
            if review is not None:
                review.status = "FAILED"
                review.error_message = message[:4000]
                review.raw_metadata = dict(self.metadata)
                await db.commit()


async def load_past_decisions(session_factory: Callable, owner_id: Optional[str], exclude_review_id: str) -> List[Dict[str, Any]]:
    """The reviewer's earlier accept/reject decisions, used as memory for this review."""
    if not owner_id:
        return []
    async with session_factory() as db:
        rows = (
            await db.execute(
                select(Finding.title, Finding.category, Finding.reviewer_status)
                .join(Review, Review.id == Finding.review_id)
                .where(
                    Review.owner_id == owner_id,
                    Review.id != exclude_review_id,
                    Finding.reviewer_status.in_(["APPROVED", "MODIFIED", "REJECTED"]),
                )
                .limit(2000)
            )
        ).all()
    return [{"title": t, "category": c, "reviewer_status": s} for t, c, s in rows]
