# PartsPilot

### An agentic AI system that reviews hardware and software project submissions

**Team:** Loop Lab · **Members:** Sanskriti Jain, Bikash Jha
**Course:** Agentic AI (AI-IA) · **Instructors:** Venkata Gopal E, Mahfooz Ali

---

## 1. What it does

A reviewer pastes a GitHub repository link. PartsPilot's agent:

1. **Clones** the repository into an isolated workspace and takes an **inventory** (language, build system, README, BOM, tests).
2. **Plans** the review based on what it found (software, firmware or mixed).
3. **Extracts the README's claims** (features, setup steps, hardware, results).
4. **Builds** the project and **runs its tests** inside a locked-down Docker sandbox. When something fails, it **diagnoses why and retries another way** (for example, it installs the declared dependencies, or switches from pytest to unittest) before concluding anything.
5. **Checks each claim against evidence:** code search, files that the README references, and real test results. A vague claim gets an extra check instead of a guess.
6. **Compares the bill of materials with the code in both directions:** parts listed but never used, parts used but not listed, and documented pins that don't match the firmware.
7. **Drafts findings, GitHub issues, a verdict and a justification note.** Each finding is labelled **Verified** (backed by a log, a test or a code reference) or **Suggested** (the agent's judgement only).
8. **Waits for the reviewer.** The reviewer approves, edits or drops each finding, then publishes. Only approved findings become GitHub issues. Nothing is posted without approval.

The reviewer's rubric and past approve/reject decisions are stored, so later reviews follow the same standards.

---

## 2. Architecture

```mermaid
flowchart LR
    UI["React reviewer UI<br/>(frontend/)"] -- REST + JWT --> API["FastAPI backend<br/>(backend/app/api)"]
    API --> DB[("SQLite / PostgreSQL<br/>users, reviews, findings,<br/>logs, BOM, drafts, events")]
    API -- starts --> AG["LangGraph review agent<br/>(backend/app/agents)"]
    AG --> GIT["git clone<br/>(hooks & submodules off)"]
    AG --> SB["Docker sandbox<br/>no network, read-only, non-root"]
    AG --> LLM["Google Gemini<br/>(optional, heuristic fallback)"]
    AG --> TOOLS["Tools: code search,<br/>BOM parser, claim checker"]
    API -- after approval --> GH["GitHub API<br/>issues + review note"]
```

### Agent workflow (LangGraph state machine)

```mermaid
flowchart TD
    A[Clone] -->|private / missing repo| F[Fail with clear message]
    A --> B[Inventory: language, README, BOM, tests]
    B --> C[Plan: choose checks by repo type]
    C --> D[Extract README claims]
    D --> E[Build in sandbox]
    E -->|diagnose: recoverable| E
    E --> T[Run tests in sandbox]
    T -->|diagnose: recoverable| T
    T --> V[Verify claims against evidence]
    V --> M[Compare BOM with code]
    M --> R[Draft findings, issues, verdict, note]
    R --> H{{Reviewer approves / edits / drops}}
    H --> P[Publish approved issues + note to GitHub]
```

**How the build/test retry loop decides** (`backend/app/agents/strategy.py`):

| What the agent observes | What it does |
|---|---|
| `ModuleNotFoundError` and the project declares dependencies | Retries after installing them in a separate setup container |
| Module still missing after installing declared deps | Reports a **project** problem: dependency not declared |
| pytest collected no tests | Retries with `python -m unittest discover` |
| Timeout | Retries once with a longer limit, then reports that it may hang |
| Docker not running / runner image missing / out of memory | Flags an **environment** problem and doesn't blame the project |
| Syntax error, failing assertion, compiler error | Reports a project problem with the key error line as evidence |

**Verdict rules** are deterministic (`backend/app/agents/tools/drafting.py`). The LLM never decides the verdict; it only helps write the justification note.
- **Fail:** the build fails, the tests fail, or there is a high/critical **verified** problem
- **Conditional pass:** verified problems of lower severity, no tests, or checks that couldn't run
- **Pass:** builds, tests pass, and no verified problems

---

## 3. Tech stack

| Part | Technology |
|---|---|
| Agent orchestration | LangGraph (`StateGraph` with conditional retry edges) |
| LLM | Google Gemini via `google-genai` (optional: heuristic mode without a key) |
| Backend | Python 3.11+, FastAPI, SQLAlchemy (async), Alembic, Pydantic v2 |
| Auth | bcrypt password hashing, JWT access tokens, server-side revocation on sign-out |
| Sandbox | Docker SDK: `network_mode=none`, read-only rootfs, non-root, caps dropped, CPU/RAM/PID limits |
| Build/test runners | pip/pytest, npm, PlatformIO, arduino-cli (images in `sandboxes/`) |
| GitHub | PyGithub (issues + review note) |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, React Router ("Midnight Blue + Neon" theme in `src/theme.css`) |
| Tests | pytest (80 backend tests), Playwright end-to-end UI test, evaluation harness over 12 labelled repos |

---

## 4. Setup (macOS)

### Prerequisites
- **Python 3.11+** (`brew install python@3.12`)
- **Node.js 20.19+** (`brew install node`)
- **Docker Desktop**, running
- **Git**

### Steps

```bash
# 1. Get the code
git clone https://github.com/sanskritijain0206-code/PartsPilot.git
cd PartsPilot

# 2. Create .env, install backend + frontend dependencies, create the database
make setup

# 3. Edit .env and set at least:
#      SECRET_KEY=...   (python3 -c "import secrets; print(secrets.token_urlsafe(48))")
#      GEMINI_API_KEY=... (free at https://aistudio.google.com/apikey; optional)
#      GITHUB_TOKEN=...   (optional; only needed to publish issues)

# 4. Build the sandbox images (once; needs Docker Desktop running)
make docker-build-runners

# 5. (Optional) check your keys - nothing is posted
make check-gemini
make check-github REPO=your-name/your-test-repo

# 6. Run it
make start         # builds the UI and serves everything at http://localhost:8000
# or, while developing:
make dev           # backend on :8000 (API docs at /docs) + hot-reloading UI on :5173
```

Open the app, **create an account**, and start a review. To try it without internet, choose one of the
**samples** on the *New review* page.

> Updating from an older version with an existing `backend/partspilot.db`? Run `make migrate`. If the old
> database was created without migrations and the migration fails, delete `backend/partspilot.db` and run `make migrate` again.

### Configuration (`.env`)

| Variable | Purpose | Default |
|---|---|---|
| `SECRET_KEY` | Signs sign-in tokens. **Set this.** | insecure dev value |
| `LLM_PROVIDER` | `gemini` or `mock` (heuristics only) | `gemini` |
| `LLM_MODEL` | Gemini model name | `gemini-3.8-flash` |
| `GEMINI_API_KEY` | Gemini API key; without it the agent uses heuristics | empty |
| `GITHUB_TOKEN` | Token with *Issues: write*, used only to publish approved issues | empty |
| `DOCKER_TIMEOUT_SECONDS` | Time limit per build/test command | `120` |
| `SANDBOX_ALLOW_DEPENDENCY_INSTALL` | Allow the separate, network-enabled dependency setup step | `true` |
| `MAX_STEP_RETRIES` | Extra attempts the agent may make per build/test step | `2` |
| `MAX_REPO_SIZE_MB` | Larger repositories are refused | `200` |
| `MAX_CONCURRENT_REVIEWS` | Reviews that can run at once | `2` |

All options are listed in [`.env.example`](.env.example).

---

## 5. Using PartsPilot

1. **Sign up / sign in.** Every reviewer has their own reviews, rubric and decision history.
2. **Settings → Default review rubric:** write your standards (for example "tests are required"). They are applied to each new review and quoted in the justification note.
3. **New review:** paste `https://github.com/owner/repo` (optionally a branch/commit and a one-off rubric), or click a sample.
4. **Watch the agent:** the review page shows the pipeline and a live timeline of every decision the agent makes.
5. **Check the findings:** read the evidence, then **Approve**, **Edit** (title, description, severity, note) or **Drop** each one. Hints like *"You rejected 2 similar findings before"* come from your earlier decisions. **Approve all verified** is a shortcut.
6. **Approve the review** (optionally override the verdict and add notes), or **Reject** it. **Reopen** undoes either.
7. **Publish to GitHub:** creates one issue per approved finding plus a review-note issue. Publishing twice never duplicates issues.
8. **Report:** downloads a Markdown report with the verdict, justification, findings, BOM table and agent timeline.

### API

Interactive docs: `http://localhost:8000/docs`. Main endpoints (all except `/health` and sign-up/sign-in need `Authorization: Bearer <token>`):

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/auth/signup`, `/auth/login` | Create account / sign in (returns a token) |
| POST | `/api/v1/auth/logout` | Sign out (revokes the token) |
| GET/PATCH | `/api/v1/auth/me` | Profile and rubric |
| POST | `/api/v1/auth/change-password` | Change password |
| GET | `/api/v1/reviews/samples` | Bundled sample repositories |
| POST/GET | `/api/v1/reviews` | Start a review / list your reviews |
| GET/DELETE | `/api/v1/reviews/{id}` | Full review (timeline, findings, logs, BOM, drafts) / delete |
| POST | `/api/v1/reviews/{id}/rerun` | Run the agent again |
| POST | `/api/v1/reviews/{id}/decision` | `APPROVE` / `REJECT` / `REQUEST_CHANGES`, optional verdict override |
| POST | `/api/v1/reviews/{id}/publish` | Post approved findings + note to GitHub |
| GET | `/api/v1/reviews/{id}/report` | Markdown report |
| GET/PATCH | `/api/v1/findings/{id}` | Read / approve / edit / drop a finding |
| GET | `/api/v1/health` | Database, Docker, runner images, Gemini and GitHub status |

---

## 6. Testing

```bash
make test            # 80 backend tests (Docker tests are skipped if Docker isn't running)
make evaluate        # score the agent on 12 labelled repositories (see evaluation/README.md)
make test-security   # sandbox containment tests only
make test-e2e        # browser click-through (needs: pip install playwright && python -m playwright install chromium,
                     #  and the app running with `make start`)
```

| Test file | What it covers |
|---|---|
| `test_auth_api.py` | Sign-up validation, sign-in, sign-out revocation, password change, per-user privacy |
| `test_agent_tools.py` | URL validation, claim extraction/verification, BOM parsing and comparison, retry diagnosis, verdict rules, reviewer memory, LLM fallback |
| `test_agent_pipeline.py` | Full agent runs: pass, dependency retry, failing tests, Docker down, firmware BOM audit, private repo, memory, plus a real Docker run |
| `test_publish_api.py` | Approval gate, publishing only approved findings, no duplicates, GitHub errors, edits updating drafts, report |
| `test_sandbox_security.py` | Non-root, read-only filesystem, no network, resource limits (real Docker) |
| `e2e/ui_smoke_test.py` | Every button and flow in the UI, in a real browser |

### Evaluation (proposal section 9)

`make evaluate` runs the agent on the 12 labelled repositories in `evaluation/ground_truth.json`
(normal, edge and failure cases) and reports precision, recall, verdict agreement, evidence-backed
share, build/test diagnosis accuracy and review time. See [`evaluation/README.md`](evaluation/README.md).

| Sample | Seeded fault | Expected result |
|---|---|---|
| `good_python_project`, `node_project` | none | Pass, no findings |
| `failing_build_project` | syntax error | Build fails → Fail |
| `failing_test_project` | failing assertion | Tests fail → Fail |
| `readme_claims_project` | README claims code/files that don't exist | 3 verified README findings |
| `undeclared_dependency_project` | imports `requests` without declaring it | Retry diagnosis → "declares no dependencies" |
| `no_tests_project` | no tests | pytest → unittest fallback → "No automated tests" |
| `hanging_test_project` | test never finishes | Timeout, longer retry, then reported |
| `non_english_readme_project` | Spanish README with a false claim | Claim still extracted and checked |
| `bad_bom_arduino_project` | BMP280 unused, Servo not in BOM, pin 9 vs 5 | All 3 BOM mismatches |
| `arduino_sketch_no_bom` | no BOM, README lists an unused HC-SR04; needs `DHT.h` | Missing-library retry, BOM missing, HC-SR04 unused |
| `unreadable_bom_project` | corrupted BOM file | Clear "BOM can't be read" finding, no crash |

A first run in heuristic mode (no Gemini key, firmware images unavailable on that machine) scored 94% precision,
94% recall and 100% evidence-backed findings. Its one miss (Python 3.12's unittest reporting "NO TESTS RAN") has
since been fixed. Run `make evaluate` on your own machine for the final numbers.

---

## 7. Safety and ethics

- **Untrusted code only runs in the sandbox:** no network during build/test, read-only root filesystem, non-root user, all capabilities dropped, CPU/RAM/process/time limits, no host folders mounted, everything deleted afterwards. Cloning disables git hooks, submodules and local-file transports.
- **Evidence first:** every finding carries its evidence and is labelled Verified or Suggested. Unclear claims are not reported as problems.
- **Human in control:** the verdict is advisory. Nothing is posted to GitHub until the reviewer approves the review, and only approved findings are posted.
- **Secrets:** `GEMINI_API_KEY`, `GITHUB_TOKEN` and `SECRET_KEY` are read from `.env` (git-ignored), never stored in the database or sent to the browser. Passwords are bcrypt-hashed.
- **Transparency:** posted issues and notes say they were drafted with AI assistance.
- **Fairness:** every repository gets the same checks; the agent judges evidence, not people.

## 8. Limitations

- Only **public** GitHub repositories can be reviewed.
- Firmware **unit tests need real hardware**; only PlatformIO `native` tests run in the sandbox. Firmware is still compiled.
- The dependency setup step needs network access (in its own container) and can be turned off.
- Without a Gemini key, claim extraction and the justification note use simpler heuristics.
- BOM matching uses a catalogue of common maker parts plus code search; unusual parts get *Suggested* rather than *Verified* findings.
- Reviews run inside the API process (one server). For many users, move them to a task queue.

---

## 9. Project structure

```text
PartsPilot/
├── backend/
│   ├── app/
│   │   ├── agents/            # LangGraph agent: graph.py, strategy.py (retry/diagnosis), context.py, runner.py, llm.py
│   │   │   └── tools/         # repo.py (clone, search), claims.py, bom.py, drafting.py (verdict, memory)
│   │   ├── api/v1/            # auth, reviews, findings, sandbox, health endpoints
│   │   ├── auth/              # password hashing, JWT, current-user dependency
│   │   ├── db/                # SQLAlchemy models and session
│   │   ├── sandbox/           # hardened Docker runner + project detector
│   │   ├── services/          # GitHub publishing, Markdown report builder
│   │   └── schemas/           # Pydantic request/response models
│   ├── alembic/               # database migrations
│   └── tests/                 # pytest suite
├── frontend/                  # React + TypeScript UI (theme colours in src/theme.css)
├── sandboxes/                 # Dockerfiles for the python / node / embedded runners
├── sample_projects/           # repositories with seeded faults for testing and demos
├── e2e/                       # Playwright browser test
├── .env.example               # configuration template
└── Makefile                   # setup, run and test commands
```

## 10. Status

- [x] Phase 1: project foundation, data model, migrations
- [x] Phase 2: hardened Docker sandbox and project detection
- [x] Phase 3: LangGraph agent core (clone, inventory, plan, claims, build/test with retries)
- [x] Phase 4: evidence verification of README claims, BOM-vs-code and pin checks
- [x] Phase 5: verdict, justification, reviewer approval, reviewer memory, GitHub publishing
- [x] Phase 6: React reviewer UI with accounts and sign-in
- [x] Phase 7: automated tests, end-to-end UI test, seeded-fault samples

## Attribution

Built with FastAPI, LangGraph, SQLAlchemy, Docker SDK for Python, PyGithub, Google GenAI SDK, React, Vite,
Tailwind CSS and lucide icons. Parts of the implementation were developed with AI assistance (Claude).
