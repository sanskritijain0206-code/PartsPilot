import pytest
from pathlib import Path
from httpx import AsyncClient

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SAMPLE_PROJECTS_DIR = BASE_DIR / "sample_projects"


@pytest.mark.asyncio
async def test_api_detect_endpoint(client: AsyncClient):
    path = str(SAMPLE_PROJECTS_DIR / "good_python_project")
    response = await client.post("/api/v1/sandbox/detect", json={"path": path})

    assert response.status_code == 200
    data = response.json()
    assert data["project_type"] == "python"
    assert data["recommended_image"] == "partspilot-runner-python:latest"
    assert "pytest -v" in data["test_command"]


@pytest.mark.asyncio
async def test_api_detect_nonexistent_path(client: AsyncClient):
    response = await client.post("/api/v1/sandbox/detect", json={"path": "/invalid/path/12345"})
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_api_detect_rejects_paths_outside_allowed_roots(client: AsyncClient):
    response = await client.post("/api/v1/sandbox/detect", json={"path": "/etc"})
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_api_sandbox_requires_sign_in(anon_client: AsyncClient):
    path = str(SAMPLE_PROJECTS_DIR / "good_python_project")
    response = await anon_client.post("/api/v1/sandbox/detect", json={"path": path})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_api_execute_and_get_logs(client: AsyncClient):
    from app.sandbox.runner import DockerSandboxRunner

    if not DockerSandboxRunner().is_available:
        pytest.skip("Docker daemon unavailable; skipping live sandbox API test.")

    # 1. Create Review for a bundled sample project
    create_res = await client.post("/api/v1/reviews", json={"repo_url": "sample://good_python_project"})
    assert create_res.status_code == 201
    review_id = create_res.json()["id"]

    # 2. Trigger execution
    exec_res = await client.post(f"/api/v1/sandbox/reviews/{review_id}/execute")
    assert exec_res.status_code == 200
    exec_data = exec_res.json()
    assert exec_data["overall_success"] is True
    assert exec_data["project_type"] == "python"

    # 3. Retrieve logs
    logs_res = await client.get(f"/api/v1/sandbox/reviews/{review_id}/logs")
    assert logs_res.status_code == 200
    logs = logs_res.json()
    assert len(logs) == 2  # BUILD and TEST stages
    assert logs[0]["stage"] == "BUILD"
    assert logs[1]["stage"] == "TEST"
    assert "2 passed" in logs[1]["stdout"]
