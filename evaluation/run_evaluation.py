"""
PartsPilot evaluation (proposal section 9).

Runs the real review agent on every repository in ground_truth.json and compares its output with
what a human reviewer expects. Reports:

  * precision and recall of findings against the human labels
  * agreement between the agent's verdict and the human verdict
  * share of findings backed by evidence (target: 100%)
  * build/test diagnosis accuracy (did the agent classify the build and tests correctly?)
  * review time per repository (and, if you fill in human_minutes, time saved)

Usage (from the repository root, Docker running, runner images built):
    make evaluate                       # all repos, LLM settings from .env
    make evaluate ARGS="--mock"         # force heuristic mode (no Gemini calls)
    make evaluate ARGS="--only node_project --timeout 30"

Results are written to evaluation/results/latest.md and latest.json.
"""

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.chdir(ROOT / "backend")


def parse_args():
    p = argparse.ArgumentParser(description="Evaluate PartsPilot against human-labelled repositories.")
    p.add_argument("--ground-truth", default=str(ROOT / "evaluation" / "ground_truth.json"))
    p.add_argument("--only", nargs="*", help="Only run repos whose URL contains one of these strings")
    p.add_argument("--mock", action="store_true", help="Use heuristic mode instead of Gemini")
    p.add_argument("--timeout", type=int, default=60, help="Sandbox time limit per command in seconds (default 60)")
    p.add_argument("--out", default=str(ROOT / "evaluation" / "results"))
    return p.parse_args()


def finding_text(f) -> str:
    return f"{f.title}\n{f.description}".lower()


def matches(f, keywords) -> bool:
    text = finding_text(f)
    return all(k.lower() in text for k in keywords)


async def review_one(repo_url: str, session_factory):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from app.agents import runner
    from app.db.models import Review

    async with session_factory() as db:
        review = Review(repo_url=repo_url, status="PENDING")
        db.add(review)
        await db.commit()
        review_id = review.id

    started = time.monotonic()
    await runner.run_review(review_id)
    elapsed = time.monotonic() - started

    async with session_factory() as db:
        review = (
            await db.execute(
                select(Review)
                .options(selectinload(Review.findings), selectinload(Review.events))
                .where(Review.id == review_id)
            )
        ).scalar_one()
    return review, elapsed


def score(entry, review, elapsed):
    findings = list(review.findings)
    expected = entry.get("expected_findings", [])
    allowed = entry.get("allowed_findings", [])

    matched_expected = [e["id"] for e in expected if any(matches(f, e["keywords"]) for f in findings)]
    missed = [e["id"] for e in expected if e["id"] not in matched_expected]
    false_positives = [
        f.title
        for f in findings
        if not any(matches(f, e["keywords"]) for e in expected) and not any(matches(f, a["keywords"]) for a in allowed)
    ]
    env_problem = review.build_status == "ENV_FAILURE" or bool(review.error_message and "environment" in (review.error_message or "").lower())
    return {
        "repo": entry["repo"],
        "case": entry.get("case", ""),
        "status": review.status,
        "error": review.error_message,
        "tp": len(matched_expected),
        "fn": len(missed),
        "fp": len(false_positives),
        "missed": missed,
        "false_positives": false_positives,
        "findings": len(findings),
        "with_evidence": sum(1 for f in findings if (f.evidence or "").strip()),
        "verified": sum(1 for f in findings if f.classification == "VERIFIED"),
        "agent_verdict": review.verdict,
        "human_verdict": entry.get("human_verdict"),
        "verdict_match": review.verdict == entry.get("human_verdict"),
        "build": review.build_status,
        "expected_build": entry.get("expected_build"),
        "test": review.test_status,
        "expected_test": entry.get("expected_test"),
        "build_ok": review.build_status == entry.get("expected_build"),
        "test_ok": review.test_status == entry.get("expected_test"),
        "env_problem": env_problem,
        "seconds": round(elapsed, 1),
        "human_minutes": entry.get("human_minutes"),
        "llm_mode": (review.raw_metadata or {}).get("llm_mode"),
    }


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def summarize(rows):
    tp = sum(r["tp"] for r in rows)
    fp = sum(r["fp"] for r in rows)
    fn = sum(r["fn"] for r in rows)
    n = len(rows)
    findings = sum(r["findings"] for r in rows)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    diag_rows = [r for r in rows if not r["env_problem"]]
    human = [r for r in rows if r["human_minutes"]]
    return {
        "repos": n,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "verdict_agreement": round(sum(r["verdict_match"] for r in rows) / n, 3) if n else None,
        "evidence_backed_share": round(sum(r["with_evidence"] for r in rows) / findings, 3) if findings else 1.0,
        "verified_share": round(sum(r["verified"] for r in rows) / findings, 3) if findings else None,
        "diagnosis_accuracy": round(
            sum(r["build_ok"] + r["test_ok"] for r in diag_rows) / (2 * len(diag_rows)), 3) if diag_rows else None,
        "repos_with_environment_problems": n - len(diag_rows),
        "mean_seconds_per_repo": round(sum(r["seconds"] for r in rows) / n, 1) if n else None,
        "mean_human_minutes": round(sum(r["human_minutes"] for r in human) / len(human), 1) if human else None,
    }


