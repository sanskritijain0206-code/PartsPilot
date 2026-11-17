import pytest
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.models import Review, ExecutionLog
from app.schemas.review import BuildStatus, TestStatus, ReviewStatus
from app.services.sandbox_service import SandboxService

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SAMPLE_PROJECTS_DIR = BASE_DIR / "sample_projects"


@pytest.fixture(scope="module")
def sandbox_service():
    service = SandboxService()
    if not service.runner.is_available:
        pytest.skip("Docker daemon unavailable; skipping sandbox service live tests.")
    return service


@pytest.mark.asyncio
async def test_execute_good_python_project(sandbox_service: SandboxService, db_session: AsyncSession):
    repo_path = SAMPLE_PROJECTS_DIR / "good_python_project"

    # Setup Review
    review = Review(repo_url=str(repo_path))
    db_session.add(review)
    await db_session.commit()
    await db_session.refresh(review)

    report = await sandbox_service.execute_review(
        db=db_session,
        review_id=review.id,
        repo_path=repo_path,
    )

    assert report.overall_success is True
    assert report.build_result.exit_code == 0
    assert report.test_result is not None
    assert report.test_result.exit_code == 0
    assert "2 passed" in report.test_result.stdout

    # Verify persisted review status
    q = select(Review).where(Review.id == review.id)
    res = await db_session.execute(q)
    saved_review = res.scalar_one()

    assert saved_review.project_type == "python"
    assert saved_review.build_status == BuildStatus.SUCCESS.value
    assert saved_review.test_status == TestStatus.PASSED.value
    assert len(saved_review.logs) == 2


@pytest.mark.asyncio
async def test_execute_failing_build_project(sandbox_service: SandboxService, db_session: AsyncSession):
    repo_path = SAMPLE_PROJECTS_DIR / "failing_build_project"

    review = Review(repo_url=str(repo_path))
    db_session.add(review)
    await db_session.commit()
    await db_session.refresh(review)

    report = await sandbox_service.execute_review(
        db=db_session,
        review_id=review.id,
        repo_path=repo_path,
    )

    assert report.overall_success is False
    assert report.build_result.exit_code != 0
    assert report.build_result.is_env_failure is False  # True code syntax error
    assert report.test_result is None  # Tests should not run if build fails

    # Verify persisted state
    q = select(Review).where(Review.id == review.id)
    res = await db_session.execute(q)
    saved_review = res.scalar_one()

    assert saved_review.build_status == BuildStatus.FAILED.value
    assert saved_review.test_status == TestStatus.SKIPPED.value


@pytest.mark.asyncio
async def test_execute_failing_test_project(sandbox_service: SandboxService, db_session: AsyncSession):
    repo_path = SAMPLE_PROJECTS_DIR / "failing_test_project"

    review = Review(repo_url=str(repo_path))
    db_session.add(review)
    await db_session.commit()
    await db_session.refresh(review)

    report = await sandbox_service.execute_review(
        db=db_session,
        review_id=review.id,
        repo_path=repo_path,
    )

    assert report.overall_success is False
    assert report.build_result.exit_code == 0
    assert report.test_result is not None
    assert report.test_result.exit_code != 0  # Tests failed
    assert "FAILED tests/test_failing.py" in report.test_result.stdout

    # Verify persisted state
    q = select(Review).where(Review.id == review.id)
    res = await db_session.execute(q)
    saved_review = res.scalar_one()

    assert saved_review.build_status == BuildStatus.SUCCESS.value
    assert saved_review.test_status == TestStatus.FAILED.value
