from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Any
from pydantic import BaseModel, Field, ConfigDict


class FeasibilityCategory(str, Enum):
    VERIFIED_FEASIBLE = "VERIFIED_FEASIBLE"
    CONDITIONALLY_FEASIBLE = "CONDITIONALLY_FEASIBLE"
    NOT_FEASIBLE = "NOT_FEASIBLE"


class DifficultyLevel(str, Enum):
    BEGINNER = "BEGINNER"
    INTERMEDIATE = "INTERMEDIATE"
    ADVANCED = "ADVANCED"


class ComplexityLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class CheckResult(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    UNKNOWN = "UNKNOWN"


class CheckSeverity(str, Enum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class WiringConnection(BaseModel):
    component: str = Field(..., description="Component name, e.g. HC-SR04")
    component_pin: str = Field(..., description="Pin name on component, e.g. TRIG or VCC")
    board_pin: str = Field(..., description="Pin on MCU board, e.g. D9, 5V, GND")
    wire_type: str = Field(default="jumper", description="e.g. Male-to-Female jumper wire")
    electrical_note: Optional[str] = Field(None, description="Important note: e.g. Series resistor 220 ohm required, or Common GND required")


class CompatibilityCheckResponse(BaseModel):
    id: Optional[str] = None
    check_category: str = Field(..., description="PIN, VOLTAGE, CURRENT_POWER, INTERFACE, QUANTITY, or WIRING")
    check_name: str
    result: CheckResult
    evidence: str
    explanation: str
    severity: CheckSeverity = CheckSeverity.INFO
    required_correction: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class OnePartAwayDetails(BaseModel):
    missing_component: str
    category: str
    required_specs: str
    why_needed: str
    suggested_alternatives: List[str] = Field(default_factory=list)


class ProjectCandidateBase(BaseModel):
    title: str
    description: str
    working_principle: str
    target_board: str = "Arduino Uno R3"
    difficulty: DifficultyLevel = DifficultyLevel.BEGINNER
    estimated_complexity: ComplexityLevel = ComplexityLevel.LOW

    required_components: List[Dict[str, Any]] = Field(default_factory=list)
    available_components: List[Dict[str, Any]] = Field(default_factory=list)
    missing_components: List[Dict[str, Any]] = Field(default_factory=list)

    is_one_part_away: bool = False
    one_part_away_details: Optional[Dict[str, Any]] = None

    feasibility_category: FeasibilityCategory = FeasibilityCategory.CONDITIONALLY_FEASIBLE
    ranking_score: float = 0.0
    ranking_reasons: List[str] = Field(default_factory=list)

    wiring_plan: List[Dict[str, Any]] = Field(default_factory=list)
    safety_warnings: List[str] = Field(default_factory=list)

    generated_code: Optional[str] = None
    required_libraries: List[str] = Field(default_factory=list)
    build_status: str = "PENDING"
    build_stdout: Optional[str] = None
    build_stderr: Optional[str] = None
    repair_attempts: int = 0
    repair_history: List[Dict[str, Any]] = Field(default_factory=list)

    reviewer_approved: bool = False
    reviewer_notes: Optional[str] = None
    is_saved: bool = False


class ProjectCandidateResponse(ProjectCandidateBase):
    id: str
    created_at: datetime
    updated_at: datetime
    compatibility_checks: List[CompatibilityCheckResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class ProjectGenerateRequest(BaseModel):
    target_board: Optional[str] = None
    difficulty: Optional[DifficultyLevel] = None
    include_one_part_away: bool = True
    max_candidates: int = Field(default=5, ge=1, le=10)


class ProjectGenerateResponse(BaseModel):
    generated_count: int
    projects: List[ProjectCandidateResponse]
    one_part_away_projects: List[ProjectCandidateResponse] = Field(default_factory=list)


class ProjectApprovalRequest(BaseModel):
    approved: bool = True
    notes: Optional[str] = None


class ProjectSaveRequest(BaseModel):
    is_saved: bool = True


class ProjectBuildResponse(BaseModel):
    project_id: str
    build_status: str
    exit_code: Optional[int] = None
    build_stdout: str = ""
    build_stderr: str = ""
    repair_attempts: int = 0
    success: bool


class ProjectReportResponse(BaseModel):
    project_id: str
    title: str
    verdict: str
    feasibility_category: str
    reviewer_approved: bool
    summary: str
    required_components: List[Dict[str, Any]]
    wiring_plan: List[Dict[str, Any]]
    safety_warnings: List[str]
    compatibility_checks: List[CompatibilityCheckResponse]
    generated_code: Optional[str]
    build_status: str
    markdown_report: str
