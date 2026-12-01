from typing import Optional, List, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict


class ProjectType(str, Enum):
    PYTHON = "python"
    NODE = "node"
    PLATFORMIO = "platformio"
    ARDUINO = "arduino"
    HYBRID = "hybrid"
    UNKNOWN = "unknown"


class BuildSystem(str, Enum):
    PYPROJECT = "pyproject.toml"
    REQUIREMENTS = "requirements.txt"
    NPM = "npm"
    PLATFORMIO = "platformio"
    ARDUINO_CLI = "arduino-cli"
    CUSTOM = "custom"
    NONE = "none"


class ProjectDetectionResponse(BaseModel):
    project_type: ProjectType
    build_system: BuildSystem
    manifest_files: List[str] = []
    test_framework: Optional[str] = None
    recommended_image: str
    build_command: Optional[str] = None
    test_command: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class ExecutionResult(BaseModel):
    stage: str  # BUILD, TEST
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    is_env_failure: bool = False
    timed_out: bool = False
    oom_killed: bool = False
    error_message: Optional[str] = None
    command: Optional[str] = None
    setup_command: Optional[str] = None
    setup_exit_code: Optional[int] = None

    @property
    def succeeded(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and not self.oom_killed and not self.is_env_failure


class ExecuteReviewRequest(BaseModel):
    custom_build_command: Optional[str] = None
    custom_test_command: Optional[str] = None
    timeout_seconds: Optional[int] = Field(None, ge=1, le=300)


class SandboxExecutionReport(BaseModel):
    review_id: str
    project_type: str
    build_result: ExecutionResult
    test_result: Optional[ExecutionResult] = None
    overall_success: bool
    summary: str
