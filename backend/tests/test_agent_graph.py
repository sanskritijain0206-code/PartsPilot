from pathlib import Path
from typing import Any, Dict, List
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.graph import build_review_graph
from app.agents.state import ReviewAgentState
from app.db.models import ExecutionLog, Finding, Review
from app.schemas.agent import (
    AgentRunRequest,
    ClaimEvidenceResult,
    ClaimExtractionOutput,
    CodeSnippet,
    CoordinatorOutput,
    EvidenceStatus,
    ExtractedClaim,
    RepositoryInventory,
)
from app.schemas.finding import ReviewerStatus
from app.schemas.review import ReviewStatus
from app.services.agent_service import AgentReviewService
from app.services.llm_service import BaseLLMProvider, DeterministicMockLLMProvider

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SAMPLE_PROJECTS_DIR = BASE_DIR / "sample_projects"


def test_langgraph_workflow_good_python_project():
    repo = SAMPLE_PROJECTS_DIR / "good_python_project"
    graph = build_review_graph(llm_provider=DeterministicMockLLMProvider())

    initial = ReviewAgentState(
        review_id="graph-good-py",
        repo_path=str(repo),
    )
    raw_out = graph.invoke(initial)
    final_state = ReviewAgentState.model_validate(raw_out)

    assert final_state.fatal_error is None
    assert final_state.inventory is not None
    assert final_state.inventory.project_type == "python"
    assert len(final_state.claims) >= 2
    assert all(r.status == EvidenceStatus.VERIFIED for r in final_state.evidence_results)
    assert final_state.verdict_recommendation == "PASS"
    assert [t.node for t in final_state.traces] == [
        "repo_analyzer",
        "claim_extractor",
        "evidence_analyzer",
        "build_test_agent",
        "bom_verifier",
        "review_coordinator",
        "issue_drafter",
    ]


def test_langgraph_workflow_short_circuits_on_invalid_repo():
    graph = build_review_graph(llm_provider=DeterministicMockLLMProvider())
    initial = ReviewAgentState(
        review_id="graph-bad-path",
        repo_path="/nonexistent/partspilot/repo/xyz",
    )
    raw_out = graph.invoke(initial)
    final_state = ReviewAgentState.model_validate(raw_out)

    assert final_state.fatal_error is not None
    assert "does not exist" in final_state.fatal_error
    # Conditional edge must stop immediately after repo_analyzer
    assert len(final_state.traces) == 1
    assert final_state.traces[0].node == "repo_analyzer"
    assert final_state.traces[0].status == "FAILED"


class _FailingLLMProvider(BaseLLMProvider):
    def extract_claims(self, readme_text: str, source_file: str, repo_context: Dict[str, Any]) -> ClaimExtractionOutput:
        raise RuntimeError("Simulated LLM timeout")

    def analyze_claim_evidence(
        self,
        claim: ExtractedClaim,
        candidate_snippets: List[CodeSnippet],
        execution_context: Dict[str, Any],
    ) -> ClaimEvidenceResult:
        raise RuntimeError("Should not be called")

    def coordinate_review(
        self,
        inventory: RepositoryInventory,
        claims: List[ExtractedClaim],
        evidence_results: List[ClaimEvidenceResult],
        execution_summary: Dict[str, Any],
    ) -> CoordinatorOutput:
        raise RuntimeError("Should not be called")


def test_langgraph_workflow_handles_llm_error():
    repo = SAMPLE_PROJECTS_DIR / "good_python_project"
    graph = build_review_graph(llm_provider=_FailingLLMProvider())

    raw_out = graph.invoke(ReviewAgentState(review_id="graph-llm-err", repo_path=str(repo)))
    final_state = ReviewAgentState.model_validate(raw_out)

    assert final_state.fatal_error is not None
    assert "Simulated LLM timeout" in final_state.fatal_error
    assert [t.node for t in final_state.traces] == ["repo_analyzer", "claim_extractor"]
    assert final_state.traces[-1].status == "FAILED"


