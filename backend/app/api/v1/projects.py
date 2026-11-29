import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import (
    InventoryItem,
    ProjectCandidate,
    CompatibilityCheckRecord,
    ProjectExecutionLog,
)
from app.schemas.project import (
    ProjectGenerateRequest,
    ProjectGenerateResponse,
    ProjectCandidateResponse,
    ProjectApprovalRequest,
    ProjectSaveRequest,
    ProjectBuildResponse,
    ProjectReportResponse,
    CompatibilityCheckResponse,
    FeasibilityCategory,
    CheckResult,
    CheckSeverity,
)
from app.agents.hardware_state import HardwareWorkflowState
from app.agents.project_graph import hardware_project_graph
from app.services.hardware_verifier import HardwareVerifier
from app.agents.build_repair_agent import BuildRepairAgent
from app.agents.codegen_agent import CodeGenerationAgent
from app.sandbox.runner import DockerSandboxRunner

logger = logging.getLogger("partspilot.projects_api")
router = APIRouter(prefix="/projects", tags=["Hardware Projects"])


@router.post("/generate", response_model=ProjectGenerateResponse, status_code=status.HTTP_200_OK)
async def generate_projects(
    req: ProjectGenerateRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Triggers the 7-Agent LangGraph workflow to discover, verify, and generate
    buildable hardware projects based on the user's current electronic component inventory.
    """
    # 1. Fetch current inventory from DB
    res = await db.execute(select(InventoryItem))
    inv_items = res.scalars().all()

    if not inv_items:
        raise HTTPException(
            status_code=400,
            detail="Your inventory is empty. Please add electronic components first before discovering projects."
        )

    raw_inventory = [
        {
            "id": it.id,
            "component_name": it.component_name,
            "category": it.category,
            "model": it.model,
            "quantity": it.quantity,
            "voltage_min": it.voltage_min,
            "voltage_max": it.voltage_max,
            "logic_voltage": it.logic_voltage,
            "current_draw_ma": it.current_draw_ma,
            "requires_external_power": it.requires_external_power,
            "interfaces": it.interfaces,
            "pin_count": it.pin_count,
            "pin_definitions": it.pin_definitions,
            "notes": it.notes,
        }
        for it in inv_items
    ]

    # 2. Prepare LangGraph input state
    initial_state = HardwareWorkflowState(
        raw_inventory=raw_inventory,
        target_board_preference=req.target_board,
        difficulty_preference=req.difficulty.value if req.difficulty else None,
        include_one_part_away=req.include_one_part_away,
        max_candidates=req.max_candidates,
    )

    # 3. Execute 7-Agent LangGraph workflow
    try:
        final_state = hardware_project_graph.invoke(initial_state)
    except Exception as e:
        logger.exception("Error executing hardware_project_graph")
        raise HTTPException(status_code=500, detail=f"Agent workflow execution failed: {str(e)}")

    all_generated = final_state.get("ranked_projects", []) + final_state.get("one_part_away_projects", [])

    # 4. Save candidates into database
    db_candidates: List[ProjectCandidate] = []
    for cand in all_generated:
        db_cand = ProjectCandidate(
            title=cand["title"],
            description=cand["description"],
            working_principle=cand["working_principle"],
            target_board=cand.get("target_board", "Arduino Uno R3"),
            difficulty=cand.get("difficulty", "BEGINNER"),
            estimated_complexity=cand.get("estimated_complexity", "LOW"),
            required_components=cand.get("required_components", []),
            available_components=cand.get("available_components", []),
            missing_components=cand.get("missing_components", []),
            is_one_part_away=cand.get("is_one_part_away", False),
            one_part_away_details=cand.get("one_part_away_details"),
            feasibility_category=cand.get("feasibility_category", "CONDITIONALLY_FEASIBLE"),
            ranking_score=cand.get("ranking_score", 0.0),
            ranking_reasons=cand.get("ranking_reasons", []),
            wiring_plan=cand.get("wiring_plan", []),
            safety_warnings=cand.get("safety_warnings", []),
            generated_code=cand.get("generated_code"),
            required_libraries=cand.get("required_libraries", []),
            build_status=cand.get("build_status", "PENDING"),
            build_stdout=cand.get("build_stdout"),
            build_stderr=cand.get("build_stderr"),
            repair_attempts=cand.get("repair_attempts", 0),
            repair_history=cand.get("repair_history", []),
            reviewer_approved=False,
            is_saved=False,
        )
        db.add(db_cand)
        await db.flush()  # Populates db_cand.id

        # Insert compatibility checks
        for c in cand.get("compatibility_checks", []):
            db_chk = CompatibilityCheckRecord(
                project_id=db_cand.id,
                check_category=c.get("check_category", "PIN"),
                check_name=c.get("check_name", "Check"),
                result=c.get("result", "UNKNOWN"),
                evidence=c.get("evidence", ""),
                explanation=c.get("explanation", ""),
                severity=c.get("severity", "INFO"),
                required_correction=c.get("required_correction"),
            )
            db.add(db_chk)

        db_candidates.append(db_cand)

    await db.commit()

    # Query saved candidates with relationships
    stmt = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id.in_([c.id for c in db_candidates]))
        .order_by(ProjectCandidate.ranking_score.desc())
    )
    res_saved = await db.execute(stmt)
    saved_items = res_saved.scalars().all()

    projects_resp: List[ProjectCandidateResponse] = []
    one_part_away_resp: List[ProjectCandidateResponse] = []

    for item in saved_items:
        resp_model = ProjectCandidateResponse.model_validate(item)
        if item.is_one_part_away:
            one_part_away_resp.append(resp_model)
        else:
            projects_resp.append(resp_model)

    return ProjectGenerateResponse(
        generated_count=len(saved_items),
        projects=projects_resp,
        one_part_away_projects=one_part_away_resp,
    )


@router.get("", response_model=List[ProjectCandidateResponse])
async def list_projects(
    feasibility: Optional[str] = Query(None, description="Filter by feasibility category"),
    is_one_part_away: Optional[bool] = Query(None, description="Filter One-Part-Away projects"),
    is_saved: Optional[bool] = Query(None, description="Filter saved projects"),
    approved: Optional[bool] = Query(None, description="Filter reviewer approved projects"),
    search: Optional[str] = Query(None, description="Search project title or description"),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .order_by(ProjectCandidate.ranking_score.desc(), ProjectCandidate.created_at.desc())
    )
    if feasibility:
        query = query.where(ProjectCandidate.feasibility_category == feasibility)
    if is_one_part_away is not None:
        query = query.where(ProjectCandidate.is_one_part_away == is_one_part_away)
    if is_saved is not None:
        query = query.where(ProjectCandidate.is_saved == is_saved)
    if approved is not None:
        query = query.where(ProjectCandidate.reviewer_approved == approved)
    if search:
        s = f"%{search}%"
        query = query.where(
            (ProjectCandidate.title.ilike(s)) | (ProjectCandidate.description.ilike(s))
        )

    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{project_id}", response_model=ProjectCandidateResponse)
async def get_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id == project_id)
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    return project


@router.post("/{project_id}/verify", response_model=ProjectCandidateResponse)
async def verify_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Re-executes hardware compatibility verification against the current inventory."""
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id == project_id)
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    res_inv = await db.execute(select(InventoryItem))
    inv_items = res_inv.scalars().all()

    # Re-verify
    report = HardwareVerifier.verify(
        target_board_name=project.target_board,
        required_components=project.required_components,
        inventory_items=inv_items,
        candidate_wiring_plan=project.wiring_plan,
    )

    project.feasibility_category = report.feasibility_category.value
    project.ranking_score = report.ranking_score
    project.ranking_reasons = report.ranking_reasons
    project.wiring_plan = report.wiring_plan
    project.safety_warnings = report.safety_warnings
    project.is_one_part_away = report.is_one_part_away
    project.one_part_away_details = report.one_part_away_details
    project.available_components = report.available_components
    project.missing_components = report.missing_components

    # Update checks
    await db.execute(delete(CompatibilityCheckRecord).where(CompatibilityCheckRecord.project_id == project_id))
    for c in report.checks:
        chk = CompatibilityCheckRecord(
            project_id=project.id,
            check_category=c.check_category,
            check_name=c.check_name,
            result=c.result.value,
            evidence=c.evidence,
            explanation=c.explanation,
            severity=c.severity.value,
            required_correction=c.required_correction,
        )
        db.add(chk)

    await db.commit()
    await db.refresh(project)
    return project


