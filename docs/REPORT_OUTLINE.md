# Report outline (3–5 pages)

> **Source code (put this on the report's first page):** https://github.com/sanskritijain0206-code/PartsPilot
> The submission ZIP contains the same code (it is under 10 MB). If a ZIP is ever over 10 MB, submit the link alone.

The course asks for a 3–5 page report covering problem, design, implementation, evaluation, ethics, limitations
and member contributions. This outline lists the facts each section should cover; write the report in your own
words and follow your course's academic-integrity policy on declaring AI assistance.

## 1. Problem and users (≈½ page)
- The pain point: manual review of hardware/software submissions (clone, build, test, read README, cross-check BOM, write issues), and why it is inconsistent.
- Target users: teachers/TAs, hackathon and maker-programme reviewers, maintainers.
- *Add:* what you learned from talking to 2–3 reviewers (how long a review takes them, what they skip). The guidelines recommend this.
- Measurable outcome you defined before coding (precision/recall, verdict agreement, evidence share, time).

## 2. Design (≈1 page)
- Agent loop diagram (README section 2): perceive → reason/plan → act → observe → reflect → draft → human approval.
- Why an agent and not a script (see `docs/VIVA_PREP.md`).
- Tools: Docker sandbox runners, code search, BOM parser, claim checks, GitHub API, Gemini, n8n.
- Memory: rubric + past decisions. Human approval gate. Execution limits.
- Key decision: deterministic verdict rules + evidence policy (Verified vs Suggested), with the LLM only for claim extraction/judgement and the justification note.
- Key decision: build/test runs offline; a separate, hardened setup step installs declared dependencies (a deviation from "no network at all", and why).

## 3. Implementation (≈1 page)
- Stack: FastAPI, LangGraph, SQLAlchemy/Alembic, Docker SDK, React/TypeScript, n8n.
- The LangGraph graph and the retry/diagnosis table (README section 2).
- Safety in the sandbox; authentication (JWT + revocation, API keys for n8n).
- n8n: intake form and notification workflows.
- Testing: 86 backend tests (normal, edge, failure), sandbox security tests, Playwright UI test.

## 4. Evaluation (≈1 page)
- Test set: 12 labelled repositories (`evaluation/ground_truth.json`), which faults each one seeds.
- Results table from `evaluation/results/latest.md` (heuristic mode and, if you run it, Gemini mode).
- *Add:* time saved, by recording your own manual review time (`human_minutes`) on 2–3 repositories.
- *Add:* real submissions, if you label any.
- Honest discussion: the samples were designed by the team, so real repositories are the stronger test.

## 5. Ethics, safety and limitations (≈½ page)
- Untrusted code isolation, secrets handling, privacy of student data, AI-assistance disclosure on posted issues and emails, human approval, fairness (same checks for everyone).
- Limitations (README section 8): public repos only, firmware tests need hardware, BOM catalogue coverage, single-server design.

## 6. Member contributions
- One short paragraph per member: what they designed, built, tested and wrote.
- State which parts were developed with AI tools, as your course policy requires.

## Attribution
- Libraries and tools listed in the README "Attribution" section.
