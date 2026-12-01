import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_root_endpoint(client: AsyncClient):
    from app.main import FRONTEND_DIST

    response = await client.get("/")
    assert response.status_code == 200
    if (FRONTEND_DIST / "index.html").is_file():
        # Built frontend is served by the backend (production mode), including client-side routes
        assert '<div id="root">' in response.text
        deep = await client.get("/reviews/some-id")
        assert deep.status_code == 200 and '<div id="root">' in deep.text
    else:
        data = response.json()
        assert data["app"] == "PartsPilot"
        assert "health" in data


@pytest.mark.asyncio
async def test_health_check_endpoint(client: AsyncClient):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["app_name"] == "PartsPilot"
    assert data["database"] == "ok"
    assert "docker" in data
    assert "llm_provider" in data
