"""Approval, GitHub publishing (with the GitHub API mocked) and report download."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Finding, GitHubIssueDraft, Review
from app.services import github_service


async def make_review(client: AsyncClient, db: AsyncSession, repo_url="https://github.com/looplab/demo") -> Review:
    me = (await client.get("/api/v1/auth/me")).json()
    review = Review(repo_url=repo_url, owner_id=me["id"], status="AWAITING_REVIEWER", verdict="FAIL",
                    verdict_summary="Fails review: tests fail.", justification_report="Tests fail in the sandbox.",
                    build_status="SUCCESS", test_status="FAILED", project_type="python")
    db.add(review)
    await db.flush()
    for title, status in [("Tests fail", "APPROVED"), ("README claim not backed", "REJECTED"), ("Pending one", "PENDING")]:
        f = Finding(review_id=review.id, title=title, description=f"{title} description", category="TEST",
                    classification="VERIFIED", severity="HIGH", reviewer_status=status, evidence="1 failed")
        db.add(f)
        await db.flush()
        db.add(GitHubIssueDraft(review_id=review.id, finding_id=f.id, title=title, body="draft", labels=["partspilot"]))
    await db.commit()
    return review


@pytest.fixture
def fake_github(monkeypatch):
    created = []

    def fake_create_issue(repo_full_name, title, body, labels):
        created.append({"repo": repo_full_name, "title": title, "body": body, "labels": labels})
        return f"https://github.com/{repo_full_name}/issues/{len(created)}"

    monkeypatch.setattr(github_service, "_create_issue", fake_create_issue)
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "test-token")
    return created


@pytest.mark.asyncio
async def test_publish_requires_approval(client, db_session, fake_github):
    review = await make_review(client, db_session)
    res = await client.post(f"/api/v1/reviews/{review.id}/publish")
    assert res.status_code == 409
    assert "Nothing is posted to GitHub without reviewer approval" in res.json()["detail"]
    assert fake_github == []


@pytest.mark.asyncio
async def test_publish_posts_only_approved_findings_and_note(client, db_session, fake_github):
    review = await make_review(client, db_session)
    approve = await client.post(f"/api/v1/reviews/{review.id}/decision",
                                json={"action": "APPROVE", "notes": "Looks right.", "verdict": "CONDITIONAL_PASS"})
    assert approve.status_code == 200
    assert approve.json()["verdict"] == "CONDITIONAL_PASS"

    res = await client.post(f"/api/v1/reviews/{review.id}/publish")
    assert res.status_code == 200, res.text
    data = res.json()
    assert [p["kind"] for p in data["published"]] == ["ISSUE", "NOTE"]
    assert [c["title"] for c in fake_github] == ["Tests fail", "PartsPilot review: Conditional Pass"]
    assert all(c["repo"] == "looplab/demo" for c in fake_github)
    assert "drafted with AI assistance" in fake_github[0]["body"]
    assert "Looks right." in fake_github[1]["body"]

    detail = (await client.get(f"/api/v1/reviews/{review.id}")).json()
    assert detail["status"] == "PUBLISHED"
    published = [d for d in detail["issue_drafts"] if d["published"]]
    assert {d["github_issue_url"] for d in published} == {
        "https://github.com/looplab/demo/issues/1", "https://github.com/looplab/demo/issues/2"}

    # Publishing again never duplicates issues
    again = await client.post(f"/api/v1/reviews/{review.id}/publish")
    assert again.status_code == 200
    assert len(fake_github) == 2


@pytest.mark.asyncio
async def test_publish_without_token_or_for_samples(client, db_session, monkeypatch):
    review = await make_review(client, db_session)
    await client.post(f"/api/v1/reviews/{review.id}/decision", json={"action": "APPROVE"})
    monkeypatch.setattr(settings, "GITHUB_TOKEN", None)
    res = await client.post(f"/api/v1/reviews/{review.id}/publish")
    assert res.status_code == 400 and "GITHUB_TOKEN" in res.json()["detail"]

    sample = await make_review(client, db_session, repo_url="sample://good_python_project")
    await client.post(f"/api/v1/reviews/{sample.id}/decision", json={"action": "APPROVE"})
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "x")
    res = await client.post(f"/api/v1/reviews/{sample.id}/publish")
    assert res.status_code == 400 and "Download report" in res.json()["detail"]


@pytest.mark.asyncio
async def test_github_errors_are_reported(client, db_session, monkeypatch):
    review = await make_review(client, db_session)
    await client.post(f"/api/v1/reviews/{review.id}/decision", json={"action": "APPROVE"})
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "bad")

    def denied(*args, **kwargs):
        raise github_service.GitHubPublishError("GitHub rejected the token (GITHUB_TOKEN is invalid or expired).")

    monkeypatch.setattr(github_service, "_create_issue", denied)
    res = await client.post(f"/api/v1/reviews/{review.id}/publish")
    assert res.status_code == 400 and "rejected the token" in res.json()["detail"]
    detail = (await client.get(f"/api/v1/reviews/{review.id}")).json()
    assert detail["status"] == "APPROVED"  # nothing was published, can retry


@pytest.mark.asyncio
async def test_editing_a_finding_updates_its_draft(client, db_session):
    review = await make_review(client, db_session)
    detail = (await client.get(f"/api/v1/reviews/{review.id}")).json()
    pending = next(f for f in detail["findings"] if f["title"] == "Pending one")
    res = await client.patch(f"/api/v1/findings/{pending['id']}",
                             json={"title": "Clearer title", "description": "Better explanation", "severity": "LOW"})
    assert res.json()["reviewer_status"] == "MODIFIED"
    detail = (await client.get(f"/api/v1/reviews/{review.id}")).json()
    draft = next(d for d in detail["issue_drafts"] if d["finding_id"] == pending["id"])
    assert draft["title"] == "Clearer title"
    assert "Better explanation" in draft["body"]


@pytest.mark.asyncio
async def test_download_report(client, db_session):
    review = await make_review(client, db_session)
    res = await client.get(f"/api/v1/reviews/{review.id}/report")
    assert res.status_code == 200
    assert "attachment" in res.headers["content-disposition"]
    text = res.text
    assert "# PartsPilot Review Report" in text
    assert "Tests fail" in text and "VERIFIED" in text
