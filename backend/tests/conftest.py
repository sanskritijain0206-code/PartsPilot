from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.agents import runner as agent_runner
from app.config import settings
from app.db.database import Base, get_db
from app.main import create_application

# Shared in-memory database (StaticPool lets the API and background agent see the same data)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(autouse=True)
def _test_settings(monkeypatch, tmp_path):
    # API tests don't start the background agent unless a test turns it on explicitly
    monkeypatch.setattr(settings, "AGENT_ENABLED", False)
    monkeypatch.setattr(settings, "LLM_PROVIDER", "mock")
    monkeypatch.setattr(settings, "GITHUB_TOKEN", None)
    monkeypatch.setattr(settings, "SANDBOX_WORKSPACE_DIR", str(tmp_path / "sandbox_runs"))
    monkeypatch.setattr(settings, "SECRET_KEY", "test-secret-key-for-pytest-only-0123456789")


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def session_factory(test_engine):
    factory = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)
    agent_runner.configure_session_factory(factory)
    yield factory
    agent_runner.configure_session_factory(None)


@pytest_asyncio.fixture(scope="function")
async def db_session(session_factory) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture(scope="function")
async def anon_client(session_factory) -> AsyncGenerator[AsyncClient, None]:
    """A client that is not signed in."""
    app = create_application()

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def signup(client: AsyncClient, email: str = "reviewer@example.com", password: str = "s3cret-pass",
                 name: str = "Test Reviewer") -> dict:
    res = await client.post("/api/v1/auth/signup", json={"email": email, "password": password, "full_name": name})
    assert res.status_code == 201, res.text
    return res.json()


@pytest_asyncio.fixture(scope="function")
async def client(anon_client: AsyncClient) -> AsyncGenerator[AsyncClient, None]:
    """A client signed in as a fresh reviewer account."""
    data = await signup(anon_client)
    anon_client.headers["Authorization"] = f"Bearer {data['access_token']}"
    yield anon_client
