import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Review


@pytest.mark.asyncio
async def test_create_and_get_review(client: AsyncClient):
    payload = {
        "repo_url": "https://github.com/looplab/test-repo",
        "commit_sha": "main",
    }
    create_res = await client.post("/api/v1/reviews", json=payload)
    assert create_res.status_code == 201
    created_data = create_res.json()
    review_id = created_data["id"]
    assert created_data["repo_url"] == payload["repo_url"]
    assert created_data["status"] == "PENDING"

    # Fetch detail
    get_res = await client.get(f"/api/v1/reviews/{review_id}")
    assert get_res.status_code == 200
    detail_data = get_res.json()
    assert detail_data["id"] == review_id
    assert detail_data["findings"] == []
    assert detail_data["logs"] == []
    assert detail_data["bom_records"] == []


@pytest.mark.asyncio
async def test_list_reviews(client: AsyncClient):
    for i in range(3):
        await client.post(
            "/api/v1/reviews",
            json={"repo_url": f"https://github.com/looplab/repo-{i}"},
        )

    list_res = await client.get("/api/v1/reviews")
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) >= 3


@pytest.mark.asyncio
async def test_reviewer_decision(client: AsyncClient, db_session: AsyncSession):
    create_res = await client.post(
        "/api/v1/reviews",
        json={"repo_url": "https://github.com/looplab/decision-repo"},
    )
    review_id = create_res.json()["id"]

    # Decisions are only allowed once the agent has finished
    early = await client.post(f"/api/v1/reviews/{review_id}/decision", json={"action": "APPROVE"})
    assert early.status_code == 409
    review = await db_session.get(Review, review_id)
    review.status = "AWAITING_REVIEWER"
    await db_session.commit()

    # Approve
    decision_payload = {
        "action": "APPROVE",
        "notes": "Verified all hardware pins and test logs. Code quality is high.",
    }
    decision_res = await client.post(
        f"/api/v1/reviews/{review_id}/decision",
        json=decision_payload,
    )
    assert decision_res.status_code == 200
    data = decision_res.json()
    assert data["status"] == "APPROVED"
    assert "Verified all hardware pins" in data["justification_report"]


@pytest.mark.asyncio
async def test_delete_review(client: AsyncClient):
    create_res = await client.post(
        "/api/v1/reviews",
        json={"repo_url": "https://github.com/looplab/to-delete"},
    )
    review_id = create_res.json()["id"]

    delete_res = await client.delete(f"/api/v1/reviews/{review_id}")
    assert delete_res.status_code == 204

    # Verify not found
    get_res = await client.get(f"/api/v1/reviews/{review_id}")
    assert get_res.status_code == 404
