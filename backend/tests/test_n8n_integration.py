"""n8n integration: API keys for the intake form, submitter details, and outgoing events."""

import pytest
from httpx import AsyncClient

from app.agents.runner import wait_for_review
from app.config import settings
from app.services import notify
from tests.test_agent_pipeline import FakeSandbox, ok, use_fake_sandbox


@pytest.fixture
def captured(monkeypatch):
    """Turns notifications on and captures every event instead of sending it."""
    events = []

    async def fake_post(payload):
        events.append(payload)
        return True, f"Sent '{payload['event']}' to n8n."

    monkeypatch.setattr(settings, "N8N_WEBHOOK_URL", "http://n8n.test/webhook/partspilot-events")
    monkeypatch.setattr(settings, "N8N_WEBHOOK_TOKEN", "secret-token")
    monkeypatch.setattr(notify, "post_event", fake_post)
    return events


async def create_key(client: AsyncClient) -> str:
    res = await client.post("/api/v1/integrations/api-keys", json={"name": "n8n"})
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["key"].startswith("pp_") and data["prefix"] == data["key"][:10]
    return data["key"]


@pytest.mark.asyncio
async def test_api_key_lifecycle_and_auth(client: AsyncClient, anon_client: AsyncClient):
    key = await create_key(client)
    listing = (await client.get("/api/v1/integrations/api-keys")).json()
    assert len(listing) == 1 and "key" not in listing[0]  # the full key is never shown again

    # n8n authenticates with X-API-Key (no browser session)
    auth = {"X-API-Key": key}
    me = await anon_client.get("/api/v1/auth/me", headers=auth)
    assert me.status_code == 200 and me.json()["email"] == "reviewer@example.com"
    assert (await anon_client.get("/api/v1/reviews", headers={"X-API-Key": "pp_wrong"})).status_code == 401

    # Deleting the key locks n8n out
    await client.delete(f"/api/v1/integrations/api-keys/{listing[0]['id']}")
    assert (await anon_client.get("/api/v1/auth/me", headers=auth)).status_code == 401


@pytest.mark.asyncio
async def test_n8n_submission_records_submitter(client: AsyncClient, anon_client: AsyncClient):
    key = await create_key(client)
    res = await anon_client.post(
        "/api/v1/reviews",
        headers={"X-API-Key": key, "User-Agent": "n8n-partspilot"},
        json={"repo_url": "https://github.com/asha/robot", "submitter_name": "Asha", "submitter_email": "asha@student.example"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["source"] == "n8n" and data["submitter_name"] == "Asha" and data["submitter_email"] == "asha@student.example"

    web = await client.post("/api/v1/reviews", json={"repo_url": "https://github.com/asha/other"})
    assert web.json()["source"] == "web"

    bad = await anon_client.post("/api/v1/reviews", headers={"X-API-Key": key},
                                 json={"repo_url": "https://github.com/a/b", "submitter_email": "not-an-email"})
    assert bad.status_code == 422


@pytest.mark.asyncio
async def test_completed_review_notifies_n8n(client: AsyncClient, monkeypatch, captured):
    monkeypatch.setattr(settings, "AGENT_ENABLED", True)
    use_fake_sandbox(monkeypatch, FakeSandbox([ok(), ok("2 passed")]))
    created = await client.post("/api/v1/reviews", json={
        "repo_url": "sample://good_python_project", "submitter_name": "Asha", "submitter_email": "asha@student.example"})
    review_id = created.json()["id"]
    await wait_for_review(review_id)
    # The notification is sent right after the agent finishes
    for _ in range(50):
        if captured:
            break
        import asyncio
        await asyncio.sleep(0.05)

    assert [e["event"] for e in captured] == ["review.completed"]
    event = captured[0]
    assert event["review"]["id"] == review_id
    assert event["review"]["verdict"] == "PASS"
    assert event["review"]["url"].endswith(f"/reviews/{review_id}")
    assert event["review"]["submitter_email"] == "asha@student.example"
    assert event["reviewer"]["email"] == "reviewer@example.com"

    detail = (await client.get(f"/api/v1/reviews/{review_id}")).json()
    assert detail["events"][-1]["step"] == "NOTIFY" and detail["events"][-1]["level"] == "SUCCESS"


@pytest.mark.asyncio
async def test_test_endpoint_and_disabled_state(client: AsyncClient, monkeypatch, captured):
    res = await client.post("/api/v1/integrations/n8n/test")
    assert res.status_code == 200 and res.json()["ok"] is True
    assert captured[-1]["event"] == "test" and captured[-1]["reviewer"]["email"] == "reviewer@example.com"

    monkeypatch.setattr(settings, "N8N_WEBHOOK_URL", None)
    res = await client.post("/api/v1/integrations/n8n/test")
    assert res.status_code == 400
    status = (await client.get("/api/v1/integrations/status")).json()
    assert status["n8n_webhook_configured"] is False


@pytest.mark.asyncio
async def test_post_event_sends_token_and_reports_errors(monkeypatch):
    sent = {}

    class FakeResponse:
        def __init__(self, code):
            self.status_code = code

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, json, headers):
            sent.update(url=url, json=json, headers=headers)
            return FakeResponse(sent.get("code", 200))

    monkeypatch.setattr(notify.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "N8N_WEBHOOK_URL", "http://n8n.test/webhook/partspilot-events")
    monkeypatch.setattr(settings, "N8N_WEBHOOK_TOKEN", "secret-token")
    ok_, msg = await notify.post_event({"event": "test"})
    assert ok_ and sent["headers"]["X-PartsPilot-Token"] == "secret-token"

    sent["code"] = 404
    ok_, msg = await notify.post_event({"event": "test"})
    assert not ok_ and "workflow imported and active" in msg


@pytest.mark.asyncio
async def test_approval_emails_student_with_approved_findings(client: AsyncClient, monkeypatch, captured):
    monkeypatch.setattr(settings, "AGENT_ENABLED", True)
    use_fake_sandbox(monkeypatch, FakeSandbox([ok(), ok("2 passed")]))
    created = await client.post("/api/v1/reviews", json={
        "repo_url": "sample://readme_claims_project", "submitter_name": "Asha",
        "submitter_email": "asha@student.example"})
    review_id = created.json()["id"]
    await wait_for_review(review_id)

    detail = (await client.get(f"/api/v1/reviews/{review_id}")).json()
    findings = detail["findings"]
    assert findings
    await client.patch(f"/api/v1/findings/{findings[0]['id']}", json={"reviewer_status": "APPROVED"})
    for f in findings[1:]:
        await client.patch(f"/api/v1/findings/{f['id']}", json={"reviewer_status": "REJECTED"})

    captured.clear()
    res = await client.post(f"/api/v1/reviews/{review_id}/decision",
                            json={"action": "APPROVE", "notes": "Fix the README please."})
    assert res.status_code == 200, res.text

    approved = [e for e in captured if e["event"] == "review.approved"]
    assert len(approved) == 1
    event = approved[0]
    assert event["review"]["submitter_email"] == "asha@student.example"
    assert [f["title"] for f in event["approved_findings"]] == [findings[0]["title"]]
    assert event["reviewer_notes"] == "Fix the README please."