@pytest.mark.asyncio
async def test_agent_service_database_persistence(db_session: AsyncSession):
    repo = SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project"

    review = Review(repo_url=str(repo))
    db_session.add(review)
    await db_session.commit()
    await db_session.refresh(review)

    service = AgentReviewService(llm_provider=DeterministicMockLLMProvider())
    response = await service.run_review_workflow(
        db=db_session,
        review_id=review.id,
        repo_path=repo,
        request=AgentRunRequest(run_sandbox=False, llm_provider="mock"),
    )

    assert response.error is None
    assert response.status == ReviewStatus.AWAITING_REVIEWER.value
    assert response.verdict_recommendation == "FAIL"
    assert response.claims_extracted == 4
    assert response.verified_claims == 2
    assert response.contradicted_claims == 1
    assert response.insufficient_evidence_claims == 1
    assert response.findings_generated >= 2

    # Reload from DB and verify Findings, ExecutionLogs, and raw_metadata
    q = (
        select(Review)
        .options(
            selectinload(Review.findings),
            selectinload(Review.logs),
            selectinload(Review.issue_drafts),
        )
        .where(Review.id == review.id)
    )
    saved = (await db_session.execute(q)).scalar_one()

    assert saved.status == ReviewStatus.AWAITING_REVIEWER.value
    assert saved.verdict == "FAIL"
    assert saved.project_type == "platformio"
    assert len(saved.findings) == response.findings_generated
    # Security/HITL invariant: findings and issue drafts must NEVER be auto-approved or published
    assert all(f.reviewer_status == ReviewerStatus.PENDING.value for f in saved.findings)
    assert len(saved.issue_drafts) >= 1
    assert all(d.published is False for d in saved.issue_drafts)

    # Execution logs recorded for LangGraph nodes
    stages = [log.stage for log in saved.logs]
    assert "AGENT_REPO_ANALYZER" in stages
    assert "AGENT_CLAIM_EXTRACTOR" in stages
    assert "AGENT_EVIDENCE_ANALYZER" in stages
    assert "AGENT_REVIEW_COORDINATOR" in stages

    # Claims audit persisted in raw_metadata
    audit = await service.get_review_claims_audit(db=db_session, review_id=review.id)
    assert len(audit.claims) == 4
    assert len(audit.evidence_results) == 4


@pytest.mark.asyncio
async def test_agent_api_endpoints(client: AsyncClient):
    sample_path = str(SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project")

    # 1. Create review
    create_res = await client.post("/api/v1/reviews", json={"repo_url": sample_path})
    assert create_res.status_code == 201
    review_id = create_res.json()["id"]

    # 2. Run LangGraph agent analysis using deterministic mock provider
    analyze_res = await client.post(
        f"/api/v1/agent/reviews/{review_id}/analyze",
        params={"repo_path_override": sample_path},
        json={"run_sandbox": False, "llm_provider": "mock"},
    )
    assert analyze_res.status_code == 200
    data = analyze_res.json()
    assert data["status"] == "AWAITING_REVIEWER"
    assert data["verdict_recommendation"] == "FAIL"
    assert data["contradicted_claims"] == 1
    assert data["verified_claims"] == 2
    assert data["insufficient_evidence_claims"] == 1

    # 3. Fetch structured claims & evidence audit
    claims_res = await client.get(f"/api/v1/agent/reviews/{review_id}/claims")
    assert claims_res.status_code == 200
    claims_data = claims_res.json()
    assert len(claims_data["claims"]) == 4
    assert len(claims_data["evidence_results"]) == 4
    assert claims_data["inventory"]["project_type"] == "platformio"

    # 4. Confirm review detail endpoint also exposes persisted findings (all PENDING)
    detail_res = await client.get(f"/api/v1/reviews/{review_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert len(detail["findings"]) >= 2
    assert all(f["reviewer_status"] == "PENDING" for f in detail["findings"])


@pytest.mark.asyncio
async def test_agent_with_phase2_sandbox_integration(db_session: AsyncSession):
    from app.services.sandbox_service import SandboxService

    sandbox = SandboxService()
    if not sandbox.runner.is_available:
        pytest.skip("Docker daemon unavailable; skipping live sandbox + agent integration test.")

    repo = SAMPLE_PROJECTS_DIR / "good_python_project"
    review = Review(repo_url=str(repo))
    db_session.add(review)
    await db_session.commit()
    await db_session.refresh(review)

    service = AgentReviewService(
        llm_provider=DeterministicMockLLMProvider(),
        sandbox_service=sandbox,
    )
    res = await service.run_review_workflow(
        db=db_session,
        review_id=review.id,
        repo_path=repo,
        request=AgentRunRequest(run_sandbox=True, llm_provider="mock"),
    )

    assert res.error is None
    assert res.status == ReviewStatus.AWAITING_REVIEWER.value
    assert res.verdict_recommendation == "PASS"
    assert res.verified_claims >= 2

