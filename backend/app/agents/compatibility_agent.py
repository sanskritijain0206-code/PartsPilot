from typing import Dict, List, Any
from app.agents.hardware_state import HardwareWorkflowState
from app.services.hardware_verifier import HardwareVerifier


class CompatibilityVerificationAgent:
    """
    Agent 4: Hardware Compatibility Verification Agent
    Executes rigorous deterministic verification for every project candidate against the user inventory.
    """

    @classmethod
    def run(cls, state: HardwareWorkflowState) -> Dict[str, Any]:
        trace_entry = {
            "agent": "CompatibilityVerificationAgent",
            "action": "verify_hardware_compatibility",
            "status": "SUCCESS",
        }

        verified_projects: List[Dict[str, Any]] = []

        for candidate in state.project_candidates:
            target_board = candidate.get("target_board", "Arduino Uno R3")
            required = candidate.get("required_components", [])

            # Run deterministic hardware verifier
            report = HardwareVerifier.verify(
                target_board_name=target_board,
                required_components=required,
                inventory_items=state.normalized_inventory,
                candidate_wiring_plan=candidate.get("wiring_plan"),
            )

            # Enrich candidate dict with verification findings
            cand_copy = dict(candidate)
            cand_copy["feasibility_category"] = report.feasibility_category.value
            cand_copy["ranking_score"] = report.ranking_score
            cand_copy["ranking_reasons"] = report.ranking_reasons
            cand_copy["compatibility_checks"] = [c.model_dump() for c in report.checks]
            cand_copy["wiring_plan"] = report.wiring_plan
            cand_copy["safety_warnings"] = report.safety_warnings
            cand_copy["is_one_part_away"] = report.is_one_part_away
            cand_copy["one_part_away_details"] = report.one_part_away_details
            cand_copy["missing_components"] = report.missing_components
            cand_copy["available_components"] = report.available_components

            verified_projects.append(cand_copy)

        trace_entry["summary"] = f"Verified {len(verified_projects)} project candidates against hardware rules."

        return {
            "verified_candidates": verified_projects,
            "execution_trace": state.execution_trace + [trace_entry],
        }
