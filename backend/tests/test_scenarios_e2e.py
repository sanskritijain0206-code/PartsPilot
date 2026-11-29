from pathlib import Path
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Review, Finding, BOMRecord, GitHubIssueDraft
from app.schemas.review import ReviewStatus
from app.services.agent_service import AgentReviewService
from app.services.llm_service import DeterministicMockLLMProvider
from app.services.sandbox_service import SandboxService
from app.schemas.agent import AgentRunRequest, EvidenceStatus, BOMVerificationStatus

SAMPLE_PROJECTS_DIR = Path(__file__).resolve().parent.parent.parent / "sample_projects"


@pytest.mark.asyncio
async def test_scenario_a_valid_project(client: AsyncClient, db_session: AsyncSession):
    """
    Scenario A — Valid project
    Submit valid Python sample, inspect code, execute tests in sandbox, verify claims, generate PASS verdict.
    """
    repo = SAMPLE_PROJECTS_DIR / "good_python_project"

    # 1. Create review via API
    create_res = await client.post("/api/v1/reviews", json={"repo_url": str(repo)})
    assert create_res.status_code == 201
    review_id = create_res.json()["id"]

    # 2. Check initial progress is PENDING
    prog_res = await client.get(f"/api/v1/reviews/{review_id}/progress")
    assert prog_res.status_code == 200
    assert prog_res.json()["status"] == "PENDING"

    # 3. Start review execution with deterministic mock reasoning
    start_res = await client.post(
        f"/api/v1/reviews/{review_id}/start",
        json={"run_sandbox": True, "llm_provider": "mock"},
    )
    assert start_res.status_code == 200
    data = start_res.json()

    assert data["status"] == "AWAITING_REVIEWER"
    assert data["verdict_recommendation"] == "PASS"
    assert data["claims_extracted"] >= 2
    assert data["verified_claims"] >= 2
    assert data["contradicted_claims"] == 0

    # 4. Fetch full report
    rep_res = await client.get(f"/api/v1/reviews/{review_id}/report")
    assert rep_res.status_code == 200
    report = rep_res.json()
    assert report["verdict"] == "PASS"
    assert report["project_type"] == "python"

    # 5. Fetch claims audit
    claims_res = await client.get(f"/api/v1/agent/reviews/{review_id}/claims")
    assert claims_res.status_code == 200
    claims_data = claims_res.json()
    assert all(r["status"] in ("VERIFIED", "SUPPORTED") for r in claims_data["evidence_results"])


@pytest.mark.asyncio
async def test_scenario_b_incorrect_bom(client: AsyncClient, db_session: AsyncSession):
    """
    Scenario B — Incorrect BOM
    Submit Arduino project with pin mismatch (BOM Pin 9 vs Code Pin 5) and unused BMP280.
    Verify discrepancies detected, linked to source, and verdict is FAIL.
    """
    repo = SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project"

    create_res = await client.post("/api/v1/reviews", json={"repo_url": str(repo)})
    assert create_res.status_code == 201
    review_id = create_res.json()["id"]

    start_res = await client.post(
        f"/api/v1/reviews/{review_id}/start",
        json={"run_sandbox": False, "llm_provider": "mock"},
    )
    assert start_res.status_code == 200
    data = start_res.json()

    assert data["status"] == "AWAITING_REVIEWER"
    assert data["verdict_recommendation"] == "FAIL"
    assert data["contradicted_claims"] >= 1

    # Check BOM verification summary
    bom_res = await client.get(f"/api/v1/reviews/{review_id}/bom/verification")
    assert bom_res.status_code == 200
    bom_data = bom_res.json()
    assert bom_data["total_components"] >= 2

    # Check that findings contain the pin mismatch and are linked to source
    findings_res = await client.get(f"/api/v1/reviews/{review_id}/findings")
    assert findings_res.status_code == 200
    findings = findings_res.json()
    pin_finding = next((f for f in findings if "pin" in f["title"].lower() or "pin" in f["description"].lower()), None)
    assert pin_finding is not None
    assert pin_finding["severity"] in ("HIGH", "CRITICAL")
    # All findings must remain PENDING human reviewer approval
    assert all(f["reviewer_status"] == "PENDING" for f in findings)


