# PartsPilot

### Autonomous Agentic AI Hardware Project Discovery, Compatibility Verification & Firmware Building Platform

**Team:** Loop Lab  
**Team Members:**
- Sanskriti Jain
- Bikash Jha  

**Course:** Agentic AI (AI-IA)  
**Submission Date:** 29 November 2026  
**Repository:** [https://github.com/sanskritijain0206-code/PartsPilot](https://github.com/sanskritijain0206-code/PartsPilot)  
**Branch:** `feature/langgraph-agent-core`

---

## 1. Executive Summary & Vision

A major dilemma in maker, student, and embedded engineering spaces is **the component inventory problem**:
A user owns an assortment of electronic components (e.g. an Arduino Uno, HC-SR04 ultrasonic sensor, SG90 servo motor, resistors, jumper wires, external battery pack), but does not know what feasible, safe, and exciting projects can be built using those exact parts.

Generic conversational AI models hallucinate incompatible pinouts, fail to check logic voltage thresholds (e.g. frying 3.3V GPIOs with 5V signals), and overlook motor current draw (e.g. running high-stall servo motors directly off an Arduino 5V pin without dedicated external power and common ground).

**PartsPilot solves this problem as a genuine, end-to-end Agentic AI platform:**
1. **Inventory Management & Catalog Grounding:** Users input their owned electronic components manually or via CSV/JSON import. Components are matched against a verified hardware catalog containing electrical ratings, pinouts, logic voltages, and interface protocols.
2. **7-Agent LangGraph Workflow:** A multi-agent state machine researches components, synthesizes project concepts, deterministically evaluates electrical compatibility, generates Arduino C++ firmware matching verified pinouts, and tests compilation in an isolated Docker sandbox with bounded self-repair.
3. **Deterministic Hardware Verification:** Pin collisions, 5V vs 3.3V logic level shifting, servo stall current power budgets, mandatory common ground wiring, LED series current-limiting resistors, and I2C address conflicts are evaluated deterministically in Python—never left to probabilistic LLM guesswork.
4. **One-Part-Away Discovery Mode:** Identifies compelling projects that require exactly **one** additional component, giving the user the exact electrical specifications, justification, and alternatives.
5. **Strict Human-in-the-Loop Governance:** Project build instructions, wiring plans, and safety reviews require explicit reviewer approval before release.
6. **Dual-Mode Capability:** Features both the primary **Hardware Project Discovery Platform** and a secondary **GitHub Repository Submission Reviewer** for automated code, claim, and BOM auditing.

---

## 2. 7-Agent LangGraph Architecture

PartsPilot coordinates 7 specialized agent nodes using a LangGraph cyclic state machine:

```mermaid
flowchart TD
    Start([User Inventory Input]) --> A[1. Inventory Understanding Agent]
    A --> B[2. Component Research Agent]
    B --> C[3. Project Generation Agent]
    C --> D[4. Hardware Compatibility Agent]
    D --> E[5. Firmware Code Generation Agent]
    E --> F[6. Build & Repair Sandbox Agent]
    F -->|Compile Error & Attempts < 3| F_Repair[Self-Repair Code Loop]
    F_Repair --> F
    F -->|Compile OK or Attempts = 3| G[7. Project Ranking & Recommendation Agent]
    G --> Checkpoint{Human Reviewer Checkpoint}
    Checkpoint -->|Reviewer Approves| Approved[Publish Verified Build Instructions]
    Checkpoint -->|Reject / Request Changes| Revise[Update Safety Notes & Archive]
```

### The Seven Agents:

| Agent | Name | Primary Responsibility | Input State | Output State |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **Inventory Understanding Agent** | Normalizes component names, models, and quantities; categorizes into microcontrollers, sensors, actuators, displays, power, passives; detects missing specs. | `raw_inventory` | `normalized_inventory`, `available_microcontrollers`, `inventory_categories` |
| **2** | **Component Research Agent** | Queries verified hardware catalog / datasheets to extract pinouts, operating voltages, logic levels, current draw, interface requirements, and safety limitations. | `normalized_inventory` | `component_datasheets`, `execution_trace` |
| **3** | **Project Generation Agent** | Synthesizes 3–5 practical embedded project candidates matching available components; generates **One-Part-Away** project candidates with missing part specs. | `component_datasheets`, `target_board` | `project_candidates`, `execution_trace` |
| **4** | **Hardware Compatibility Agent** | **Deterministic Python Engine**: Verifies pin conflicts, logic voltage levels (5V vs 3.3V), current limits (servo stall current, external power, common ground), LED series resistors, I2C bus address collisions; generates exact connection plan. | `project_candidates`, `normalized_inventory` | `verified_candidates`, `compatibility_checks`, `wiring_plan` |
| **5** | **Code Generation Agent** | Generates complete, synthesizable Arduino C++ firmware (`.ino` / `.cpp`) matching the **exact pin connections** derived in the verified wiring plan. | `verified_candidates`, `wiring_plan` | `generated_code`, `required_libraries` |
| **6** | **Build & Repair Sandbox Agent** | Compiles firmware in hardened Docker containers (`partspilot-runner-embedded:latest`); engages bounded **repair retry loop (up to 3 attempts)** on compiler errors. | `generated_code`, `target_board` | `build_status`, `build_stdout`, `build_stderr`, `repair_history` |
| **7** | **Project Ranking Agent** | Ranks candidates into `VERIFIED_FEASIBLE`, `CONDITIONALLY_FEASIBLE`, `NOT_FEASIBLE`; computes weighted score (0–100); isolates `one_part_away_projects`. | `verified_candidates`, `build_status` | `ranked_projects`, `one_part_away_projects` |

---

## 3. Deterministic Hardware Verification Rules

PartsPilot strictly enforces real-world electrical engineering rules:

### 1. Actuator Current & Mandatory Common Ground
- **The Rule:** SG90 micro servos draw ~650mA stall current; MG996R servos draw ~2.5A. Microcontroller onboard regulators (e.g. Arduino Uno 5V rail via USB) can only supply ~400–500mA total before brownout or reset.
- **Verification:** Servos and motors **cannot** be powered directly from the MCU 5V header under load.
  - If inventory lacks an external 5V power supply: flagged as `FAIL` with severity `CRITICAL`.
  - If external power supply is present: flagged as `PASS (WARNING)` with mandatory requirement: **External supply Ground (GND) and Microcontroller Ground (GND) MUST be connected together (Common Ground)** for signal reference.

### 2. Logic Voltage Level Shifting (5V vs 3.3V)
- **The Rule:** Microcontrollers like ESP32 and RP2040 (Raspberry Pi Pico) operate strictly on 3.3V logic and are **not 5V tolerant**.
- **Verification:** Connecting a 5V sensor output (e.g. HC-SR04 ECHO pin at 5V) directly into an ESP32 GPIO pin will permanently destroy the microcontroller pin.
  - If inventory lacks level shifters or divider resistors: flagged as `FAIL` with severity `CRITICAL`.
  - If resistors (e.g. 1kΩ and 2kΩ) or level shifters are present: flagged as `WARNING` with instructions for wiring a voltage divider.

### 3. LED Current Limiting
- **The Rule:** Standard LEDs connected directly across 5V or 3.3V without a series resistor draw excessive current (>50mA) and burn out immediately.
- **Verification:** An LED connection without a series 220Ω–330Ω resistor is flagged as `FAIL / CRITICAL`.

### 4. Exclusive GPIO Collisions & Bus Sharing
- **The Rule:** Two independent digital sensors or actuators cannot share the same GPIO pin (e.g. pin D9).
- **Verification:** Detected pin collisions report `FAIL / CRITICAL`. Shared I2C lines (SDA/SCL) are permitted **only** when devices have distinct 7-bit addresses (e.g. 0x3C vs 0x27).

---

## 4. Technology Stack

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy (Async aiosqlite / PostgreSQL), Alembic migrations, Pydantic v2.
- **Agent Orchestration:** LangGraph cyclic state machine with conditional self-repair edges.
- **Hardware Catalog:** Built-in verified catalog of microcontrollers (Uno, Nano, ESP32, Pico), sensors (HC-SR04, DHT11/22, PIR, LDR, Potentiometer), actuators (SG90 servo, DC motors, buzzer), displays (SSD1306 OLED, LCD 1602 I2C), power modules, and passives.
- **Deterministic Verifier:** Pure Python electrical rule verification engine (`HardwareVerifier`).
- **Sandbox Isolation:** Docker SDK for Python, `partspilot-runner-embedded:latest` with `network_mode="none"`, read-only root, non-root user (1000:1000), dropped capabilities, and CPU/memory quotas.
- **Frontend:** React 18, TypeScript, Tailwind CSS, Lucide React icons, Vite.
- **Automated Testing:** 77 automated backend and security tests covering Scenarios A through I.

---

## 5. Verification Test Suite: Scenarios A through I

PartsPilot includes an automated test suite verifying all required real-world scenarios in `backend/tests/test_hardware_project_platform.py`:

| Scenario | Test Function | Verified Behavior | Status |
| :--- | :--- | :--- | :--- |
| **Scenario A** | `test_scenario_a_basic_inventory_discovery` | Discovers projects for Uno + HC-SR04 + Servo + Power + Resistor kit; validates `VERIFIED_FEASIBLE` status and collision-free wiring. | **PASS** |
| **Scenario B** | `test_scenario_b_pin_conflict_detection` | Detects two components assigned to pin D9 simultaneously; triggers `FAIL` with severity `CRITICAL`. | **PASS** |
| **Scenario C** | `test_scenario_c_voltage_incompatibility_detection` | Flags 5V HC-SR04 ECHO pin into 3.3V ESP32 without level shifter as `FAIL` / `CRITICAL` overvoltage hazard. | **PASS** |
| **Scenario D** | `test_scenario_d_missing_component` | Identifies projects missing multiple required inventory components; assigns `NOT_FEASIBLE`. | **PASS** |
| **Scenario E** | `test_scenario_e_embedded_compilation_success` | Validates that generated Arduino C++ firmware compiles cleanly with zero syntax/type errors. | **PASS** |
| **Scenario F** | `test_scenario_f_compilation_failure_and_repair_loop` | Injects syntax error; verifies compiler failure detection and bounded repair loop resolution within 3 attempts. | **PASS** |
| **Scenario G** | `test_scenario_g_unknown_component_spec` | Handles unrecognized custom components cleanly by marking specs `UNKNOWN` without crashing. | **PASS** |
| **Scenario H** | `test_scenario_h_human_approval_checkpoint` | Enforces human-in-the-loop checkpoint: projects start unapproved until explicit reviewer API call. | **PASS** |
| **Scenario I** | `test_scenario_i_one_part_away_mode` | Detects projects needing exactly 1 missing part; populates missing component specs, justification, and alternatives. | **PASS** |

---

## 6. Getting Started & Running PartsPilot

### Prerequisites
- macOS or Linux
- Python 3.11+
- Node.js 18+ and npm
- Docker Desktop (running)

### 1. Installation
Clone the repository and install all backend and frontend dependencies:
```bash
git checkout feature/langgraph-agent-core
make install
```
*(Or individually: `make install-backend` and `make install-frontend`)*

### 2. Build Docker Runner Images
Build the hardened execution sandboxes:
```bash
make docker-build-runners
```
*(Builds `partspilot-runner-embedded:latest`, `partspilot-runner-python:latest`, and `partspilot-runner-node:latest`)*

### 3. Initialize Database
Initialize the database tables and apply schema migrations:
```bash
make migrate
```

### 4. Run Automated Test Suite
Execute the entire test suite (77 tests):
```bash
make test
```
To run the hardware discovery platform test suite specifically:
```bash
cd backend && .venv/bin/pytest tests/test_hardware_project_platform.py -v
```

### 5. Start the Application
In separate terminal windows:

**Start FastAPI Backend:**
```bash
make run-backend
```
*Backend runs on `http://localhost:8000`. Interactive OpenAPI documentation available at `http://localhost:8000/docs`.*

**Start Vite Frontend:**
```bash
make run-frontend
```
*Frontend runs on `http://localhost:5173`.*

---

## 7. User Walkthrough: How to Use PartsPilot

1. **Dashboard (`http://localhost:5173/`):**
   - View your hardware metrics: owned components, detected microcontrollers, verified feasible projects, and One-Part-Away opportunities.
2. **My Inventory (`http://localhost:5173/#inventory`):**
   - Click **Add Component** to add parts (e.g. *Arduino Uno R3*, *HC-SR04 Ultrasonic Sensor*, *SG90 Micro Servo*, *External 5V Power Supply*, *220 ohm Resistor*, *Jumper Wires*).
   - Component names auto-match against the verified hardware catalog to auto-fill electrical ratings and logic voltages.
   - Alternatively, click **Import CSV/JSON** or **Load Sample Kit**.
3. **Discover Projects (`http://localhost:5173/#discover`):**
   - Select your target board (e.g. *Arduino Uno R3*).
   - Click **Run Project Discovery**. Watch the live 7-Agent LangGraph workflow progress through inventory understanding, component research, concept synthesis, deterministic verification, code generation, and Docker sandbox compilation.
   - Explore candidate project cards with feasibility badges (`VERIFIED FEASIBLE`, `CONDITIONALLY FEASIBLE`, `NOT FEASIBLE`), ranking score (e.g. 98/100), and difficulty.
   - Review the **One-Part-Away** section for projects that can be built if you acquire just 1 additional component.
4. **Project Detail & Build Instructions (`http://localhost:5173/#project/<id>`):**
   - Inspect the **Interactive Pin Connection & Wiring Table** with wire colors and safety notes.
   - Review the **Hardware Compatibility Checks Accordion** with evidence, explanations, and required corrections.
   - Review **Critical Electrical Precautions** (Servo external power + Common Ground warning, LED resistor requirement).
   - View and copy the synthesizable **Arduino C++ Firmware**.
   - Check the **Docker Sandbox Build & Compiler Logs** or trigger a fresh container re-compile.
   - Execute the **Human Reviewer Decision Checkpoint**: Click **Approve Project** with reviewer notes.
   - View or download the formatted **Technical Markdown Report**.
5. **Saved Projects (`http://localhost:5173/#my-projects`):**
   - Access your bookmarked builds and verified instructions.
6. **Repository Reviewer Mode (`http://localhost:5173/#reviews`):**
   - Switch to the repository audit tool whenever you want to inspect a GitHub repository submission, extract claims, and verify AST references.

---

## 8. Authors & Academic Integrity

- **Project:** PartsPilot
- **Team:** Loop Lab
- **Authors:** Sanskriti Jain & Bikash Jha
- **Course:** Agentic AI (AI-IA)
- **Status:** Complete, tested, and fully functional.
