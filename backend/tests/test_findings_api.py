import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import Review, Finding


@pytest.mark.asyncio
async def test_update_finding(client: AsyncClient, db_session: AsyncSession):
    # Setup review and finding directly in DB, owned by the signed-in reviewer
    me = (await client.get("/api/v1/auth/me")).json()
    review = Review(repo_url="https://github.com/looplab/findings-test", owner_id=me["id"], status="AWAITING_REVIEWER")
    db_session.add(review)
    await db_session.flush()

    finding = Finding(
        review_id=review.id,
        title="BOM Missing Component",
        description="BMP280 sensor is present in BOM but never instantiated in code.",
        category="BOM_HARDWARE",
        classification="VERIFIED",
        severity="HIGH",
        reviewer_status="PENDING",
    )
    db_session.add(finding)
    await db_session.commit()

    # Get finding
    get_res = await client.get(f"/api/v1/findings/{finding.id}")
    assert get_res.status_code == 200
    assert get_res.json()["title"] == "BOM Missing Component"

    # Moderate finding: Approve and add reviewer notes
    patch_res = await client.patch(
        f"/api/v1/findings/{finding.id}",
        json={
            "reviewer_status": "APPROVED",
            "reviewer_notes": "Confirmed BMP280 is missing from both main.cpp and platformio.ini dependencies.",
            "severity": "CRITICAL",
        },
    )
    assert patch_res.status_code == 200
    data = patch_res.json()
    assert data["reviewer_status"] == "APPROVED"
    assert data["severity"] == "CRITICAL"
    assert "Confirmed BMP280 is missing" in data["reviewer_notes"]