@pytest.mark.asyncio
async def test_scenario_c_insufficient_evidence(client: AsyncClient):
    """
    Scenario C — Insufficient evidence
    Submit project claiming 10k TPS & SOC2 without code implementation.
    Verify system reports INSUFFICIENT_EVIDENCE rather than inventing proof.
    """
    repo = SAMPLE_PROJECTS_DIR / "insufficient_evidence_project"

    create_res = await client.post("/api/v1/reviews", json={"repo_url": str(repo)})
    review_id = create_res.json()["id"]

    start_res = await client.post(
        f"/api/v1/reviews/{review_id}/start",
        json={"run_sandbox": False, "llm_provider": "mock"},
    )
    assert start_res.status_code == 200
    data = start_res.json()

    assert data["insufficient_evidence_claims"] >= 2

    # Verify claim audit details
    claims_res = await client.get(f"/api/v1/agent/reviews/{review_id}/claims")
    claims_data = claims_res.json()
    insufficient = [e for e in claims_data["evidence_results"] if e["status"] == "INSUFFICIENT_EVIDENCE"]
    assert len(insufficient) >= 2

    # Guardrail check: insufficient evidence findings must be SUGGESTED, never VERIFIED
    findings_res = await client.get(f"/api/v1/reviews/{review_id}/findings")
    findings = findings_res.json()
    for f in findings:
        if "INSUFFICIENT_EVIDENCE" in (f.get("evidence") or ""):
            assert f["classification"] == "SUGGESTED"


@pytest.mark.asyncio
async def test_scenario_d_build_failure(client: AsyncClient):
    """
    Scenario D — Build or Test failure
    Submit failing test project. Confirm execution failure is captured and recorded as FAIL.
    """
    repo = SAMPLE_PROJECTS_DIR / "failing_test_project"

    create_res = await client.post("/api/v1/reviews", json={"repo_url": str(repo)})
    review_id = create_res.json()["id"]

    start_res = await client.post(
        f"/api/v1/reviews/{review_id}/start",
        json={"run_sandbox": True, "llm_provider": "mock"},
    )
    assert start_res.status_code == 200
    data = start_res.json()

    # The review detail must show failed tests
    detail_res = await client.get(f"/api/v1/reviews/{review_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["test_status"] in ("FAILED", "SKIPPED")
    assert detail["verdict"] in ("FAIL", "PASS_WITH_WARNINGS")


@pytest.mark.asyncio
async def test_scenario_e_github_issue_approval_workflow(client: AsyncClient):
    """
    Scenario E — GitHub issue drafting and human-in-the-loop approval
    Verify issue drafts are created, unpublished by default, editable,
    and require explicit human authorization before publishing.
    """
    repo = SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project"

    create_res = await client.post("/api/v1/reviews", json={"repo_url": str(repo)})
    review_id = create_res.json()["id"]

    await client.post(
        f"/api/v1/reviews/{review_id}/start",
        json={"run_sandbox": False, "llm_provider": "mock"},
    )

    # 1. Fetch generated drafts
    drafts_res = await client.get(f"/api/v1/reviews/{review_id}/github/drafts")
    assert drafts_res.status_code == 200
    drafts = drafts_res.json()
    assert len(drafts) >= 1

    # Security invariant: NO draft is automatically published
    assert all(d["published"] is False for d in drafts)
    assert all(d["github_issue_url"] is None for d in drafts)

    draft_id = drafts[0]["id"]

    # 2. Reviewer edits draft before approval
    patch_res = await client.patch(
        f"/api/v1/github/drafts/{draft_id}",
        json={
            "title": "[Hardware Review] Correct Pin Mismatch for Motor Controller",
            "body": "Detailed reviewer notes: motor PWM pin in main.cpp is configured to pin 5 instead of pin 9.",
            "labels": ["hardware-bug", "partspilot-approved"],
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "[Hardware Review] Correct Pin Mismatch for Motor Controller"

    # 3. Explicit reviewer approval checkpoint
    appr_res = await client.post(f"/api/v1/github/drafts/{draft_id}/approve")
    assert appr_res.status_code == 200

    # 4. Attempt to publish without GITHUB_TOKEN on non-remote repo returns clean error
    pub_res = await client.post(f"/api/v1/github/drafts/{draft_id}/publish")
    assert pub_res.status_code == 400
    assert "Cannot publish GitHub issue for a local or non-remote" in pub_res.json()["detail"]
