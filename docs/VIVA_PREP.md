# Viva preparation

Short answers to the questions listed in the course guidelines (section 6), with where to point in the code or demo.
Every member should be able to explain all of these in their own words.

## Why an agent instead of a script?

A script would run fixed steps. PartsPilot's steps **depend on what it finds and on the result of every earlier step**:
- The **plan** depends on the repository: a Python package, a Node app and an Arduino sketch get different build/test strategies and different checks (BOM audit only for firmware or when a BOM exists).
- After each build/test attempt the agent **diagnoses the outcome** and decides: report a project fault, retry another way (install declared dependencies, switch pytest → unittest, install a missing Arduino library, retry once with a longer timeout), or flag an environment problem and not blame the student.
- A vague README claim leads to **an extra search** instead of a guess.
- Demo: open a review → *Agent timeline* tab shows every decision. `undeclared_dependency_project` and `arduino_sketch_no_bom` show retries.
- Code: `backend/app/agents/graph.py` (LangGraph with conditional retry edges), `backend/app/agents/strategy.py` (`diagnose`).

## How are goals split into steps, and how are tools selected?

Goal: "produce an evidence-backed review of this repository". The LangGraph state machine splits it into
clone → inventory → plan → extract claims → build ⟲ → test ⟲ → verify claims → BOM audit → draft.
Tools are chosen from the inventory: the **detector** picks the runner image and commands (pip/pytest, npm, PlatformIO, arduino-cli);
the **plan** node decides whether claims and BOM checks apply; claim verification uses **code search** and **file checks**;
setup claims are checked against files that exist; result claims against the real test run.

## What is stored in memory?

- The reviewer's **rubric** (Settings), applied to every review and quoted in the justification note.
- Every **approve / edit / drop decision** on findings. New findings that look like earlier ones (same category, similar title) get a hint such as "You rejected 2 similar findings before", so later reviews follow the same standards (`tools/drafting.py` `memory_hint`).
- Each review's full timeline, logs, findings and BOM comparison (database).

## What happens when a tool fails or the model is wrong?

- **Tool failures** are diagnosed (`strategy.diagnose`): Docker down or a runner image missing → environment flag, verdict stays "conditional", the student isn't blamed. Timeouts → one longer retry, then reported. Private/missing repo → clear message, review marked failed, can be re-run. Unreadable BOM → its own finding, no crash. GitHub API errors → shown per issue; nothing is half-posted.
- **LLM failures**: a busy model is retried, then a fallback model is used; any other failure falls back to deterministic heuristics; the review page shows which mode was used.
- **Model wrong**: the LLM never decides the verdict (rules do, `compute_verdict`). Findings are **Verified** only when tool evidence alone proves them (logs, test output, zero code-search hits, missing files); LLM judgement is labelled **Suggested**. Unclear claims are not reported. And a human approves every finding before anything is posted.

## Which metrics and tests support your claims?

- `make evaluate` on 12 labelled repositories (normal, edge, failure cases): precision, recall, verdict agreement, evidence-backed share, diagnosis accuracy, time per repo. Results: `evaluation/results/latest.md`.
- 86 backend tests (auth, agent tools, full pipeline with retries, failure cases, publishing, n8n), sandbox security tests on real Docker, and a Playwright test that clicks every UI flow.

## Privacy, bias, security and ethical risks

- **Security:** submitted code is untrusted. It runs only in Docker with no network during build/test, read-only filesystem, non-root, no capabilities, CPU/RAM/process/time limits, and no host folders. Cloning disables git hooks and submodules. The optional dependency-install step has network but the same hardening and no secrets.
- **Secrets:** API keys and tokens live in `.env` (git-ignored). Passwords are bcrypt-hashed; n8n API keys are stored as SHA-256 hashes; sign-out revokes the token.
- **Privacy:** each reviewer only sees their own reviews. Student emails (from the n8n form) are used only to send their result.
- **Bias/fairness:** every repository gets the same checks; the agent judges evidence, not people. The verdict is advisory.
- **Transparency:** posted issues and emails state they were drafted with AI assistance and approved by a human.

## When is human approval needed?

Before anything leaves PartsPilot: GitHub issues, the review note, and the student's result email are sent only
after the reviewer approves the review and clicks Publish. The reviewer can also edit, drop or override the verdict.

## What would you improve?

- Run reviews in a task queue (e.g. Celery/RQ) for many users; Postgres instead of SQLite.
- Hardware-in-the-loop or simulator (e.g. Wokwi) to run firmware tests.
- A larger evaluation with real submissions and the human review time recorded (`human_minutes`).
- Support GitLab and private repositories with per-user tokens.
- Smarter BOM matching for parts outside the built-in catalogue.

## Who did what?

Fill this in honestly for each member (design, backend, agent, frontend, n8n, evaluation, report, demo), and mention
which parts were built with AI assistance, as the course's academic-integrity policy requires.
