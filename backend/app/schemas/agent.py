from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.finding import (
    FindingCategory,
    FindingClassification,
    FindingSeverity,
)


class ClaimCategory(str, Enum):
    FUNCTIONALITY = "FUNCTIONALITY"
    HARDWARE_PIN = "HARDWARE_PIN"
    COMPONENT_BOM = "COMPONENT_BOM"
    DEPENDENCY = "DEPENDENCY"
    BUILD_TEST = "BUILD_TEST"
    CONFIGURATION = "CONFIGURATION"
    PERFORMANCE = "PERFORMANCE"
    SECURITY = "SECURITY"
    OTHER = "OTHER"


class EvidenceStatus(str, Enum):
    SUPPORTED = "SUPPORTED"
    VERIFIED = "VERIFIED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class BOMVerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"
    MISMATCHED = "MISMATCHED"
    NOT_FOUND = "NOT_FOUND"
    NEEDS_MANUAL_VERIFICATION = "NEEDS_MANUAL_VERIFICATION"


class VerdictOption(str, Enum):
    PASS = "PASS"
    PASS_WITH_WARNINGS = "PASS_WITH_WARNINGS"
    CONDITIONAL_PASS = "CONDITIONAL_PASS"
    NEEDS_REVISION = "NEEDS_REVISION"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"


class FileEntry(BaseModel):
    relative_path: str
    size_bytes: int
    language: Optional[str] = None
    role: str = "source"  # readme, source, test, config, manifest, bom, other


class RepositoryInventory(BaseModel):
    repo_root: str
    total_files_scanned: int = 0
    truncated: bool = False
    skipped_files_count: int = 0
    languages: List[str] = Field(default_factory=list)
    project_type: str = "unknown"
    build_system: str = "none"
    readme_files: List[str] = Field(default_factory=list)
    source_files: List[str] = Field(default_factory=list)
    test_files: List[str] = Field(default_factory=list)
    config_files: List[str] = Field(default_factory=list)
    manifest_files: List[str] = Field(default_factory=list)
    bom_files: List[str] = Field(default_factory=list)
    files: List[FileEntry] = Field(default_factory=list)


class ExtractedClaim(BaseModel):
    claim_id: str = Field(..., description="Unique claim identifier, e.g. CLAIM-001")
    original_text: str = Field(..., min_length=1, description="Verbatim or minimally trimmed claim text from README")
    category: ClaimCategory = ClaimCategory.OTHER
    source_file: str = "README.md"
    line_number: Optional[int] = None
    keywords: List[str] = Field(default_factory=list)


class ClaimExtractionOutput(BaseModel):
    claims: List[ExtractedClaim] = Field(default_factory=list)
    notes: Optional[str] = None


class CodeSnippet(BaseModel):
    file_path: str
    line_start: int
    line_end: int
    content: str
    matched_terms: List[str] = Field(default_factory=list)


class CodeEvidenceItem(BaseModel):
    file_path: str
    line_number: int = Field(..., ge=1)
    line_end: Optional[int] = Field(None, ge=1)
    snippet: str
    supports_claim: bool
    explanation: str


class ClaimEvidenceResult(BaseModel):
    claim_id: str
    claim_text: str
    status: EvidenceStatus
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_items: List[CodeEvidenceItem] = Field(default_factory=list)
    reasoning: str
    detected_placeholders: List[str] = Field(default_factory=list)


class BOMVerificationItem(BaseModel):
    component_name: str
    part_number: Optional[str] = None
    designator: Optional[str] = None
    quantity: int = 1
    category: str = "other"
    status: BOMVerificationStatus
    pin_assignment: Optional[str] = None
    code_references: List[Dict[str, Any]] = Field(default_factory=list)
    explanation: str
    raw_source: str = ""


class BOMVerificationSummary(BaseModel):
    total_components: int = 0
    verified_count: int = 0
    mismatched_count: int = 0
    not_found_count: int = 0
    needs_manual_count: int = 0
    items: List[BOMVerificationItem] = Field(default_factory=list)
    source_files: List[str] = Field(default_factory=list)


