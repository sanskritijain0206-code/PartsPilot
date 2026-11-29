from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class HardwareWorkflowState(BaseModel):
    # Input inventory
    raw_inventory: List[Dict[str, Any]] = Field(default_factory=list)
    target_board_preference: Optional[str] = None
    difficulty_preference: Optional[str] = None
    include_one_part_away: bool = True
    max_candidates: int = 5

    # Agent 1: Inventory Profile
    normalized_inventory: List[Dict[str, Any]] = Field(default_factory=list)
    available_microcontrollers: List[str] = Field(default_factory=list)
    inventory_categories: Dict[str, List[str]] = Field(default_factory=dict)
    missing_critical_specs: List[str] = Field(default_factory=list)

    # Agent 2: Component Research Records
    component_datasheets: Dict[str, Dict[str, Any]] = Field(default_factory=dict)

    # Agent 3: Generated Candidates
    project_candidates: List[Dict[str, Any]] = Field(default_factory=list)

    # Agent 4: Compatibility Verifications
    verified_candidates: List[Dict[str, Any]] = Field(default_factory=list)

    # Agent 5 & 6: Code Generation & Compilation
    active_project_index: int = 0
    current_repair_attempt: int = 0

    # Agent 7: Final Ranked Recommendations
    ranked_projects: List[Dict[str, Any]] = Field(default_factory=list)
    one_part_away_projects: List[Dict[str, Any]] = Field(default_factory=list)

    # Execution Trace / Audit Log
    execution_trace: List[Dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None
