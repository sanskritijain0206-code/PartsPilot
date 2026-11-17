import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import Review, Finding, ExecutionLog, BOMRecord, GitHubIssueDraft


@pytest.mark.asyncio
async def test_review_creation_and_cascade(db_session: AsyncSession):
    # Create Review
    review = Review(
        repo_url="https://github.com/looplab/sample-iot",
        commit_sha="a1b2c3d",
        status="PENDING",
        project_type="platformio",
    )
    db_session.add(review)
    await db_session.flush()

    # Add child finding
    finding = Finding(
        review_id=review.id,
        title="Pin Mismatch in Motor Controller",
        description="BOM specifies Pin D9 for PWM, firmware configures Pin 5.",
        category="BOM_HARDWARE",
        classification="VERIFIED",
        severity="HIGH",
        file_path="src/main.cpp",
        line_number=42,
        code_snippet="analogWrite(5, speed);",
        evidence="Found #define MOTOR_PWM 5 in src/main.cpp",
    )
    db_session.add(finding)

    # Add child execution log
    log = ExecutionLog(
        review_id=review.id,
        stage="BUILD",
        exit_code=0,
        stdout="PlatformIO build succeeded",
        stderr="",
        duration_ms=1200,
        is_env_failure=False,
    )
    db_session.add(log)

    # Add child BOM record
    bom = BOMRecord(
        review_id=review.id,
        component_name="L298N Motor Driver",
        part_number="L298N",
        quantity=1,
        designator="U1",
        detected_in_code=True,
        discrepancy_type="PIN_MISMATCH",
        details="PWM pin in code (Pin 5) does not match schematic label (Pin 9).",
    )
    db_session.add(bom)

    # Add GitHub issue draft
    draft = GitHubIssueDraft(
        review_id=review.id,
        title="[PartsPilot] Fix Motor Driver PWM Pin Assignment",
        body="## Issue Details\nBOM states Pin 9, code uses Pin 5.",
        labels=["bug", "hardware-mismatch"],
        published=False,
    )
    db_session.add(draft)

    await db_session.commit()

    # Verify relationships query
    q = select(Review).where(Review.id == review.id)
    res = await db_session.execute(q)
    fetched_review = res.scalar_one()

    assert fetched_review.repo_url == "https://github.com/looplab/sample-iot"
    assert len(fetched_review.findings) == 1
    assert fetched_review.findings[0].classification == "VERIFIED"
    assert len(fetched_review.logs) == 1
    assert fetched_review.logs[0].exit_code == 0
    assert len(fetched_review.bom_records) == 1
    assert fetched_review.bom_records[0].discrepancy_type == "PIN_MISMATCH"
    assert len(fetched_review.issue_drafts) == 1

    # Verify Cascade Delete
    await db_session.delete(fetched_review)
    await db_session.commit()

    findings_res = await db_session.execute(select(Finding).where(Finding.review_id == review.id))
    assert len(findings_res.scalars().all()) == 0

    logs_res = await db_session.execute(select(ExecutionLog).where(ExecutionLog.review_id == review.id))
    assert len(logs_res.scalars().all()) == 0

    bom_res = await db_session.execute(select(BOMRecord).where(BOMRecord.review_id == review.id))
    assert len(bom_res.scalars().all()) == 0