class BuildTestReport(BaseModel):
    build_executed: bool = False
    build_status: str = "SKIPPED"
    build_exit_code: Optional[int] = None
    build_stdout: str = ""
    build_stderr: str = ""
    test_executed: bool = False
    test_status: str = "SKIPPED"
    test_exit_code: Optional[int] = None
    test_stdout: str = ""
    test_stderr: str = ""
    duration_ms: int = 0
    is_env_failure: bool = False
    error_message: Optional[str] = None


class GitHubIssueDraftOutput(BaseModel):
    draft_id: str
    title: str
    body: str
    labels: List[str] = Field(default_factory=list)
    finding_id: Optional[str] = None
    suggested_fix: Optional[str] = None
    published: bool = False
    github_issue_url: Optional[str] = None


class AgentFinding(BaseModel):
    finding_id: Optional[str] = None
    title: str = Field(..., max_length=256)
    description: str
    category: FindingCategory
    classification: FindingClassification
    severity: FindingSeverity
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_status: EvidenceStatus
    claim_id: Optional[str] = None
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    code_snippet: Optional[str] = None
    evidence: str
    explanation: str
    why_it_matters: Optional[str] = None
    recommended_fix: Optional[str] = None


class CoordinatorOutput(BaseModel):
    findings: List[AgentFinding] = Field(default_factory=list)
    verdict_recommendation: VerdictOption = VerdictOption.CONDITIONAL_PASS
    summary: str
    justification_report: str
    risk_areas: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)


class NodeExecutionTrace(BaseModel):
    node: str
    status: str  # SUCCESS, FAILED, SKIPPED
    duration_ms: int = 0
    summary: str = ""
    error: Optional[str] = None


class AgentRunRequest(BaseModel):
    run_sandbox: bool = Field(
        default=True,
        description="If true, execute build and test stages inside isolated Docker sandbox",
    )
    llm_provider: Optional[str] = Field(
        default=None,
        description="Optional override for LLM provider (mock, gemini, openai, anthropic)",
    )


class AgentRunResponse(BaseModel):
    review_id: str
    status: str
    project_type: Optional[str] = None
    verdict_recommendation: Optional[str] = None
    summary: Optional[str] = None
    claims_extracted: int = 0
    verified_claims: int = 0
    contradicted_claims: int = 0
    insufficient_evidence_claims: int = 0
    findings_generated: int = 0
    bom_components_scanned: int = 0
    issue_drafts_generated: int = 0
    traces: List[NodeExecutionTrace] = Field(default_factory=list)
    error: Optional[str] = None


class ReviewClaimsResponse(BaseModel):
    review_id: str
    inventory: Optional[RepositoryInventory] = None
    claims: List[ExtractedClaim] = Field(default_factory=list)
    evidence_results: List[ClaimEvidenceResult] = Field(default_factory=list)
    traces: List[NodeExecutionTrace] = Field(default_factory=list)


class ReviewProgressResponse(BaseModel):
    review_id: str
    status: str
    current_stage: str
    completed_stages: List[str] = Field(default_factory=list)
    total_stages: int = 7
    percent_complete: int = 0
    latest_message: str = ""
    build_status: Optional[str] = None
    test_status: Optional[str] = None
    verdict: Optional[str] = None


class ReviewReportResponse(BaseModel):
    review_id: str
    repo_url: str
    project_type: Optional[str] = None
    verdict: Optional[str] = None
    verdict_summary: Optional[str] = None
    justification_report: Optional[str] = None
    findings: List[AgentFinding] = Field(default_factory=list)
    bom_summary: Optional[BOMVerificationSummary] = None
    claims: List[ExtractedClaim] = Field(default_factory=list)
    evidence_results: List[ClaimEvidenceResult] = Field(default_factory=list)
    build_test_report: Optional[BuildTestReport] = None
    issue_drafts: List[GitHubIssueDraftOutput] = Field(default_factory=list)
    created_at: str
    updated_at: str
