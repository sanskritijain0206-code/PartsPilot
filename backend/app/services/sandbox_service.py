import os
import logging
from pathlib import Path
from typing import Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Review, ExecutionLog
from app.schemas.review import ReviewStatus, BuildStatus, TestStatus
from app.schemas.sandbox import (
    ProjectDetectionResponse,
    ExecutionResult,
    SandboxExecutionReport,
    ExecuteReviewRequest,
)
from app.sandbox.detector import BuildStrategyDetector
from app.sandbox.runner import DockerSandboxRunner

logger = logging.getLogger("partspilot.sandbox_service")


class SandboxService:
    """
    Coordinates repository inspection, isolated Docker container execution,
    result parsing, and persistence into the database layer.
    """

    def __init__(self, runner: Optional[DockerSandboxRunner] = None):
        self.runner = runner or DockerSandboxRunner()

    def detect_repository(self, repo_path: Path) -> ProjectDetectionResponse:
        """
        Inspects repository files to determine language, build system, and runners.
        """
        return BuildStrategyDetector.detect(repo_path)

    async def execute_review(
        self,
        db: AsyncSession,
        review_id: str,
        repo_path: Path,
        request: Optional[ExecuteReviewRequest] = None,
    ) -> SandboxExecutionReport:
        """
        Executes the build and test lifecycle for a given review in isolated containers.
        Records logs and status updates in the database.
        """
        # Fetch review
        query = select(Review).options(selectinload(Review.logs)).where(Review.id == review_id)
        result = await db.execute(query)
        review = result.scalar_one_or_none()
        if not review:
            raise ValueError(f"Review with id '{review_id}' does not exist.")

        repo_path = Path(repo_path)
        detection = self.detect_repository(repo_path)

        # Update review metadata
        review.project_type = detection.project_type.value
        review.raw_metadata = {
            "build_system": detection.build_system.value,
            "manifest_files": detection.manifest_files,
            "recommended_image": detection.recommended_image,
            "test_framework": detection.test_framework,
        }
        review.status = ReviewStatus.BUILDING.value
        await db.commit()

        # Determine commands and image
        runner_image = detection.recommended_image
        build_cmd = (
            request.custom_build_command
            if request and request.custom_build_command
            else detection.build_command
        )
        test_cmd = (
            request.custom_test_command
            if request and request.custom_test_command
            else detection.test_command
        )
        timeout = request.timeout_seconds if request else None

        # 1. Execute Build Stage
        if build_cmd:
            build_res = self.runner.execute(
                image=runner_image,
                command=build_cmd,
                repo_path=repo_path,
                timeout_seconds=timeout,
                stage="BUILD",
            )
        else:
            build_res = ExecutionResult(
                stage="BUILD",
                exit_code=0,
                stdout="No explicit build step required for this project type.",
                stderr="",
                duration_ms=0,
                is_env_failure=False,
            )

        # Log build execution
        build_log = ExecutionLog(
            review_id=review.id,
            stage="BUILD",
            exit_code=build_res.exit_code,
            stdout=build_res.stdout,
            stderr=build_res.stderr,
            duration_ms=build_res.duration_ms,
            is_env_failure=build_res.is_env_failure,
        )
        db.add(build_log)

        # Update build status
        if build_res.is_env_failure:
            review.build_status = BuildStatus.ENV_FAILURE.value
        elif build_res.exit_code == 0:
            review.build_status = BuildStatus.SUCCESS.value
        else:
            review.build_status = BuildStatus.FAILED.value

        test_res: Optional[ExecutionResult] = None

        # 2. Execute Test Stage (only if build didn't fail with real code error)
        if review.build_status in [BuildStatus.SUCCESS.value, BuildStatus.SKIPPED.value]:
            if test_cmd:
                review.status = ReviewStatus.TESTING.value
                await db.commit()

                test_res = self.runner.execute(
                    image=runner_image,
                    command=test_cmd,
                    repo_path=repo_path,
                    timeout_seconds=timeout,
                    stage="TEST",
                )

                test_log = ExecutionLog(
                    review_id=review.id,
                    stage="TEST",
                    exit_code=test_res.exit_code,
                    stdout=test_res.stdout,
                    stderr=test_res.stderr,
                    duration_ms=test_res.duration_ms,
                    is_env_failure=test_res.is_env_failure,
                )
                db.add(test_log)

                if test_res.is_env_failure:
                    review.test_status = TestStatus.SKIPPED.value
                elif test_res.exit_code == 0:
                    review.test_status = TestStatus.PASSED.value
                else:
                    review.test_status = TestStatus.FAILED.value
            else:
                review.test_status = TestStatus.NO_TESTS.value
        else:
            review.test_status = TestStatus.SKIPPED.value

        # Finalize review status
        overall_success = (
            review.build_status == BuildStatus.SUCCESS.value
            and review.test_status in [TestStatus.PASSED.value, TestStatus.NO_TESTS.value]
        )

        if overall_success:
            review.status = ReviewStatus.AUDITING.value
        elif review.build_status == BuildStatus.ENV_FAILURE.value:
            review.status = ReviewStatus.FAILED.value
            review.error_message = "Environment failure during build: " + (build_res.error_message or build_res.stderr[:200])
        else:
            review.status = ReviewStatus.AUDITING.value  # Continue to audit findings even on code failure

        await db.commit()
        await db.refresh(review)

        summary_parts = [f"Project detected as {detection.project_type.value}."]
        summary_parts.append(f"Build: {review.build_status}.")
        summary_parts.append(f"Tests: {review.test_status}.")

        return SandboxExecutionReport(
            review_id=review.id,
            project_type=review.project_type,
            build_result=build_res,
            test_result=test_res,
            overall_success=overall_success,
            summary=" ".join(summary_parts),
        )
