"""Verdict, justification note and reviewer-memory hints."""

import re
from typing import Any, Dict, List, Optional, Tuple

from app.agents.llm import LLMClient

SEVERITY_ORDER = {"INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def compute_verdict(build_status: str, test_status: str, findings: List[Dict[str, Any]]) -> Tuple[str, List[str]]:
    """
    Deterministic, explainable verdict. The LLM never decides the verdict on its own;
    it only helps write the justification.
      FAIL             - the build or the tests fail, or a HIGH/CRITICAL verified problem exists
      CONDITIONAL_PASS - verified problems of lower severity, or checks that couldn't run
      PASS             - everything checked out
    """
    reasons: List[str] = []
    verified = [f for f in findings if f.get("classification") == "VERIFIED"]
    severe = [f for f in verified if SEVERITY_ORDER.get(f.get("severity", "MEDIUM"), 2) >= 3]

    if build_status == "FAILED":
        reasons.append("the project does not build from a clean checkout")
    if test_status == "FAILED":
        reasons.append("the project's own tests fail")
    if severe:
        reasons.append(f"{len(severe)} high-severity verified problem(s)")
    if reasons:
        return "FAIL", reasons

    if verified:
        reasons.append(f"{len(verified)} verified problem(s) of medium or low severity")
    if build_status in ("ENV_FAILURE", "SKIPPED"):
        reasons.append("the build could not be checked in the sandbox")
    if test_status in ("NO_TESTS",):
        reasons.append("the project has no tests")
    if test_status in ("SKIPPED",) and build_status == "SUCCESS":
        reasons.append("the tests could not be run in the sandbox")
    if reasons:
        return "CONDITIONAL_PASS", reasons
    return "PASS", ["builds cleanly, tests pass and no verified problems were found"]


def heuristic_summary(verdict: str, reasons: List[str], project_type: str) -> str:
    lead = {"PASS": "Passes review", "CONDITIONAL_PASS": "Passes with conditions", "FAIL": "Fails review"}[verdict]
    return f"{lead}: {'; '.join(reasons)}. Project type: {project_type or 'unknown'}."


def heuristic_justification(state: Dict[str, Any], verdict: str, reasons: List[str]) -> str:
    inv = state.get("inventory", {})
    build = state.get("build", {})
    test = state.get("test", {})
    findings = state.get("findings", [])
    verified = [f for f in findings if f.get("classification") == "VERIFIED"]
    lines = [
        f"**Verdict: {verdict.replace('_', ' ').title()}** because {', '.join(reasons)}.",
        "",
        "**What was checked**",
        f"- Inventory: {inv.get('project_type', 'unknown')} project; README {'found' if inv.get('readme') else 'missing'}; "
        f"BOM {'found' if inv.get('bom_files') else 'not found'}; {len(inv.get('test_files', []))} test file(s).",
        f"- Build: {build.get('status', 'N/A')} after {len(build.get('attempts', []))} attempt(s). {build.get('reason', '')}",
        f"- Tests: {test.get('status', 'N/A')} after {len(test.get('attempts', []))} attempt(s). {test.get('reason', '')}",
        f"- README claims checked: {len(state.get('claim_checks', []))}.",
        f"- BOM entries compared with code: {len(state.get('bom_records', []))}.",
        "",
        f"**Findings:** {len(findings)} total, {len(verified)} verified (backed by logs or code references) and "
        f"{len(findings) - len(verified)} suggested (agent judgement only).",
    ]
    return "\n".join(lines)


JUSTIFY_SYSTEM = (
    "You are PartsPilot, writing the justification note for a project review. Be factual, specific and fair: "
    "refer only to the evidence provided, never invent problems, and keep a constructive tone for a student. "
    "Respond with JSON only."
)


def llm_justification(llm: Optional[LLMClient], state: Dict[str, Any], verdict: str, reasons: List[str],
                      rubric: Optional[str]) -> Optional[Dict[str, str]]:
    if not llm or not llm.available:
        return None
    findings = state.get("findings", [])
    brief = "\n".join(
        f"- [{f.get('classification')}/{f.get('severity')}] {f.get('title')}: {str(f.get('description', ''))[:200]}"
        for f in findings[:25]
    ) or "- none"
    prompt = f"""Project type: {state.get('inventory', {}).get('project_type')}
Build: {state.get('build', {}).get('status')} ({state.get('build', {}).get('reason', '')})
Tests: {state.get('test', {}).get('status')} ({state.get('test', {}).get('reason', '')})
Verdict (already decided by rules): {verdict} because {', '.join(reasons)}
Findings:
{brief}
Reviewer rubric: {rubric or 'none provided'}

Write:
1. "summary": one or two sentences stating the verdict and the main reason.
2. "justification": a short markdown note (max ~200 words) explaining what was checked, what was proven
   (verified) versus suggested, how the rubric applies, and the most important next steps for the author.
Return JSON: {{"summary": str, "justification": str}}"""
    data = llm.generate_json(JUSTIFY_SYSTEM, prompt)
    if isinstance(data, dict) and isinstance(data.get("summary"), str) and isinstance(data.get("justification"), str):
        return {"summary": data["summary"][:1000], "justification": data["justification"][:6000]}
    return None


# --------------------------------------------------------------------------- reviewer memory


def _tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]{3,}", (text or "").lower())
            if w not in {"the", "and", "for", "not", "code", "with", "from", "this", "that"}}


def similarity(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def memory_hint(finding: Dict[str, Any], past: List[Dict[str, Any]]) -> Optional[str]:
    """
    Looks at how the reviewer handled similar findings in earlier reviews (same category,
    similar title) and returns a short hint, e.g. "You rejected 2 similar findings before".
    """
    similar = [
        p for p in past
        if p["category"] == finding.get("category") and similarity(p["title"], finding.get("title", "")) >= 0.45
    ]
    if not similar:
        return None
    rejected = sum(1 for p in similar if p["reviewer_status"] == "REJECTED")
    approved = len(similar) - rejected
    if rejected and rejected >= approved:
        return f"You rejected {rejected} similar finding(s) in earlier reviews."
    return f"You approved {approved} similar finding(s) in earlier reviews."
