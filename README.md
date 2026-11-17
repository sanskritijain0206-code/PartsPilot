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
- Builds and runs tests in an isolated sandbox (`--network none`, resource limits).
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
│   │   ├── api/v1/        # Health, Reviews, Findings, BOM, GitHub endpoints
│   │   ├── config.py      # Pydantic Settings & environment variables
│   │   ├── db/            # Async SQLAlchemy engine & models (Review, Finding, Log, BOM)
│   │   ├── agents/        # LangGraph StateGraph & logical agents (Nodes A-H)
│   │   └── sandbox/       # Hardened Docker runner with security controls
│   ├── tests/             # Automated pytest suite (100% pass)
│   └── pyproject.toml
├── frontend/              # React 19 + TypeScript + Vite + Tailwind reviewer dashboard
├── sandboxes/             # Docker runner definitions (Python, Node, Embedded)
├── sample_projects/       # Synthetic test repositories for empirical validation
├── .env.example           # Environment template
└── Makefile               # Development & test orchestration
```

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy (Async), Alembic, Pydantic v2.
- **Orchestration:** LangGraph cyclic state machine with conditional retry and error classification.
- **Sandbox:** Ephemeral Docker containers, network disabled, CPU/RAM throttled, non-root user.
- **Frontend:** React + TypeScript (engineering-grade reviewer interface).
- **Integrations:** GitHub REST API (PyGithub), configurable LLM providers (Gemini, OpenAI, Anthropic).

---

## 3. Quickstart & Setup

### Prerequisites
- Python 3.11+
- Docker daemon running locally
- Node.js 20+ (for frontend)

### Backend Setup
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
4. Run backend automated tests:
   ```bash
   make test
   ```
5. Start the backend development server:
   ```bash
   make run-backend
   ```
   The interactive API documentation is available at:
   - Swagger UI: `http://localhost:8000/docs`
   - Health Probe: `http://localhost:8000/api/v1/health`

---

## 4. Current Implementation Status

- [x] **Phase 1: Project Foundation & Data Architecture**
  - [x] Scalable monorepo folder layout.
  - [x] Pydantic settings with `.env.example`.
  - [x] Async SQLAlchemy database models (`Review`, `Finding`, `ExecutionLog`, `BOMRecord`, `GitHubIssueDraft`).
  - [x] Alembic migration pipeline (`Initial schema` applied).
  - [x] FastAPI application with Health, Reviews, and Findings API endpoints.
  - [x] Pytest automated test suite passing (10 tests).
- [ ] **Phase 2: Docker Sandbox Isolation & Secure Runner**
- [ ] **Phase 3: LangGraph Agent Core (Nodes A-D)**
- [ ] **Phase 4: BOM & Code Evidence Verification (Nodes E-F)**
- [ ] **Phase 5: Verdict Synthesis, HITL Approval & GitHub Integration (Nodes G-H)**
- [ ] **Phase 6: Professional React + TypeScript Reviewer UI**
- [ ] **Phase 7: End-to-End Evaluation & Demonstration**
