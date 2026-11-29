import logging
import time
from typing import Dict, List

from app.agents.state import ReviewAgentState
from app.schemas.agent import (
    AgentFinding,
    CoordinatorOutput,
    EvidenceStatus,
    NodeExecutionTrace,
    VerdictOption,
)
from app.schemas.finding import FindingClassification
from app.services.llm_service import BaseLLMProvider

logger = logging.getLogger("partspilot.agents.review_coordinator")

VALID_VERDICTS = {"PASS", "PASS_WITH_WARNINGS", "NEEDS_REVISION", "FAIL", "INCONCLUSIVE", "CONDITIONAL_PASS"}


def _normalize_findings(findings: List[AgentFinding]) -> List[AgentFinding]:
    """
    Ensures strict distinction between VERIFIED findings and SUGGESTED findings:
    - Claim-linked findings with INSUFFICIENT_EVIDENCE cannot be marked VERIFIED.
    """
    normalized: List[AgentFinding] = []
    for f in findings:
        if (
            f.claim_id is not None
            and f.evidence_status == EvidenceStatus.INSUFFICIENT_EVIDENCE
            and f.classification == FindingClassification.VERIFIED
        ):
            normalized.append(f.model_copy(update={"classification": FindingClassification.SUGGESTED}))
        else:
            normalized.append(f)
    return normalized


def make_review_coordinator_node(llm_provider: BaseLLMProvider):
    """Creates the LangGraph node callable for Agent 6: Review and Verdict Agent."""

    def review_coordinator_node(state: ReviewAgentState) -> Dict:
        start = time.time()
        traces = list(state.traces)

        if state.fatal_error or state.inventory is None:
            return {"traces": traces}

        try:
            output: CoordinatorOutput = llm_provider.coordinate_review(
                inventory=state.inventory,
                claims=state.claims,
                evidence_results=state.evidence_results,
                execution_summary=state.execution_context,
                bom_summary=state.bom_summary,
                build_test_report=state.build_test_report,
            )

            findings = _normalize_findings(output.findings)
            raw_verdict = (
                output.verdict_recommendation.value
                if hasattr(output.verdict_recommendation, "value")
                else str(output.verdict_recommendation)
            )
            verdict = raw_verdict.strip().upper()
            if verdict not in VALID_VERDICTS:
                verdict = "PASS_WITH_WARNINGS"

            duration_ms = int((time.time() - start) * 1000)
            traces.append(
                NodeExecutionTrace(
                    node="review_coordinator",
                    status="SUCCESS",
                    duration_ms=duration_ms,
                    summary=f"Synthesized {len(findings)} finding(s); verdict={verdict}.",
                )
            )
            return {
                "findings": findings,
                "verdict_recommendation": verdict,
                "summary": output.summary,
                "justification_report": output.justification_report,
                "risk_areas": output.risk_areas,
                "recommendations": output.recommendations,
                "traces": traces,
            }

        except Exception as exc:
            duration_ms = int((time.time() - start) * 1000)
            logger.error("Review coordination failed: %s", exc)
            traces.append(
                NodeExecutionTrace(
                    node="review_coordinator",
                    status="FAILED",
                    duration_ms=duration_ms,
                    summary="Review coordination failed.",
                    error=str(exc),
                )
            )
            return {
                "fatal_error": f"Review coordination failed: {exc}",
                "traces": traces,
            }

    return review_coordinator_node
