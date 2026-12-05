"""
The PartsPilot review agent, built as a LangGraph state machine.

    clone -> inventory -> plan -> extract_claims -> build <-(retry)-> build
          -> test <-(retry)-> test -> verify_claims -> bom_audit -> draft -> END

Each node is one step from the proposal's workflow. The build and test nodes form
plan-act-observe loops: after every attempt the agent diagnoses the result and either
retries with a different strategy or moves on. Fatal problems (private repo, clone failure)
short-circuit to `fail`.
"""

import asyncio
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import END, StateGraph

from app.agents.context import ReviewContext
from app.agents.strategy import (
    Attempt,
    build_attempts,
    diagnose,
    summarize_test_output,
    test_attempts,
)
from app.agents.tools import bom as bom_tools
from app.agents.tools import claims as claim_tools
from app.agents.tools.drafting import (
    compute_verdict,
    heuristic_justification,
    heuristic_summary,
    llm_justification,
    memory_hint,
)
from app.agents.tools.repo import (
    RepoError,
    clone_repository,
    find_bom_files,
    find_readme,
    find_test_files,
    language_breakdown,
    parse_repo_url,
    read_text,
)
from app.config import settings
from app.sandbox.detector import BuildStrategyDetector
from app.schemas.sandbox import ExecutionResult


class ReviewState(TypedDict, total=False):
    repo_path: str
    commit_sha: str
    fatal: Optional[str]
    inventory: Dict[str, Any]
    detection: Dict[str, Any]
    plan: List[str]
    claims: List[Dict[str, Any]]
    build: Dict[str, Any]
    test: Dict[str, Any]
    claim_checks: List[Dict[str, Any]]
    bom_records: List[Dict[str, Any]]
    findings: List[Dict[str, Any]]
    env_notes: List[str]


def _finding(title: str, description: str, category: str, classification: str, severity: str, **extra) -> Dict[str, Any]:
    f = {
        "title": title[:256],
        "description": description,
        "category": category,
        "classification": classification,
        "severity": severity,
    }
    f.update({k: v for k, v in extra.items() if v is not None})
    return f


def _attempt_to_dict(a: Attempt) -> Dict[str, Any]:
    return {
        "name": a.name, "description": a.description, "image": a.image, "command": a.command,
        "setup_command": a.setup_command, "env": a.env, "timeout": a.timeout, "needs_deps": a.needs_deps,
        "setup_timeout": a.setup_timeout,
    }


def _attempt_from_dict(d: Dict[str, Any]) -> Attempt:
    return Attempt(**d)