@router.post("/{project_id}/generate-code", response_model=ProjectCandidateResponse)
async def generate_code(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Regenerates firmware code for the project matching verified pinout."""
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id == project_id)
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    code, libs = CodeGenerationAgent._generate_arduino_code(
        title=project.title,
        board=project.target_board,
        wiring=project.wiring_plan or [],
    )
    project.generated_code = code
    project.required_libraries = libs
    await db.commit()
    await db.refresh(project)
    return project


@router.post("/{project_id}/build", response_model=ProjectBuildResponse)
async def build_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Compiles the project firmware in the Docker sandbox with bounded repair retry."""
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id == project_id)
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    if not project.generated_code:
        raise HTTPException(status_code=400, detail="Project does not have generated firmware code to build.")

    runner = DockerSandboxRunner()
    current_code = project.generated_code
    attempts = 0
    build_status = "PENDING"
    stdout = ""
    stderr = ""
    exit_code = 0
    repair_history = list(project.repair_history or [])

    while attempts <= BuildRepairAgent.MAX_REPAIR_ATTEMPTS:
        success, stdout, stderr, exit_code = BuildRepairAgent._execute_compilation(
            code=current_code,
            board=project.target_board,
            runner=runner,
        )
        if success:
            build_status = "SUCCESS"
            if attempts > 0:
                repair_history.append({
                    "attempt": attempts,
                    "action": "repair_verified",
                    "status": "RESOLVED",
                    "note": f"Successfully compiled after {attempts} repair iteration(s).",
                })
            break
        else:
            attempts += 1
            entry = {
                "attempt": attempts,
                "action": "repair_attempt",
                "error_sample": (stderr or stdout)[:300],
                "status": "ATTEMPTED",
            }
            if attempts <= BuildRepairAgent.MAX_REPAIR_ATTEMPTS:
                repaired_code, fix_desc = BuildRepairAgent._repair_code(current_code, stderr, stdout)
                entry["fix_description"] = fix_desc
                repair_history.append(entry)
                current_code = repaired_code
            else:
                entry["status"] = "EXHAUSTED"
                repair_history.append(entry)
                build_status = "FAILED"

    project.generated_code = current_code
    project.build_status = build_status
    project.build_stdout = stdout
    project.build_stderr = stderr
    project.repair_attempts = attempts
    project.repair_history = repair_history
    await db.commit()

    return ProjectBuildResponse(
        project_id=project.id,
        build_status=build_status,
        exit_code=exit_code,
        build_stdout=stdout,
        build_stderr=stderr,
        repair_attempts=attempts,
        success=(build_status == "SUCCESS"),
    )


