from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_db
from app.db.models import Finding
from app.schemas.finding import FindingResponse, FindingUpdate

router = APIRouter()


@router.get("/{finding_id}", response_model=FindingResponse)
async def get_finding(finding_id: str, db: AsyncSession = Depends(get_db)):
    """
    Retrieves a single finding.
    """
    query = select(Finding).where(Finding.id == finding_id)
    result = await db.execute(query)
    finding = result.scalar_one_or_none()

    if not finding:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Finding with id '{finding_id}' not found.",
        )
    return finding


@router.patch("/{finding_id}", response_model=FindingResponse)
async def update_finding(
    finding_id: str,
    payload: FindingUpdate,
    db: AsyncSession = Depends(get_db),
):
    """
    Reviewer moderation: Approve, reject, modify, or add notes to a finding.
    """
    query = select(Finding).where(Finding.id == finding_id)
    result = await db.execute(query)
    finding = result.scalar_one_or_none()

    if not finding:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Finding with id '{finding_id}' not found.",
        )

    if payload.title is not None:
        finding.title = payload.title
    if payload.description is not None:
        finding.description = payload.description
    if payload.severity is not None:
        finding.severity = payload.severity.value
    if payload.reviewer_status is not None:
        finding.reviewer_status = payload.reviewer_status.value
    if payload.reviewer_notes is not None:
        finding.reviewer_notes = payload.reviewer_notes

    await db.commit()
    await db.refresh(finding)
    return finding
