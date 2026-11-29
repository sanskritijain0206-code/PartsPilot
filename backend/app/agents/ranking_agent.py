from typing import Dict, List, Any
from app.agents.hardware_state import HardwareWorkflowState


class ProjectRankingAgent:
    """
    Agent 7: Project Ranking and Recommendation Agent
    Ranks candidates into VERIFIED_FEASIBLE, CONDITIONALLY_FEASIBLE, NOT_FEASIBLE,
    and isolates One-Part-Away projects.
    """

    @classmethod
    def run(cls, state: HardwareWorkflowState) -> Dict[str, Any]:
        trace_entry = {
            "agent": "ProjectRankingAgent",
            "action": "rank_and_recommend",
            "status": "SUCCESS",
        }

        ranked: List[Dict[str, Any]] = []
        one_part_away: List[Dict[str, Any]] = []

        for cand in state.verified_candidates:
            cand_copy = dict(cand)
            score = float(cand_copy.get("ranking_score", 50.0))
            build_status = cand_copy.get("build_status", "PENDING")
            feasibility = cand_copy.get("feasibility_category", "CONDITIONALLY_FEASIBLE")
            is_one_part = cand_copy.get("is_one_part_away", False)
            reasons = list(cand_copy.get("ranking_reasons", []))

            # Factor in build status
            if build_status == "SUCCESS":
                score = min(100.0, score + 2.0)
                reasons.append("Firmware compiled successfully in embedded sandbox.")
            elif build_status == "FAILED":
                score = max(0.0, score - 25.0)
                reasons.append("Firmware compilation failed or repair attempts exhausted.")
                if feasibility == "VERIFIED_FEASIBLE":
                    feasibility = "CONDITIONALLY_FEASIBLE"

            cand_copy["ranking_score"] = round(score, 1)
            cand_copy["feasibility_category"] = feasibility
            cand_copy["ranking_reasons"] = reasons

            if is_one_part:
                one_part_away.append(cand_copy)
            else:
                ranked.append(cand_copy)

        # Sort by ranking_score descending
        ranked.sort(key=lambda x: x.get("ranking_score", 0), reverse=True)
        one_part_away.sort(key=lambda x: x.get("ranking_score", 0), reverse=True)

        trace_entry["summary"] = f"Ranked {len(ranked)} buildable projects and {len(one_part_away)} One-Part-Away projects."

        return {
            "ranked_projects": ranked,
            "one_part_away_projects": one_part_away,
            "execution_trace": state.execution_trace + [trace_entry],
        }
