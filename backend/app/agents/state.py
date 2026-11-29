from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.agent import (
    AgentFinding,
    BOMVerificationSummary,
    BuildTestReport,
    ClaimEvidenceResult,
    ExtractedClaim,
    GitHubIssueDraftOutput,
    NodeExecutionTrace,
    RepositoryInventory,
)


class ReviewAgentState(BaseModel):
    """
    Strongly typed LangGraph state passed across all 7 PartsPilot review nodes:
    1. Repository Analyzer
    2. README Claim Extractor
    3. Code Evidence Analyzer
    4. Build and Test Agent
    5. BOM Verification Agent
    6. Review and Verdict Agent
    7. GitHub Issue Drafting Agent
    """

    # Input context
    review_id: str
    repo_path: str
    allowed_base_dir: Optional[str] = None
    execution_context: Dict[str, Any] = Field(default_factory=dict)
    run_sandbox: bool = True

    # Node 1: Repository Analyzer output
    inventory: Optional[RepositoryInventory] = None
    readme_text: Optional[str] = None
    readme_source_file: Optional[str] = None

    # Node 2: README Claim Extractor output
    claims: List[ExtractedClaim] = Field(default_factory=list)

    # Node 3: Code Evidence Analyzer output
    evidence_results: List[ClaimEvidenceResult] = Field(default_factory=list)

    # Node 4: Build and Test Agent output
    build_test_report: Optional[BuildTestReport] = None

    # Node 5: BOM Verification Agent output
    bom_summary: Optional[BOMVerificationSummary] = None

    # Node 6: Review and Verdict Agent output
    findings: List[AgentFinding] = Field(default_factory=list)
    verdict_recommendation: Optional[str] = None
    summary: Optional[str] = None
    justification_report: Optional[str] = None
    risk_areas: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)

    # Node 7: GitHub Issue Drafting Agent output
    issue_drafts: List[GitHubIssueDraftOutput] = Field(default_factory=list)

    # Diagnostics, traces, and fatal error tracking
    traces: List[NodeExecutionTrace] = Field(default_factory=list)
    fatal_error: Optional[str] = None
