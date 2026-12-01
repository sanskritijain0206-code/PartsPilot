from datetime import datetime
from typing import Optional
from enum import Enum
from app.schemas.common import UTCDateTime
from pydantic import BaseModel, Field, ConfigDict


class FindingCategory(str, Enum):
    BUILD = "BUILD"
    TEST = "TEST"
    README_CLAIM = "README_CLAIM"
    BOM_HARDWARE = "BOM_HARDWARE"
    DEPENDENCY = "DEPENDENCY"
    SECURITY = "SECURITY"


class FindingClassification(str, Enum):
    VERIFIED = "VERIFIED"    # Backed by hard compiler, runtime, or AST proof
    SUGGESTED = "SUGGESTED"  # LLM heuristic or stylistic advice


class FindingSeverity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ReviewerStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MODIFIED = "MODIFIED"


class FindingBase(BaseModel):
    title: str = Field(..., max_length=256)
    description: str
    category: FindingCategory
    classification: FindingClassification = FindingClassification.SUGGESTED
    severity: FindingSeverity = FindingSeverity.MEDIUM
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    code_snippet: Optional[str] = None
    evidence: Optional[str] = None


class FindingCreate(FindingBase):
    pass


class FindingUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=256)
    description: Optional[str] = Field(None, min_length=1)
    severity: Optional[FindingSeverity] = None
    reviewer_status: Optional[ReviewerStatus] = None
    reviewer_notes: Optional[str] = None


class FindingResponse(FindingBase):
    id: str
    review_id: str
    reviewer_status: ReviewerStatus
    reviewer_notes: Optional[str] = None
    memory_hint: Optional[str] = None
    created_at: UTCDateTime
    updated_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)
