from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum
from pydantic import BaseModel, HttpUrl, Field, ConfigDict
from app.schemas.finding import FindingResponse
from app.schemas.bom import BOMRecordResponse
from app.schemas.issue import GitHubIssueDraftResponse


class ReviewStatus(str, Enum):
    PENDING = "PENDING"
    CLONING = "CLONING"
    ANALYZING = "ANALYZING"
    BUILDING = "BUILDING"
    TESTING = "TESTING"
    AUDITING = "AUDITING"
    AWAITING_REVIEWER = "AWAITING_REVIEWER"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"


class BuildStatus(str, Enum):
    PENDING = "PENDING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    ENV_FAILURE = "ENV_FAILURE"


class TestStatus(str, Enum):
    __test__ = False
    PENDING = "PENDING"
    PASSED = "PASSED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    NO_TESTS = "NO_TESTS"


class Verdict(str, Enum):
    PASS = "PASS"
    CONDITIONAL_PASS = "CONDITIONAL_PASS"
    FAIL = "FAIL"


class ExecutionLogResponse(BaseModel):
    id: str
    stage: str
    exit_code: Optional[int] = None
    stdout: str
    stderr: str
    duration_ms: Optional[int] = None
    is_env_failure: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewCreate(BaseModel):
    repo_url: str = Field(..., description="Public or accessible GitHub repository URL")
    commit_sha: Optional[str] = Field(None, description="Optional specific commit SHA to audit")


class ReviewSummaryResponse(BaseModel):
    id: str
    repo_url: str
    commit_sha: Optional[str] = None
    status: ReviewStatus
    project_type: Optional[str] = None
    build_status: Optional[BuildStatus] = None
    test_status: Optional[TestStatus] = None
    verdict: Optional[Verdict] = None
    verdict_summary: Optional[str] = None
    findings_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewDetailResponse(BaseModel):
    id: str
    repo_url: str
    commit_sha: Optional[str] = None
    status: ReviewStatus
    project_type: Optional[str] = None
    build_status: Optional[BuildStatus] = None
    test_status: Optional[TestStatus] = None
    verdict: Optional[Verdict] = None
    verdict_summary: Optional[str] = None
    justification_report: Optional[str] = None
    raw_metadata: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    findings: List[FindingResponse] = []
    logs: List[ExecutionLogResponse] = []
    bom_records: List[BOMRecordResponse] = []
    issue_drafts: List[GitHubIssueDraftResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ReviewerDecisionRequest(BaseModel):
    action: str = Field(..., description="APPROVE, REJECT, or REQUEST_CHANGES")
    notes: Optional[str] = Field(None, description="Reviewer feedback or justification notes")
