import pytest
from httpx import AsyncClient

from tests.conftest import signup


@pytest.mark.asyncio
async def test_signup_returns_token_and_user(anon_client: AsyncClient):
    data = await signup(anon_client, email="Alice@Example.com", name="Alice")
    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "alice@example.com"  # normalised
    assert data["user"]["full_name"] == "Alice"
    assert "hashed_password" not in data["user"]


@pytest.mark.asyncio
async def test_signup_rejects_duplicate_email_and_weak_password(anon_client: AsyncClient):
    await signup(anon_client, email="dup@example.com")
    dup = await anon_client.post("/api/v1/auth/signup",
                                 json={"email": "DUP@example.com", "password": "another-pass", "full_name": "X"})
    assert dup.status_code == 409
    weak = await anon_client.post("/api/v1/auth/signup",
                                  json={"email": "weak@example.com", "password": "short", "full_name": "X"})
    assert weak.status_code == 422
    bad_email = await anon_client.post("/api/v1/auth/signup",
                                       json={"email": "not-an-email", "password": "long-enough", "full_name": "X"})
    assert bad_email.status_code == 422


@pytest.mark.asyncio
async def test_login_success_and_failure(anon_client: AsyncClient):
    await signup(anon_client, email="bob@example.com", password="correct-horse")
    ok = await anon_client.post("/api/v1/auth/login", json={"email": "bob@example.com", "password": "correct-horse"})
    assert ok.status_code == 200
    assert ok.json()["user"]["email"] == "bob@example.com"

    wrong = await anon_client.post("/api/v1/auth/login", json={"email": "bob@example.com", "password": "wrong-pass"})
    assert wrong.status_code == 401
    unknown = await anon_client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "x"})
    assert unknown.status_code == 401


@pytest.mark.asyncio
async def test_protected_routes_require_token(anon_client: AsyncClient):
    for method, url in [("get", "/api/v1/auth/me"), ("get", "/api/v1/reviews"), ("post", "/api/v1/reviews"),
                        ("get", "/api/v1/reviews/samples"), ("get", "/api/v1/findings/x")]:
        res = await getattr(anon_client, method)(url)
        assert res.status_code == 401, url
    bad = await anon_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert bad.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_token(anon_client: AsyncClient):
    data = await signup(anon_client, email="carol@example.com")
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    assert (await anon_client.get("/api/v1/auth/me", headers=headers)).status_code == 200

    out = await anon_client.post("/api/v1/auth/logout", headers=headers)
    assert out.status_code == 204
    # The same token no longer works after signing out
    assert (await anon_client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    # Signing in again issues a new, working token
    again = await anon_client.post("/api/v1/auth/login", json={"email": "carol@example.com", "password": "s3cret-pass"})
    new_headers = {"Authorization": f"Bearer {again.json()['access_token']}"}
    assert (await anon_client.get("/api/v1/auth/me", headers=new_headers)).status_code == 200


@pytest.mark.asyncio
async def test_update_profile_rubric_and_change_password(client: AsyncClient):
    res = await client.patch("/api/v1/auth/me", json={"full_name": "Prof. Reviewer", "rubric": "Tests are mandatory."})
    assert res.status_code == 200
    assert res.json()["full_name"] == "Prof. Reviewer"
    assert res.json()["rubric"] == "Tests are mandatory."

    wrong = await client.post("/api/v1/auth/change-password",
                              json={"current_password": "nope", "new_password": "brand-new-pass"})
    assert wrong.status_code == 400
    ok = await client.post("/api/v1/auth/change-password",
                           json={"current_password": "s3cret-pass", "new_password": "brand-new-pass"})
    assert ok.status_code == 204
    login = await client.post("/api/v1/auth/login",
                              json={"email": "reviewer@example.com", "password": "brand-new-pass"})
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_reviews_are_private_to_their_owner(client: AsyncClient, anon_client: AsyncClient):
    created = await client.post("/api/v1/reviews", json={"repo_url": "https://github.com/looplab/private-check"})
    review_id = created.json()["id"]

    other = await signup(anon_client, email="other@example.com")
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert (await anon_client.get(f"/api/v1/reviews/{review_id}", headers=other_headers)).status_code == 404
    assert (await anon_client.delete(f"/api/v1/reviews/{review_id}", headers=other_headers)).status_code == 404
    listing = await anon_client.get("/api/v1/reviews", headers=other_headers)
    assert listing.json() == []
