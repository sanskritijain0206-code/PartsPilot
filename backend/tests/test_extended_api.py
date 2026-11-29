from pathlib import Path
import pytest
from httpx import AsyncClient
from unittest.mock import AsyncMock, patch, MagicMock

SAMPLE_PROJECTS_DIR = Path(__file__).resolve().parent.parent.parent / "sample_projects"


@pytest.mark.asyncio
async def test_health_routes(client: AsyncClient):
    res1 = await client.get("/api/health")
    assert res1.status_code == 200
    assert res1.json()["status"] == "healthy"

    res2 = await client.get("/health")
    assert res2.status_code == 200


@pytest.mark.asyncio
async def test_repository_analyze_endpoint(client: AsyncClient):
    repo_path = str(SAMPLE_PROJECTS_DIR / "good_python_project")
    res = await client.post("/api/v1/repository/analyze", json={"repo_path": repo_path})
    assert res.status_code == 200
    data = res.json()
    assert data["project_type"] == "python"
    assert len(data["source_files"]) >= 1


@pytest.mark.asyncio
async def test_review_lifecycle_and_routes(client: AsyncClient):
    sample_path = str(SAMPLE_PROJECTS_DIR / "good_python_project")

    # 1. Create review
    create_res = await client.post("/api/v1/reviews", json={"repo_url": sample_path})
    assert create_res.status_code == 201
    review_id = create_res.json()["id"]

    # 2. Check initial progress
    prog_res = await client.get(f"/api/v1/reviews/{review_id}/progress")
    assert prog_res.status_code == 200
    assert prog_res.json()["status"] == "PENDING"

    # 3. Start review execution with deterministic mock
    start_res = await client.post(
        f"/api/v1/reviews/{review_id}/start",
        json={"run_sandbox": False, "llm_provider": "mock"},
    )
    assert start_res.status_code == 200
    start_data = start_res.json()
    assert start_data["status"] == "AWAITING_REVIEWER"
    assert start_data["verdict_recommendation"] == "PASS"

    # 4. Check updated progress
    prog_res2 = await client.get(f"/api/v1/reviews/{review_id}/progress")
    assert prog_res2.status_code == 200
    assert prog_res2.json()["percent_complete"] == 100

    # 5. Fetch final report
    report_res = await client.get(f"/api/v1/reviews/{review_id}/report")
    assert report_res.status_code == 200
    report_data = report_res.json()
    assert report_data["verdict"] == "PASS"
    assert report_data["project_type"] == "python"

    # 6. List findings with filter
    findings_res = await client.get(f"/api/v1/reviews/{review_id}/findings?severity=LOW")
    assert findings_res.status_code == 200
    assert isinstance(findings_res.json(), list)

    # 7. Check BOM endpoints
    bom_res = await client.get(f"/api/v1/reviews/{review_id}/bom")
    assert bom_res.status_code == 200
    bom_ver_res = await client.get(f"/api/v1/reviews/{review_id}/bom/verification")
    assert bom_ver_res.status_code == 200


@pytest.mark.asyncio
async def test_github_issue_draft_workflow(client: AsyncClient):
    sample_path = str(SAMPLE_PROJECTS_DIR / "bad_bom_arduino_project")

    # Create & run review
    c_res = await client.post("/api/v1/reviews", json={"repo_url": sample_path})
    review_id = c_res.json()["id"]

    start_res = await client.post(
        f"/api/v1/reviews/{review_id}/start",
        json={"run_sandbox": False, "llm_provider": "mock"},
    )
    assert start_res.status_code == 200

    # List drafts
    drafts_res = await client.get(f"/api/v1/reviews/{review_id}/github/drafts")
    assert drafts_res.status_code == 200
    drafts = drafts_res.json()
    assert len(drafts) >= 1
    draft_id = drafts[0]["id"]
    assert drafts[0]["published"] is False

    # Reviewer edits draft
    patch_res = await client.patch(
        f"/api/v1/github/drafts/{draft_id}",
        json={"title": "Updated Title: Pin Mismatch Alert", "body": "Custom reviewer body."},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["title"] == "Updated Title: Pin Mismatch Alert"

    # Reviewer approves draft
    appr_res = await client.post(f"/api/v1/github/drafts/{draft_id}/approve")
    assert appr_res.status_code == 200

    # Publish attempt on local repo returns 400 (only remote URLs publishable)
    pub_res = await client.post(f"/api/v1/github/drafts/{draft_id}/publish")
    assert pub_res.status_code == 400
    assert "Cannot publish GitHub issue for a local or non-remote" in pub_res.json()["detail"]


@pytest.mark.asyncio
async def test_review_cancel_endpoint(client: AsyncClient):
    create_res = await client.post("/api/v1/reviews", json={"repo_url": "https://github.com/looplab/demo"})
    review_id = create_res.json()["id"]

    cancel_res = await client.post(f"/api/v1/reviews/{review_id}/cancel")
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "FAILED"