def build_review_graph(ctx: ReviewContext):
    # ------------------------------------------------------------------ nodes

    async def clone(state: ReviewState) -> ReviewState:
        await ctx.emit("CLONE", f"Cloning {ctx.repo_url} into an isolated workspace", status="CLONING")
        try:
            ref = parse_repo_url(ctx.repo_url)
            path, sha = await asyncio.to_thread(clone_repository, ref, ctx.workdir, ctx.commit)
        except (RepoError, ValueError) as e:
            await ctx.emit("CLONE", str(e), level="ERROR")
            return {"fatal": str(e)}
        await ctx.emit("CLONE", f"Cloned at commit {sha[:12]}", level="SUCCESS")
        await ctx.update_review(commit_sha=sha if sha != "sample" else ctx.commit)
        return {"repo_path": str(path), "commit_sha": sha, "env_notes": [], "findings": []}

    async def inventory(state: ReviewState) -> ReviewState:
        await ctx.emit("INVENTORY", "Taking inventory: language, build system, README, BOM and tests", status="ANALYZING")
        root = Path(state["repo_path"])

        def scan():
            detection = BuildStrategyDetector.detect(root)
            readme = find_readme(root)
            bom_files = find_bom_files(root)
            tests = find_test_files(root)
            langs = language_breakdown(root)
            return detection, readme, bom_files, tests, langs

        detection, readme, bom_files, tests, langs = await asyncio.to_thread(scan)
        project_type = detection.project_type.value
        firmware = project_type in ("platformio", "arduino") or any(l in langs for l in ("Arduino",))
        inv = {
            "project_type": project_type,
            "category": "firmware" if firmware and project_type != "hybrid" else ("mixed" if firmware else "software"),
            "languages": langs,
            "readme": readme.relative_to(root).as_posix() if readme else None,
            "bom_files": [p.relative_to(root.resolve()).as_posix() for p in bom_files],
            "test_files": tests,
            "manifests": detection.manifest_files,
            "build_system": detection.build_system.value,
            "project_dir": (detection.details or {}).get("project_dir"),
        }
        findings = list(state.get("findings", []))
        if not readme:
            findings.append(_finding(
                "README is missing",
                "The repository has no README, so reviewers and users have no setup instructions, feature list or "
                "hardware description. Add a README.md that explains what the project does and how to build and run it.",
                "README_CLAIM", "VERIFIED", "HIGH", evidence="No README.* file in the repository root.",
            ))
        if project_type == "unknown" and langs:
            findings.append(_finding(
                "No recognised build configuration",
                "The repository contains source code but no build manifest PartsPilot recognises (requirements.txt, "
                "pyproject.toml, package.json, platformio.ini or an Arduino sketch), so it could not be built or tested "
                "automatically. Add one so others can reproduce the build.",
                "BUILD", "SUGGESTED", "LOW", evidence=f"Languages found: {', '.join(langs)}; manifests: none.",
            ))
        if inv["category"] in ("firmware", "mixed") and not bom_files:
            findings.append(_finding(
                "Bill of materials (BOM) is missing",
                "This is a hardware/firmware project but no BOM file (e.g. BOM.csv) was found. Without it, nobody can "
                "tell which parts are needed to build it. The agent will fall back to the README's hardware section.",
                "BOM_HARDWARE", "VERIFIED", "MEDIUM", evidence="No file named *bom*, parts list or components list.",
            ))

        if inv["project_dir"]:
            await ctx.emit("INVENTORY", f"Build configuration found in the subfolder {inv['project_dir']}/; "
                           "the build and tests will run from there")
        langs_txt = ", ".join(f"{k} ({v})" for k, v in list(langs.items())[:4]) or "no source files recognised"
        await ctx.emit(
            "INVENTORY",
            f"{project_type} project ({inv['category']}); languages: {langs_txt}; "
            f"README: {inv['readme'] or 'missing'}; BOM: {', '.join(inv['bom_files']) or 'none'}; "
            f"{len(tests)} test file(s)",
            level="WARNING" if not readme else "INFO",
        )
        await ctx.update_review(
            project_type=project_type,
            raw_metadata={**ctx.metadata, **inv, "recommended_image": detection.recommended_image},
        )
        return {"inventory": inv, "detection": detection.model_dump(mode="json"), "findings": findings}

    async def plan(state: ReviewState) -> ReviewState:
        inv = state["inventory"]
        steps = []
        if inv["project_type"] != "unknown":
            steps += ["build", "test"]
        if inv["readme"]:
            steps.append("claims")
        if inv["category"] in ("firmware", "mixed") or inv["bom_files"]:
            steps.append("bom")
        notes = {
            "software": "software review plan: build, tests, README claims",
            "firmware": "firmware review plan: compile firmware, README claims, BOM vs code and pins",
            "mixed": "mixed review plan: build, tests, README claims and BOM vs code",
        }[inv["category"]]
        if inv["project_type"] == "unknown":
            notes = f"{inv['category']} review plan with static checks only (no recognised build system, so build and tests are skipped)"
        if ctx.rubric:
            notes += "; applying your rubric"
        await ctx.emit("PLAN", f"Chose a {notes}. Steps: {', '.join(steps) or 'static checks only'}")
        return {"plan": steps}

    async def extract_claims(state: ReviewState) -> ReviewState:
        if "claims" not in state["plan"]:
            return {"claims": []}
        root = Path(state["repo_path"])
        readme_text = read_text(root / state["inventory"]["readme"]) or ""
        claims = None
        if ctx.llm.available:
            await ctx.emit("CLAIMS", "Asking Gemini to extract concrete claims from the README")
            claims = await asyncio.to_thread(claim_tools.llm_extract_claims, ctx.llm, readme_text)
            if claims is None:
                await ctx.emit("CLAIMS", "LLM extraction failed; falling back to heuristic extraction", level="WARNING")
        if claims is None:
            claims = claim_tools.heuristic_extract_claims(readme_text)
        kinds = {}
        for c in claims:
            kinds[c.kind] = kinds.get(c.kind, 0) + 1
        await ctx.emit(
            "CLAIMS",
            f"Extracted {len(claims)} claim(s): " + (", ".join(f"{v} {k}" for k, v in kinds.items()) or "none"),
            level="SUCCESS" if claims else "INFO",
        )
        return {"claims": [claim_tools.claim_to_dict(c) for c in claims]}

    async def _finish_without_running(key: str, status: str, reason: str) -> ReviewState:
        await ctx.update_review(**{"build_status" if key == "build" else "test_status": status})
        return {key: {"status": status, "attempts": [], "reason": reason, "next_attempt": None}}

    async def _run_step(state: ReviewState, stage: str) -> ReviewState:
        """One plan-act-observe iteration for BUILD or TEST."""
        key = stage.lower()
        root = Path(state["repo_path"])
        project_dir = (state.get("inventory") or {}).get("project_dir")
        if project_dir and (root / project_dir).is_dir():
            root = root / project_dir  # build/test from the folder that holds the build configuration
        project_type = state["inventory"]["project_type"]
        step_state = dict(state.get(key) or {})
        attempts_done: List[Dict[str, Any]] = list(step_state.get("attempts", []))

        if not attempts_done:
            # First visit: decide whether this step applies and pick the first strategy
            if key not in state.get("plan", []):
                return await _finish_without_running(key, "SKIPPED", "Not applicable for this project type.")
            if key == "test":
                build = state.get("build", {})
                if build.get("status") == "FAILED":
                    await ctx.emit("TEST", "Skipping tests because the build failed", level="WARNING")
                    return await _finish_without_running(key, "SKIPPED", "Build failed, so tests were not run.")
                if build.get("status") == "ENV_FAILURE":
                    await ctx.emit("TEST", "Skipping tests because the sandbox could not build the project", level="WARNING")
                    return await _finish_without_running(key, "SKIPPED", "The sandbox could not build the project.")
                queue = test_attempts(project_type, root, state["detection"])
                if not queue:
                    has_test_files = bool(state["inventory"]["test_files"])
                    status = "SKIPPED" if project_type in ("platformio", "arduino") and has_test_files else "NO_TESTS"
                    reason = ("Firmware tests need real hardware; only native tests can run in the sandbox."
                              if status == "SKIPPED" else "No runnable tests were found.")
                    await ctx.emit("TEST", reason, level="WARNING")
                    return await _finish_without_running(key, status, reason)
            else:
                queue = build_attempts(project_type, root, state["detection"])
                if not queue:
                    return await _finish_without_running(key, "SKIPPED", "No build strategy for this project.")
            next_attempt = queue[0]
        else:
            nxt = step_state.get("next_attempt")
            if not nxt:
                return {}
            next_attempt = _attempt_from_dict(nxt)

        if not ctx.sandbox_available():
            reason = ("Docker is not running, so the code could not be built or tested. Start Docker and re-run "
                      "the review. This is an environment problem, not the project's fault.")
            await ctx.emit(stage, reason, level="ERROR", status="BUILDING" if key == "build" else "TESTING")
            notes = list(state.get("env_notes", [])) + [reason]
            result = await _finish_without_running(key, "ENV_FAILURE" if key == "build" else "SKIPPED", reason)
            return {**result, "env_notes": notes}

        n = len(attempts_done) + 1
        await ctx.emit(stage, f"Attempt {n}: {next_attempt.description}  →  `{next_attempt.command}`",
                       status="BUILDING" if key == "build" else "TESTING")
        result: ExecutionResult = await asyncio.to_thread(
            ctx.sandbox.execute,
            image=next_attempt.image,
            command=next_attempt.command,
            repo_path=root,
            timeout_seconds=next_attempt.timeout,
            stage=stage,
            setup_command=next_attempt.setup_command,
            extra_env=next_attempt.env,
            setup_timeout_seconds=next_attempt.setup_timeout,
        )
        await ctx.save_log(stage, result)
        diag = diagnose(result, next_attempt, n, root, stage, project_type)
        output = f"{result.stdout}\n{result.stderr}"
        attempts_done.append({
            **_attempt_to_dict(next_attempt), "exit_code": result.exit_code, "duration_ms": result.duration_ms,
            "outcome": diag.outcome, "reason": diag.reason,
        })

        level = {"success": "SUCCESS", "retry": "WARNING", "no_tests": "WARNING"}.get(diag.outcome, "ERROR")
        await ctx.emit(stage, diag.reason, level=level)

        status_map = {
            "build": {"success": "SUCCESS", "project_failure": "FAILED", "env_failure": "ENV_FAILURE", "no_tests": "SUCCESS"},
            "test": {"success": "PASSED", "project_failure": "FAILED", "env_failure": "SKIPPED", "no_tests": "NO_TESTS"},
        }[key]
        new_state = {
            "attempts": attempts_done,
            "reason": diag.reason,
            "next_attempt": _attempt_to_dict(diag.next_attempt) if diag.outcome == "retry" and diag.next_attempt else None,
            "status": step_state.get("status", "PENDING") if diag.outcome == "retry" else status_map[diag.outcome],
            "log_tail": output[-4000:],
            "summary": summarize_test_output(output) if key == "test" else output.strip()[-1500:],
            "command": next_attempt.command,
        }
        updates: ReviewState = {key: new_state}
        if diag.outcome == "env_failure":
            updates["env_notes"] = list(state.get("env_notes", [])) + [f"{stage}: {diag.reason}"]
        if diag.outcome != "retry":
            field = "build_status" if key == "build" else "test_status"
            await ctx.update_review(**{field: new_state["status"]})
        return updates

    async def build(state: ReviewState) -> ReviewState:
        return await _run_step(state, "BUILD")

    async def test(state: ReviewState) -> ReviewState:
        return await _run_step(state, "TEST")

    def route_build(state: ReviewState) -> str:
        return "build" if (state.get("build") or {}).get("next_attempt") else "test"

    def route_test(state: ReviewState) -> str:
        return "test" if (state.get("test") or {}).get("next_attempt") else "verify_claims"

    def route_clone(state: ReviewState) -> str:
        return "fail" if state.get("fatal") else "inventory"

    async def verify_claims(state: ReviewState) -> ReviewState:
        claims = [claim_tools.Claim(**c) for c in state.get("claims", [])]
        if not claims:
            return {"claim_checks": []}
        await ctx.emit("VERIFY", f"Checking {len(claims)} README claim(s) against code, files and test results",
                       status="AUDITING")
        root = Path(state["repo_path"])
        test_state = state.get("test", {})
        checks: List[claim_tools.ClaimCheck] = []
        supported = unclear = 0

        for claim in claims:
            if claim.kind == "setup":
                check = claim_tools.check_setup_claim(claim, root)
                if check:
                    checks.append(check)
            elif claim.kind == "result":
                check = claim_tools.check_result_claim(claim, test_state.get("status", ""), test_state.get("log_tail", ""))
                if check:
                    checks.append(check)
            elif claim.kind == "feature":
                check = await asyncio.to_thread(claim_tools.verify_feature_claim, claim, root, ctx.llm)
                checks.append(check)
                if check.status == "supported":
                    supported += 1
                elif check.status == "unclear":
                    unclear += 1
                if check.rounds > 1:
                    await ctx.emit("VERIFY", f"{claim.id} was vague, so the agent ran an extra search before deciding")
            # hardware claims are covered by the BOM audit

        findings = list(state.get("findings", []))
        problems = [c for c in checks if c.status == "unsupported"]
        for c in problems:
            findings.append(_finding(
                f"README claim not backed by the code: {c.claim.text[:150]}" if c.claim.kind == "feature"
                else f"README {c.claim.kind} claim doesn't hold: {c.claim.text[:150]}",
                c.reason + ("\n\nIf the feature is planned but not built yet, the README should say so." if c.claim.kind == "feature" else ""),
                "README_CLAIM" if c.claim.kind != "result" else "TEST",
                c.classification, c.severity,
                file_path=c.file_path or state["inventory"].get("readme"), line_number=c.line_number,
                evidence=c.evidence,
            ))
        await ctx.emit(
            "VERIFY",
            f"Claims: {supported} supported, {len(problems)} not backed by evidence, {unclear} left unclear "
            "(unclear claims are not reported as problems)",
            level="WARNING" if problems else "SUCCESS",
        )
        return {"claim_checks": [claim_tools.check_to_dict(c) for c in checks], "findings": findings}

    async def bom_audit(state: ReviewState) -> ReviewState:
        if "bom" not in state.get("plan", []):
            return {"bom_records": []}
        await ctx.emit("BOM", "Comparing the bill of materials with the libraries, sensors and pins the code uses",
                       status="AUDITING")
        root = Path(state["repo_path"])
        inv = state["inventory"]
        findings = list(state.get("findings", []))
        items: List[bom_tools.BOMItem] = []

        for rel in inv["bom_files"]:
            parsed, error = await asyncio.to_thread(bom_tools.parse_bom_file, root / rel, root)
            if error:
                await ctx.emit("BOM", f"Could not read BOM: {error}", level="ERROR")
                findings.append(_finding(f"BOM file can't be read: {rel}", error + " The BOM comparison could not use this file.",
                                         "BOM_HARDWARE", "VERIFIED", "MEDIUM", file_path=rel, evidence=error))
            items += parsed

        readme_text = read_text(root / inv["readme"]) if inv.get("readme") else ""
        if not items and readme_text:
            items = bom_tools.readme_bom(readme_text)
            if items:
                await ctx.emit("BOM", f"Using the {len(items)} part(s) listed in the README's hardware section")

        usage = await asyncio.to_thread(bom_tools.analyze_code_usage, root)
        if not items:
            await ctx.emit("BOM", "No parts list available to compare; only code-side hardware usage was recorded",
                           level="WARNING")
        comparison = await asyncio.to_thread(
            bom_tools.compare_bom_with_code, root, items, usage, ctx.llm,
            bom_tools.readme_pin_notes(readme_text or ""),
        )
        findings += comparison.findings
        await ctx.emit(
            "BOM",
            f"{len(items)} BOM part(s) checked against {usage.files_scanned} file(s): "
            f"{len(comparison.findings)} mismatch(es) found",
            level="WARNING" if comparison.findings else "SUCCESS",
        )
        return {"bom_records": comparison.records, "findings": findings}

    async def draft(state: ReviewState) -> ReviewState:
        await ctx.emit("DRAFT", "Drafting findings, GitHub issues, verdict and justification note", status="AUDITING")
        findings = list(state.get("findings", []))
        build = state.get("build", {})
        test = state.get("test", {})

        if build.get("status") == "FAILED":
            findings.insert(0, _finding(
                "Project does not build from a clean checkout",
                f"Building the project in a clean sandbox failed. {build.get('reason', '')}\n\n"
                f"Command: `{build.get('command', '')}`",
                "BUILD", "VERIFIED", "CRITICAL", evidence=build.get("summary") or build.get("log_tail"),
            ))
        if test.get("status") == "FAILED":
            findings.insert(0, _finding(
                "Tests fail",
                f"The project's own tests fail when run in a clean sandbox. {test.get('reason', '')}\n\n"
                f"Command: `{test.get('command', '')}`",
                "TEST", "VERIFIED", "HIGH", evidence=test.get("summary") or test.get("log_tail"),
            ))
        if test.get("status") == "NO_TESTS" and state["inventory"]["category"] != "firmware":
            findings.append(_finding(
                "No automated tests",
                "PartsPilot could not find any runnable tests. Add unit tests (for example with pytest or npm test) "
                "so the project's behaviour can be checked automatically.",
                "TEST", "VERIFIED", "MEDIUM", evidence=test.get("reason"),
            ))

        # De-duplicate by title
        seen, unique = set(), []
        for f in findings:
            k = f["title"].lower()
            if k not in seen:
                seen.add(k)
                unique.append(f)
        findings = unique

        # Reviewer memory: how did this reviewer handle similar findings before?
        hinted = 0
        for f in findings:
            hint = memory_hint(f, ctx.past_decisions)
            if hint:
                f["memory_hint"] = hint
                hinted += 1
        if hinted:
            await ctx.emit("DRAFT", f"Applied your past decisions to {hinted} finding(s)")

        verdict, reasons = compute_verdict(build.get("status", ""), test.get("status", ""), findings)
        llm_note = await asyncio.to_thread(llm_justification, ctx.llm, {**state, "findings": findings}, verdict,
                                           reasons, ctx.rubric)
        if llm_note:
            summary, justification = llm_note["summary"], llm_note["justification"]
        else:
            summary = heuristic_summary(verdict, reasons, state["inventory"]["project_type"])
            justification = heuristic_justification({**state, "findings": findings}, verdict, reasons)
        if ctx.rubric:
            justification += f"\n\n**Rubric applied:** {ctx.rubric.strip()[:1000]}"

        env_notes = state.get("env_notes", [])
        await ctx.persist_results(
            findings=findings,
            bom_records=state.get("bom_records", []),
            verdict=verdict,
            summary=summary,
            justification=justification,
            error_message="\n".join(env_notes) if env_notes else None,
            metadata={
                "claims": state.get("claims", []),
                "claim_checks": [
                    {k: v for k, v in c.items() if k != "evidence"} for c in state.get("claim_checks", [])
                ],
                "build": {k: v for k, v in build.items() if k not in ("log_tail", "next_attempt")},
                "test": {k: v for k, v in test.items() if k not in ("log_tail", "next_attempt")},
                "plan": state.get("plan", []),
                "verdict_reasons": reasons,
            },
        )
        verified = sum(1 for f in findings if f["classification"] == "VERIFIED")
        await ctx.emit(
            "DRAFT",
            f"Verdict: {verdict.replace('_', ' ')}. {len(findings)} finding(s) ({verified} verified, "
            f"{len(findings) - verified} suggested). Waiting for your approval - nothing has been posted.",
            level="SUCCESS",
            status="AWAITING_REVIEWER",
        )
        return {"findings": findings}

    async def fail(state: ReviewState) -> ReviewState:
        await ctx.fail(state.get("fatal") or "Review failed.")
        return {}

    # ------------------------------------------------------------------ wiring
    graph = StateGraph(ReviewState)
    for name, fn in [
        ("clone", clone), ("inventory", inventory), ("plan", plan), ("extract_claims", extract_claims),
        ("build", build), ("test", test), ("verify_claims", verify_claims), ("bom_audit", bom_audit),
        ("draft", draft), ("fail", fail),
    ]:
        graph.add_node(name, fn)
    graph.set_entry_point("clone")
    graph.add_conditional_edges("clone", route_clone, {"fail": "fail", "inventory": "inventory"})
    graph.add_edge("inventory", "plan")
    graph.add_edge("plan", "extract_claims")
    graph.add_edge("extract_claims", "build")
    graph.add_conditional_edges("build", route_build, {"build": "build", "test": "test"})
    graph.add_conditional_edges("test", route_test, {"test": "test", "verify_claims": "verify_claims"})
    graph.add_edge("verify_claims", "bom_audit")
    graph.add_edge("bom_audit", "draft")
    graph.add_edge("draft", END)
    graph.add_edge("fail", END)
    return graph.compile()
