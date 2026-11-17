# PartsPilot

### An Agentic AI System for Hardware & Software Project Submissions

**Team:** Loop Lab  
**Team Members:**
- Sanskriti Jain
- Bikash Jha  

**Course:** Agentic AI (AI-IA)  
**Submission Deadline:** 27 November 2026  

---

## 1. Overview

**PartsPilot** is an autonomous, agentic review system engineered to evaluate complex hardware and software project submissions. Rather than relying on superficial text matching, PartsPilot performs empirical verification:
- Clones target repositories into isolated, hardened Docker containers.
- Identifies languages, frameworks, test harnesses, and Bill of Materials (BOM).
- Builds and runs tests in an isolated sandbox (`network_mode="none"`, resource limits, read-only rootfs).
- Cross-references README claims against actual code AST and runtime execution traces.
- Audits BOM components against hardware driver imports, I2C/SPI addresses, and pin assignments.
- Classifies findings into `VERIFIED` and `SUGGESTED`.
- Provides an engineering dashboard with Human-in-the-Loop (HITL) approval before publishing GitHub issues or verdict reports.

---

## 2. Architecture & Tech Stack

```text
PartsPilot/
├── backend/               # FastAPI + LangGraph + SQLAlchemy + Alembic
│   ├── app/
│   │   ├── api/v1/        # Health, Reviews, Findings, Sandbox endpoints
│   │   ├── config.py      # Pydantic Settings & environment variables
│   │   ├── db/            # Async SQLAlchemy engine & models (Review, Finding, Log, BOM)
│   │   ├── sandbox/       # Hardened Docker runner with zero-trust perimeter & detector
│   │   ├── services/      # SandboxService coordinating builds & test runs
│   │   ├── agents/        # LangGraph StateGraph & logical agents (Nodes A-H)
│   │   └── schemas/       # Strongly typed Pydantic models & DTOs
│   ├── tests/             # Automated pytest suite (28 tests, 100% pass)
│   └── pyproject.toml
├── frontend/              # React 19 + TypeScript + Vite + Tailwind reviewer dashboard
├── sandboxes/             # Docker runner definitions (Python, Node, Embedded)
│   ├── python-runner/     # Python 3.11, pytest, coverage, non-root user
│   ├── node-runner/       # Node 20, npm, jest/vitest, non-root user
│   └── embedded-runner/   # PlatformIO, arduino-cli, non-root user
├── sample_projects/       # Synthetic test repositories for empirical validation
│   ├── good_python_project/
│   ├── failing_build_project/
│   ├── failing_test_project/
│   └── bad_bom_arduino_project/
├── .env.example           # Environment template
└── Makefile               # Development & test orchestration
```

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy (Async), Alembic, Pydantic v2.
- **Orchestration:** LangGraph cyclic state machine with conditional retry and error classification.
- **Sandbox Security Perimeter:**
  - Ephemeral containers with `network_mode="none"` (zero runtime network egress).
  - `read_only=True` root filesystem with memory-backed tmpfs (`/tmp`, `/home`).
  - Zero host directory bind-mounts: source code is streamed into ephemeral Docker-managed volumes.
  - Non-root user (`uid 1000:1000`).
  - Linux capabilities dropped (`cap_drop=["ALL"]`) and `no-new-privileges:true`.
  - Resource throttles: 2.0 CPUs, 2GB RAM, 100 PIDs (fork-bomb mitigation), 120s timeout.
- **Frontend:** React + TypeScript (engineering-grade reviewer interface).
- **Integrations:** GitHub REST API (PyGithub), configurable LLM providers (Gemini, OpenAI, Anthropic).

---

## 3. Quickstart & Setup

### Prerequisites
- Python 3.11+
- Docker daemon running locally
- Node.js 20+ (for frontend)

### Backend & Sandbox Setup
1. Clone the repository and navigate into the root directory:
   ```bash
   cd PartsPilot
   ```
2. Copy the environment configuration template:
   ```bash
   cp .env.example .env
   ```
3. Install dependencies and run database migrations:
   ```bash
   make install
   make migrate
   ```
4. Build the hardened Docker runner images:
   ```bash
   make docker-build-runners
   ```
5. Run the complete automated test suite (including Docker security isolation tests):
   ```bash
   make test
   ```
   Or run specifically the security tests:
   ```bash
   make test-security
   ```
6. Start the backend development server:
   ```bash
   make run-backend
   ```
   Interactive documentation:
   - Swagger UI: `http://localhost:8000/docs`
   - Health Probe: `http://localhost:8000/api/v1/health`
   - Sandbox Technology Detection: `POST http://localhost:8000/api/v1/sandbox/detect`

---

## 4. Current Implementation Status

- [x] **Phase 1: Project Foundation & Data Architecture**
  - [x] Scalable monorepo folder layout.
  - [x] Pydantic settings with `.env.example`.
  - [x] Async SQLAlchemy database models (`Review`, `Finding`, `ExecutionLog`, `BOMRecord`, `GitHubIssueDraft`).
  - [x] Alembic migration pipeline (`Initial schema` applied).
  - [x] FastAPI application with Health, Reviews, and Findings API endpoints.
  - [x] Pytest automated test suite passing (10 tests).
- [x] **Phase 2: Docker Sandbox Isolation & Secure Runner**
  - [x] Hardened Dockerfiles (`python-runner`, `node-runner`, `embedded-runner`).
  - [x] BuildStrategyDetector (Python, Node, PlatformIO, Arduino, Hybrid detection).
  - [x] DockerSandboxRunner with zero-trust perimeter (`network_mode="none"`, `read_only=True`, non-root user, CPU/RAM/PID limits, zero host mounts).
  - [x] Distinction between environment failures (missing tools, timeout, OOM) and true code bugs (syntax error, assertion failure).
  - [x] REST endpoints: `POST /sandbox/detect`, `POST /sandbox/reviews/{id}/execute`, `GET /sandbox/reviews/{id}/logs`.
  - [x] Automated test suite expanded to 28 passing tests (100% pass rate).
- [ ] **Phase 3: LangGraph Agent Core (Nodes A-D)**
- [ ] **Phase 4: BOM & Code Evidence Verification (Nodes E-F)**
- [ ] **Phase 5: Verdict Synthesis, HITL Approval & GitHub Integration (Nodes G-H)**
- [ ] **Phase 6: Professional React + TypeScript Reviewer UI**
- [ ] **Phase 7: End-to-End Evaluation & Demonstration**