@router.post("/{project_id}/approve", response_model=ProjectCandidateResponse)
async def approve_project(
    project_id: str,
    req: ProjectApprovalRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    CRITICAL HUMAN APPROVAL CHECKPOINT.
    Allows reviewer to approve or reject the project build instructions and safety review.
    """
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id == project_id)
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    project.reviewer_approved = req.approved
    if req.notes is not None:
        project.reviewer_notes = req.notes

    await db.commit()
    await db.refresh(project)
    return project


@router.post("/{project_id}/save", response_model=ProjectCandidateResponse)
async def toggle_save_project(
    project_id: str,
    req: ProjectSaveRequest,
    db: AsyncSession = Depends(get_db),
):
    """Bookmarks or un-bookmarks a project into 'My Projects'."""
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id == project_id)
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    project.is_saved = req.is_saved
    await db.commit()
    await db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    query = select(ProjectCandidate).where(ProjectCandidate.id == project_id)
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")
    await db.delete(project)
    await db.commit()
    return None


@router.get("/{project_id}/report", response_model=ProjectReportResponse)
async def get_project_report(
    project_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Generates an extensive, publication-ready technical Markdown report for the project."""
    query = (
        select(ProjectCandidate)
        .options(selectinload(ProjectCandidate.compatibility_checks))
        .where(ProjectCandidate.id == project_id)
    )
    result = await db.execute(query)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{project_id}' not found")

    # Format Markdown Report
    lines = [
        f"# PartsPilot Project Report: {project.title}",
        f"**Target Microcontroller:** {project.target_board}  ",
        f"**Feasibility:** `{project.feasibility_category}` | **Ranking Score:** {project.ranking_score}/100  ",
        f"**Reviewer Approval:** `{'APPROVED' if project.reviewer_approved else 'PENDING / NOT APPROVED'}`  ",
        "",
        "## 1. Project Overview & Working Principle",
        project.description,
        "",
        f"**Working Principle:** {project.working_principle}",
        "",
        "## 2. Bill of Materials (Required Components)",
        "| Component | Quantity | Status | Notes |",
        "| :--- | :---: | :---: | :--- |",
    ]
    for c in project.required_components:
        name = c.get("name", "")
        qty = c.get("quantity", 1)
        notes = c.get("notes", "-")
        is_missing = any(m.get("name", "").lower() == name.lower() for m in (project.missing_components or []))
        status_badge = "MISSING" if is_missing else "IN INVENTORY"
        lines.append(f"| {name} | {qty} | `{status_badge}` | {notes} |")

    lines.extend([
        "",
        "## 3. Verified Hardware Connection & Wiring Table",
        "| Peripheral Component | Peripheral Pin | Board Pin | Wire Type | Electrical Safety Note |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])
    for w in (project.wiring_plan or []):
        lines.append(
            f"| {w.get('component')} | {w.get('component_pin')} | **{w.get('board_pin')}** | {w.get('wire_type', 'Jumper')} | {w.get('electrical_note', '-')} |"
        )

    lines.extend([
        "",
        "## 4. Hardware Compatibility & Electrical Safety Verification",
    ])
    for chk in (project.compatibility_checks or []):
        icon = "PASS" if chk.result == "PASS" else ("WARN" if chk.result == "WARNING" else "FAIL")
        lines.append(f"- `[{icon}]` **{chk.check_name}** ({chk.check_category}): {chk.explanation}")
        if chk.required_correction:
            lines.append(f"  *Correction:* {chk.required_correction}")

    if project.safety_warnings:
        lines.extend([
            "",
            "### Critical Electrical Precautions",
        ])
        for warn in project.safety_warnings:
            lines.append(f"> [!WARNING] {warn}")

    lines.extend([
        "",
        "## 5. Auto-Generated & Sandbox-Verified Firmware",
        f"**Build Status:** `{project.build_status}` (Repair iterations: {project.repair_attempts})",
        "```cpp",
        project.generated_code or "// No code generated",
        "```",
        "",
        "---",
        "*Generated by PartsPilot — Autonomous Hardware Project Discovery & Verification Platform.*",
    ])

    markdown_report = "\n".join(lines)

    return ProjectReportResponse(
        project_id=project.id,
        title=project.title,
        verdict=project.feasibility_category,
        feasibility_category=project.feasibility_category,
        reviewer_approved=project.reviewer_approved,
        summary=project.description,
        required_components=project.required_components,
        wiring_plan=project.wiring_plan or [],
        safety_warnings=project.safety_warnings or [],
        compatibility_checks=[CompatibilityCheckResponse.model_validate(c) for c in project.compatibility_checks],
        generated_code=project.generated_code,
        build_status=project.build_status,
        markdown_report=markdown_report,
    )
