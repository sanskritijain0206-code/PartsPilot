from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum
from app.schemas.common import UTCDateTime
from pydantic import BaseModel, ConfigDict, EmailStr, Field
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


class AgentEventResponse(BaseModel):
    id: str
    sequence: int
    step: str
    level: str
    message: str
    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)


class ExecutionLogResponse(BaseModel):
    id: str
    stage: str
    exit_code: Optional[int] = None
    stdout: str
    stderr: str
    duration_ms: Optional[int] = None
    is_env_failure: bool
    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)


class ReviewCreate(BaseModel):
    repo_url: str = Field(
        ...,
        max_length=512,
        description="Public GitHub repository URL (https://github.com/owner/repo) or a bundled sample (sample://name)",
    )
    commit_sha: Optional[str] = Field(None, max_length=64, description="Optional branch, tag or commit SHA to review")
    rubric: Optional[str] = Field(None, max_length=8000, description="Optional rubric for this review only")
    submitter_name: Optional[str] = Field(None, max_length=128, description="Student/author who submitted the project")
    submitter_email: Optional[EmailStr] = Field(None, description="Where to send the result (used by n8n)")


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
    current_step: Optional[str] = None
    error_message: Optional[str] = None
    submitter_name: Optional[str] = None
    submitter_email: Optional[str] = None
    source: str = "web"
    findings_count: int = 0
    pending_count: int = 0
    created_at: UTCDateTime
    updated_at: UTCDateTime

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
    rubric: Optional[str] = None
    current_step: Optional[str] = None
    submitter_name: Optional[str] = None
    submitter_email: Optional[str] = None
    source: str = "web"
    created_at: UTCDateTime
    updated_at: UTCDateTime

    events: List[AgentEventResponse] = []
    findings: List[FindingResponse] = []
    logs: List[ExecutionLogResponse] = []
    bom_records: List[BOMRecordResponse] = []
    issue_drafts: List[GitHubIssueDraftResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ReviewerDecisionRequest(BaseModel):
    action: str = Field(..., description="APPROVE, REJECT, or REQUEST_CHANGES")
    notes: Optional[str] = Field(None, max_length=8000, description="Reviewer feedback or justification notes")
    verdict: Optional[Verdict] = Field(None, description="Optional reviewer override of the agent's verdict")


class PublishResultItem(BaseModel):
    draft_id: str
    title: str
    kind: str
    url: Optional[str] = None
    error: Optional[str] = None


class PublishResponse(BaseModel):
    review_id: str
    published: List[PublishResultItem] = []
    failed: List[PublishResultItem] = []


class SampleProject(BaseModel):
    name: str
    url: str
    description: str