def to_markdown(summary, rows, meta):
    s = summary
    lines = [
        "# PartsPilot evaluation results",
        "",
        f"- **Run:** {meta['when']}",
        f"- **Reasoning mode:** {meta['llm_mode']}",
        f"- **Sandbox time limit:** {meta['timeout']} s per command",
        f"- **Repositories:** {s['repos']}",
        "",
        "## Summary",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Precision (findings that were real problems) | **{s['precision']:.0%}** ({s['true_positives']} correct, {s['false_positives']} wrong) |",
        f"| Recall (real problems that were found) | **{s['recall']:.0%}** ({s['true_positives']} of {s['true_positives'] + s['false_negatives']}) |",
        f"| F1 score | {s['f1']:.2f} |",
        f"| Verdict agreement with the human reviewer | **{s['verdict_agreement']:.0%}** |" if s["verdict_agreement"] is not None else "| Verdict agreement | n/a |",
        f"| Findings backed by evidence | **{s['evidence_backed_share']:.0%}** (target 100%) |",
        f"| Findings labelled Verified | {s['verified_share']:.0%} |" if s["verified_share"] is not None else "| Findings labelled Verified | n/a |",
        f"| Build/test diagnosed correctly | **{s['diagnosis_accuracy']:.0%}** |" if s["diagnosis_accuracy"] is not None else "| Build/test diagnosed correctly | n/a |",
        f"| Repos with sandbox environment problems | {s['repos_with_environment_problems']} (excluded from diagnosis accuracy) |",
        f"| Mean agent review time | {s['mean_seconds_per_repo']} s per repository |",
    ]
    if s["mean_human_minutes"]:
        lines.append(f"| Mean human review time (from ground truth) | {s['mean_human_minutes']} min per repository |")
    lines += [
        "",
        "## Per repository",
        "",
        "| Repository | Case | Verdict (agent / human) | Build | Tests | Correct | Missed | Wrong | Time |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        tick = lambda ok: "✓" if ok else "✗"
        lines.append(
            f"| `{r['repo'].replace('sample://', '')}` | {r['case']} | {r['agent_verdict']} / {r['human_verdict']} {tick(r['verdict_match'])} "
            f"| {r['build']} {tick(r['build_ok'])} | {r['test']} {tick(r['test_ok'])} | {r['tp']} | {r['fn']} | {r['fp']} | {r['seconds']} s |"
        )
    problems = [r for r in rows if r["missed"] or r["false_positives"] or r["env_problem"]]
    if problems:
        lines += ["", "## Details", ""]
        for r in problems:
            lines.append(f"**{r['repo']}**")
            if r["missed"]:
                lines.append(f"- Missed: {', '.join(r['missed'])}")
            for fp in r["false_positives"]:
                lines.append(f"- Not expected: {fp}")
            if r["env_problem"]:
                lines.append(f"- Environment: {r['error']}")
            lines.append("")
    return "\n".join(lines) + "\n"


async def main():
    args = parse_args()
    from app.config import settings

    settings.DOCKER_TIMEOUT_SECONDS = args.timeout
    settings.SANDBOX_WORKSPACE_DIR = str(ROOT / "backend" / "sandbox_runs" / "evaluation")
    if args.mock:
        settings.LLM_PROVIDER = "mock"

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import StaticPool

    from app.agents import runner
    from app.agents.llm import LLMClient
    from app.db.database import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    runner.configure_session_factory(factory)

    entries = json.loads(Path(args.ground_truth).read_text())["repos"]
    if args.only:
        entries = [e for e in entries if any(o in e["repo"] for o in args.only)]

    rows = []
    for i, entry in enumerate(entries, start=1):
        print(f"[{i}/{len(entries)}] {entry['repo']} ...", flush=True)
        review, elapsed = await review_one(entry["repo"], factory)
        row = score(entry, review, elapsed)
        rows.append(row)
        print(f"      verdict {row['agent_verdict']} (human {row['human_verdict']}), build {row['build']}, tests {row['test']}, "
              f"correct {row['tp']}, missed {row['fn']}, wrong {row['fp']}, {row['seconds']} s", flush=True)

    summary = summarize(rows)
    meta = {
        "when": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "llm_mode": rows[0]["llm_mode"] if rows else LLMClient().mode,
        "timeout": args.timeout,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "latest.json").write_text(json.dumps({"meta": meta, "summary": summary, "repos": rows}, indent=2))
    (out / "latest.md").write_text(to_markdown(summary, rows, meta))
    print("\n" + to_markdown(summary, rows, meta))
    print(f"Saved to {out / 'latest.md'}")
    await engine.dispose()


if __name__ == "__main__":
    import logging

    logging.disable(logging.INFO)
    asyncio.run(main())
