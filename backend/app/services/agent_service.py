import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.graph import build_review_graph
from app.agents.state import ReviewAgentState
from app.db.models import BOMRecord, ExecutionLog, Finding, GitHubIssueDraft, Review
from app.schemas.bom import DiscrepancyType
from app.schemas.agent import (
    AgentFinding,
    AgentRunRequest,
    AgentRunResponse,
    BOMVerificationStatus,
    BOMVerificationSummary,
    BuildTestReport,
    EvidenceStatus,
    GitHubIssueDraftOutput,
    ReviewClaimsResponse,
    ReviewProgressResponse,
    ReviewReportResponse,
)
from app.schemas.finding import FindingCategory, FindingClassification, FindingSeverity, ReviewerStatus
from app.schemas.review import BuildStatus, ReviewStatus, TestStatus
from app.services.llm_service import BaseLLMProvider, get_llm_provider
from app.services.sandbox_service import SandboxService

logger = logging.getLogger("partspilot.agent_service")


class AgentReviewService:
    """
    Coordinates the 7-Agent PartsPilot LangGraph workflow:
      1. Repository Analyzer
      2. README Claim Extractor
      3. Code Evidence Analyzer
      4. Build and Test Agent
      5. BOM Verification Agent
      6. Review and Verdict Agent
      7. GitHub Issue Drafting Agent
    Persists review progress, findings, BOM records, and issue drafts.
    """

    def __init__(
        self,
        llm_provider: Optional[BaseLLMProvider] = None,
        sandbox_service: Optional[SandboxService] = None,
    ):
        self._llm_provider = llm_provider
        self._sandbox_service = sandbox_service or SandboxService()

    async def run_review_workflow(
        self,
        db: AsyncSession,
        review_id: str,
        repo_path: Path | str,
        request: Optional[AgentRunRequest] = None,
        allowed_base_dir: Optional[Path | str] = None,
    ) -> AgentRunResponse:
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
            raise ValueError(f"Review with id '{review_id}' does not exist.")

        run_req = request or AgentRunRequest()

        review.status = ReviewStatus.ANALYZING.value
        await db.commit()

        # Resolve provider and compile LangGraph workflow
        try:
            provider = self._llm_provider or get_llm_provider(run_req.llm_provider)
        except LLMServiceError as exc:
            review.status = ReviewStatus.FAILED.value
            review.error_message = f"AI reasoning unavailable: {exc}"
            await db.commit()
            raise

        sandbox_runner = (self._sandbox_service.runner if self._sandbox_service else None)
        compiled_graph = build_review_graph(
            llm_provider=provider,
            sandbox_runner=sandbox_runner,
        )

        initial_state = ReviewAgentState(
            review_id=review.id,
            repo_path=str(repo_path),
            allowed_base_dir=str(allowed_base_dir) if allowed_base_dir else None,
            run_sandbox=run_req.run_sandbox,
            execution_context={
                "build_status": review.build_status,
                "test_status": review.test_status,
            },
        )

        # Execute LangGraph workflow
        final_raw = compiled_graph.invoke(initial_state)
        final_state = (
            final_raw
            if isinstance(final_raw, ReviewAgentState)
            else ReviewAgentState.model_validate(final_raw)
        )

        # Persist node execution traces into ExecutionLog
        for trace in final_state.traces:
            db.add(
                ExecutionLog(
                    review_id=review.id,
                    stage=f"AGENT_{trace.node.upper()}",
                    exit_code=0 if trace.status in ("SUCCESS", "SKIPPED") else 1,
                    stdout=trace.summary,
                    stderr=trace.error or "",
                    duration_ms=trace.duration_ms,
                    is_env_failure=(trace.status == "FAILED"),
                )
            )

        # Persist container sandbox build & test execution logs if executed
        if final_state.build_test_report:
            rep = final_state.build_test_report
            if rep.build_executed and (rep.build_stdout or rep.build_stderr):
                db.add(
                    ExecutionLog(
                        review_id=review.id,
                        stage="BUILD",
                        exit_code=rep.build_exit_code,
                        stdout=rep.build_stdout,
                        stderr=rep.build_stderr,
                        duration_ms=rep.duration_ms,
                        is_env_failure=rep.is_env_failure,
                    )
                )
            if rep.test_executed and (rep.test_stdout or rep.test_stderr):
                db.add(
                    ExecutionLog(
                        review_id=review.id,
                        stage="TEST",
                        exit_code=rep.test_exit_code,
                        stdout=rep.test_stdout,
                        stderr=rep.test_stderr,
                        duration_ms=rep.duration_ms,
                        is_env_failure=rep.is_env_failure,
                    )
                )

        # Persist structured metadata (inventory, claims, evidence, traces, bom, build_test)
        existing_meta = dict(review.raw_metadata or {})
        existing_meta["agent_workflow"] = {
            "inventory": final_state.inventory.model_dump() if final_state.inventory else None,
            "claims": [c.model_dump() for c in final_state.claims],
            "evidence_results": [e.model_dump() for e in final_state.evidence_results],
            "traces": [t.model_dump() for t in final_state.traces],
            "bom_summary": final_state.bom_summary.model_dump() if final_state.bom_summary else None,
            "build_test_report": final_state.build_test_report.model_dump() if final_state.build_test_report else None,
            "risk_areas": final_state.risk_areas,
            "recommendations": final_state.recommendations,
        }
        review.raw_metadata = existing_meta

        if final_state.inventory:
            review.project_type = final_state.inventory.project_type

        # Update build & test status from BuildTestReport
        if final_state.build_test_report and final_state.build_test_report.build_executed:
            b_status = final_state.build_test_report.build_status
            if b_status == "SUCCESS":
                review.build_status = BuildStatus.SUCCESS.value
            elif b_status == "FAILED":
                review.build_status = BuildStatus.FAILED.value
            elif b_status == "ENV_FAILURE":
                review.build_status = BuildStatus.ENV_FAILURE.value
            else:
                review.build_status = BuildStatus.SKIPPED.value

            t_status = final_state.build_test_report.test_status
            if t_status == "PASSED":
                review.test_status = TestStatus.PASSED.value
            elif t_status == "FAILED":
                review.test_status = TestStatus.FAILED.value
            elif t_status == "NO_TESTS":
                review.test_status = TestStatus.NO_TESTS.value
            else:
                review.test_status = TestStatus.SKIPPED.value

        if final_state.fatal_error:
            review.status = ReviewStatus.FAILED.value
            review.error_message = final_state.fatal_error
            await db.commit()
            await db.refresh(review)
            return AgentRunResponse(
                review_id=review.id,
                status=review.status,
                project_type=review.project_type,
                traces=final_state.traces,
                error=final_state.fatal_error,
            )

        # Clear existing child records if re-running
        for f in list(review.findings):
            await db.delete(f)
        for b in list(review.bom_records):
            await db.delete(b)
        for d in list(review.issue_drafts):
            if not d.published:  # Keep published issues intact
                await db.delete(d)
        await db.flush()

        # Persist BOM Records
        if final_state.bom_summary and final_state.bom_summary.items:
            for b_item in final_state.bom_summary.items:
                discrepancy = DiscrepancyType.NONE
                if b_item.status == BOMVerificationStatus.MISMATCHED:
                    discrepancy = DiscrepancyType.PIN_MISMATCH
                elif b_item.status == BOMVerificationStatus.NOT_FOUND:
                    discrepancy = DiscrepancyType.UNUSED

                db.add(
                    BOMRecord(
                        review_id=review.id,
                        component_name=b_item.component_name,
                        part_number=b_item.part_number,
                        quantity=b_item.quantity,
                        designator=b_item.designator,
                        detected_in_code=(b_item.status == BOMVerificationStatus.VERIFIED),
                        code_references=b_item.code_references,
                        discrepancy_type=discrepancy.value,
                        details=b_item.explanation,
                    )
                )

        # Persist generated Findings (Always PENDING human reviewer approval)
        for af in final_state.findings:
            evidence_text = (
                f"[{af.evidence_status.value} | confidence={af.confidence:.2f}] "
                f"{af.evidence}\nExplanation: {af.explanation}"
            )
            if af.why_it_matters:
                evidence_text += f"\nWhy it matters: {af.why_it_matters}"
            if af.recommended_fix:
                evidence_text += f"\nRecommended fix: {af.recommended_fix}"

            db.add(
                Finding(
                    review_id=review.id,
                    title=af.title,
                    description=af.description,
                    category=af.category.value,
                    classification=af.classification.value,
                    severity=af.severity.value,
                    file_path=af.file_path,
                    line_number=af.line_number,
                    code_snippet=af.code_snippet,
                    evidence=evidence_text,
                    reviewer_status=ReviewerStatus.PENDING.value,
                )
            )

        # Persist GitHub Issue Drafts (Always published=False, requires human authorization)
        for draft in final_state.issue_drafts:
            db.add(
                GitHubIssueDraft(
                    review_id=review.id,
                    title=draft.title,
                    body=draft.body,
                    labels=draft.labels,
                    published=False,
                )
            )

        review.verdict = final_state.verdict_recommendation
        review.verdict_summary = final_state.summary
        review.justification_report = final_state.justification_report

        if final_state.fatal_error:
            review.status = ReviewStatus.FAILED.value
            review.error_message = final_state.fatal_error
        else:
            review.status = ReviewStatus.AWAITING_REVIEWER.value
            review.error_message = None

        await db.commit()
        await db.refresh(review)

        verified_claims = sum(
            1 for e in final_state.evidence_results if e.status in (EvidenceStatus.VERIFIED, EvidenceStatus.SUPPORTED)
        )
        contradicted_claims = sum(
            1 for e in final_state.evidence_results if e.status == EvidenceStatus.CONTRADICTED
        )
        insufficient_claims = sum(
            1 for e in final_state.evidence_results if e.status == EvidenceStatus.INSUFFICIENT_EVIDENCE
        )

        bom_components_count = len(final_state.bom_summary.items) if final_state.bom_summary else 0

        return AgentRunResponse(
            review_id=review.id,
            status=review.status,
            project_type=review.project_type,
            verdict_recommendation=review.verdict,
            summary=review.verdict_summary,
            claims_extracted=len(final_state.claims),
            verified_claims=verified_claims,
            contradicted_claims=contradicted_claims,
            insufficient_evidence_claims=insufficient_claims,
            findings_generated=len(final_state.findings),
            bom_components_scanned=bom_components_count,
            issue_drafts_generated=len(final_state.issue_drafts),
            traces=final_state.traces,
            error=None,
        )

    async def get_review_claims_audit(
        self,
        db: AsyncSession,
        review_id: str,
    ) -> ReviewClaimsResponse:
        query = select(Review).where(Review.id == review_id)
        result = await db.execute(query)
        review = result.scalar_one_or_none()
        if not review:
            raise ValueError(f"Review with id '{review_id}' does not exist.")

        agent_meta = (review.raw_metadata or {}).get("agent_workflow", {})
        return ReviewClaimsResponse(
            review_id=review.id,
            inventory=agent_meta.get("inventory"),
            claims=agent_meta.get("claims", []),
            evidence_results=agent_meta.get("evidence_results", []),
            traces=agent_meta.get("traces", []),
        )

    async def get_review_progress(
        self,
        db: AsyncSession,
        review_id: str,
    ) -> ReviewProgressResponse:
        query = select(Review).options(selectinload(Review.logs)).where(Review.id == review_id)
        result = await db.execute(query)
        review = result.scalar_one_or_none()
        if not review:
            raise ValueError(f"Review with id '{review_id}' does not exist.")

        agent_stages = [
            "repo_analyzer",
            "claim_extractor",
            "evidence_analyzer",
            "build_test_agent",
            "bom_verifier",
            "review_coordinator",
            "issue_drafter",
        ]

        completed_stages: List[str] = []
        for log in review.logs:
            for st in agent_stages:
                if f"AGENT_{st.upper()}" == log.stage and log.exit_code == 0:
                    if st not in completed_stages:
                        completed_stages.append(st)

        current_stage = "idle"
        latest_msg = ""
        if review.status == ReviewStatus.PENDING.value:
            current_stage = "queued"
            latest_msg = "Review is pending start."
        elif review.status == ReviewStatus.CLONING.value:
            current_stage = "cloning"
            latest_msg = "Cloning repository..."
        elif review.status == ReviewStatus.ANALYZING.value:
            current_stage = agent_stages[len(completed_stages)] if len(completed_stages) < len(agent_stages) else "analyzing"
            latest_msg = f"Executing {current_stage.replace('_', ' ')}..."
        elif review.status in (ReviewStatus.AWAITING_REVIEWER.value, ReviewStatus.APPROVED.value, ReviewStatus.PUBLISHED.value):
            current_stage = "completed"
            latest_msg = f"Analysis complete. Verdict: {review.verdict or 'N/A'}."
            completed_stages = list(agent_stages)
        elif review.status == ReviewStatus.FAILED.value:
            current_stage = "failed"
            latest_msg = review.error_message or "Review failed."

        percent = int((len(completed_stages) / len(agent_stages)) * 100) if agent_stages else 0
        if review.status in (ReviewStatus.AWAITING_REVIEWER.value, ReviewStatus.APPROVED.value, ReviewStatus.PUBLISHED.value):
            percent = 100

        return ReviewProgressResponse(
            review_id=review.id,
            status=review.status,
            current_stage=current_stage,
            completed_stages=completed_stages,
            total_stages=len(agent_stages),
            percent_complete=percent,
            latest_message=latest_msg,
            build_status=review.build_status,
            test_status=review.test_status,
            verdict=review.verdict,
        )

    async def get_review_report(
        self,
        db: AsyncSession,
        review_id: str,
    ) -> ReviewReportResponse:
        query = (
            select(Review)
            .options(
                selectinload(Review.findings),
                selectinload(Review.bom_records),
                selectinload(Review.issue_drafts),
            )
            .where(Review.id == review_id)
        )
        result = await db.execute(query)
        review = result.scalar_one_or_none()
        if not review:
            raise ValueError(f"Review with id '{review_id}' does not exist.")

        agent_meta = (review.raw_metadata or {}).get("agent_workflow", {})
        claims_raw = agent_meta.get("claims", [])
        evidence_raw = agent_meta.get("evidence_results", [])
        bom_raw = agent_meta.get("bom_summary")
        build_test_raw = agent_meta.get("build_test_report")

        findings_out: List[AgentFinding] = []
        for f in review.findings:
            findings_out.append(
                AgentFinding(
                    finding_id=f.id,
                    title=f.title,
                    description=f.description,
                    category=FindingCategory(f.category) if f.category in FindingCategory.__members__ else FindingCategory.OTHER,
                    classification=FindingClassification(f.classification) if f.classification in FindingClassification.__members__ else FindingClassification.SUGGESTED,
                    severity=FindingSeverity(f.severity) if f.severity in FindingSeverity.__members__ else FindingSeverity.MEDIUM,
                    confidence=0.9,
                    evidence_status=EvidenceStatus.CONTRADICTED if "CONTRADICTED" in (f.evidence or "") else EvidenceStatus.VERIFIED,
                    file_path=f.file_path,
                    line_number=f.line_number,
                    code_snippet=f.code_snippet,
                    evidence=f.evidence or "",
                    explanation=f.description,
                )
            )

        drafts_out: List[GitHubIssueDraftOutput] = []
        for d in review.issue_drafts:
            drafts_out.append(
                GitHubIssueDraftOutput(
                    draft_id=d.id,
                    title=d.title,
                    body=d.body,
                    labels=d.labels or [],
                    published=d.published,
                    github_issue_url=d.github_issue_url,
                )
            )

        return ReviewReportResponse(
            review_id=review.id,
            repo_url=review.repo_url,
            project_type=review.project_type,
            verdict=review.verdict,
            verdict_summary=review.verdict_summary,
            justification_report=review.justification_report,
            findings=findings_out,
            bom_summary=BOMVerificationSummary.model_validate(bom_raw) if bom_raw else None,
            claims=claims_raw,
            evidence_results=evidence_raw,
            build_test_report=BuildTestReport.model_validate(build_test_raw) if build_test_raw else None,
            issue_drafts=drafts_out,
            created_at=review.created_at.isoformat() if review.created_at else "",
            updated_at=review.updated_at.isoformat() if review.updated_at else "",
        )
