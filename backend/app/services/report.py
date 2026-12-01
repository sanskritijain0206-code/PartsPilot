"""Markdown builders for GitHub issues, the review note and the downloadable report."""

from datetime import datetime, timezone
from typing import Any, Iterable

AI_DISCLAIMER = (
    "_This review was drafted with AI assistance by [PartsPilot](https://github.com/sanskritijain0206-code/partspilot) "
    "and approved by a human reviewer before posting._"
)

VERDICT_LABELS = {"PASS": "✅ Pass", "CONDITIONAL_PASS": "⚠️ Conditional pass", "FAIL": "❌ Fail"}
APPROVED_STATUSES = ("APPROVED", "MODIFIED")


def _g(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _code_link(repo_url: str, file_path: str, line: int | None, commit: str | None) -> str:
    if not repo_url.startswith("https://github.com/") or not file_path:
        return f"`{file_path}{':' + str(line) if line else ''}`" if file_path else ""
    ref = commit if commit and commit not in ("sample", "unknown") else "HEAD"
    anchor = f"#L{line}" if line else ""
    return f"[`{file_path}{':' + str(line) if line else ''}`]({repo_url}/blob/{ref}/{file_path}{anchor})"


def issue_body_for_finding(finding: Any, repo_url: str, commit: str | None = None) -> str:
    classification = _g(finding, "classification", "SUGGESTED")
    label = (
        "**Verified** - backed by a build/test log or a code reference"
        if classification == "VERIFIED"
        else "**Suggested** - based on the reviewer agent's judgement; please double-check"
    )
    parts = [
        _g(finding, "description", "").strip(),
        "",
        f"| | |\n|---|---|\n| Category | {_g(finding, 'category')} |\n| Severity | {_g(finding, 'severity')} |\n| Evidence type | {label} |",
    ]
    location = _code_link(repo_url, _g(finding, "file_path") or "", _g(finding, "line_number"), commit)
    if location:
        parts += ["", f"**Location:** {location}"]
    snippet = _g(finding, "code_snippet")
    if snippet:
        parts += ["", "```", snippet.strip()[:1500], "```"]
    evidence = _g(finding, "evidence")
    if evidence:
        parts += ["", "<details><summary>Evidence</summary>", "", "```", evidence.strip()[:4000], "```", "", "</details>"]
    notes = _g(finding, "reviewer_notes")
    if notes:
        parts += ["", f"**Reviewer note:** {notes.strip()}"]
    parts += ["", "---", AI_DISCLAIMER]
    return "\n".join(parts)


def issue_labels_for_finding(finding: Any) -> list[str]:
    return ["partspilot", str(_g(finding, "category", "")).lower().replace("_", "-"),
            str(_g(finding, "classification", "")).lower()]


def review_note_body(review: Any, findings: Iterable[Any]) -> str:
    findings = list(findings)
    approved = [f for f in findings if _g(f, "reviewer_status") in APPROVED_STATUSES]
    verified = sum(1 for f in approved if _g(f, "classification") == "VERIFIED")
    verdict = _g(review, "verdict") or "N/A"
    lines = [
        f"## PartsPilot review: {VERDICT_LABELS.get(verdict, verdict)}",
        "",
        _g(review, "verdict_summary") or "",
        "",
        "| Check | Result |",
        "|---|---|",
        f"| Project type | {_g(review, 'project_type') or 'unknown'} |",
        f"| Build | {_g(review, 'build_status') or 'N/A'} |",
        f"| Tests | {_g(review, 'test_status') or 'N/A'} |",
        f"| Findings | {len(approved)} approved ({verified} verified, {len(approved) - verified} suggested) |",
        "",
    ]
    if approved:
        lines.append("### Findings")
        for f in approved:
            tag = "verified" if _g(f, "classification") == "VERIFIED" else "suggested"
            lines.append(f"- **[{_g(f, 'severity')}]** {_g(f, 'title')} _({tag})_")
        lines.append("")
    justification = (_g(review, "justification_report") or "").strip()
    if justification:
        lines += ["### Justification", "", justification, ""]
    lines += ["---", AI_DISCLAIMER]
    return "\n".join(lines)


def build_markdown_report(review: Any) -> str:
    findings = list(_g(review, "findings", []) or [])
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    meta = _g(review, "raw_metadata") or {}
    lines = [
        "# PartsPilot Review Report",
        "",
        f"- **Repository:** {_g(review, 'repo_url')}",
        f"- **Commit:** {_g(review, 'commit_sha') or 'default branch'}",
        f"- **Status:** {_g(review, 'status')}",
        f"- **Verdict:** {VERDICT_LABELS.get(_g(review, 'verdict'), _g(review, 'verdict') or 'N/A')}",
        f"- **Project type:** {_g(review, 'project_type') or 'unknown'}",
        f"- **Build:** {_g(review, 'build_status') or 'N/A'} | **Tests:** {_g(review, 'test_status') or 'N/A'}",
        f"- **Reasoning mode:** {meta.get('llm_mode', 'n/a')}",
        f"- **Generated:** {now}",
        "",
        "## Summary",
        "",
        _g(review, "verdict_summary") or "_No summary._",
        "",
    ]
    if _g(review, "justification_report"):
        lines += ["## Justification", "", _g(review, "justification_report").strip(), ""]
    if _g(review, "error_message"):
        lines += ["## Problems during the review", "", _g(review, "error_message"), ""]

    lines += ["## Findings", ""]
    if not findings:
        lines.append("_No findings._")
    for i, f in enumerate(findings, start=1):
        lines += [
            f"### {i}. {_g(f, 'title')}",
            "",
            f"- **Category:** {_g(f, 'category')} | **Severity:** {_g(f, 'severity')} | "
            f"**Evidence:** {_g(f, 'classification')} | **Reviewer decision:** {_g(f, 'reviewer_status')}",
        ]
        if _g(f, "file_path"):
            lines.append(f"- **Location:** `{_g(f, 'file_path')}{':' + str(_g(f, 'line_number')) if _g(f, 'line_number') else ''}`")
        lines += ["", _g(f, "description") or ""]
        if _g(f, "evidence"):
            lines += ["", "```", _g(f, "evidence")[:3000], "```"]
        if _g(f, "reviewer_notes"):
            lines += ["", f"> Reviewer note: {_g(f, 'reviewer_notes')}"]
        lines.append("")

    bom = list(_g(review, "bom_records", []) or [])
    if bom:
        lines += ["## BOM vs code", "", "| Part | In code | Status | Details |", "|---|---|---|---|"]
        for b in bom:
            lines.append(
                f"| {_g(b, 'component_name')} | {'yes' if _g(b, 'detected_in_code') else 'no'} | "
                f"{_g(b, 'discrepancy_type')} | {(_g(b, 'details') or '').replace('|', '/')} |"
            )
        lines.append("")

    events = list(_g(review, "events", []) or [])
    if events:
        lines += ["## Agent timeline", ""]
        for e in events:
            lines.append(f"- `{_g(e, 'step')}` {_g(e, 'message')}")
        lines.append("")
    lines += ["---", AI_DISCLAIMER, ""]
    return "\n".join(lines)
