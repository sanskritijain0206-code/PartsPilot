import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    JSON,
    Enum as SQLEnum,
)
from sqlalchemy.orm import relationship
from app.db.database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Review(Base):
    __tablename__ = "reviews"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    repo_url = Column(String(512), nullable=False, index=True)
    commit_sha = Column(String(64), nullable=True)
    status = Column(String(32), nullable=False, default="PENDING", index=True)
    
    # Classification & execution outcomes
    project_type = Column(String(64), nullable=True)  # python, node, platformio, arduino, hybrid
    build_status = Column(String(32), nullable=True, default="PENDING")
    test_status = Column(String(32), nullable=True, default="PENDING")
    verdict = Column(String(32), nullable=True)  # PASS, CONDITIONAL_PASS, FAIL
    verdict_summary = Column(Text, nullable=True)
    justification_report = Column(Text, nullable=True)
    
    # Raw AST/metadata extracted from repository
    raw_metadata = Column(JSON, nullable=True, default=dict)
    error_message = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    findings = relationship("Finding", back_populates="review", cascade="all, delete-orphan", lazy="selectin")
    logs = relationship("ExecutionLog", back_populates="review", cascade="all, delete-orphan", lazy="selectin")
    bom_records = relationship("BOMRecord", back_populates="review", cascade="all, delete-orphan", lazy="selectin")
    issue_drafts = relationship("GitHubIssueDraft", back_populates="review", cascade="all, delete-orphan", lazy="selectin")


class Finding(Base):
    __tablename__ = "findings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    review_id = Column(String(36), ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(64), nullable=False, index=True)  # BUILD, TEST, README_CLAIM, BOM_HARDWARE, DEPENDENCY, SECURITY
    classification = Column(String(32), nullable=False, default="SUGGESTED")  # VERIFIED, SUGGESTED
    severity = Column(String(32), nullable=False, default="MEDIUM")  # INFO, LOW, MEDIUM, HIGH, CRITICAL
    
    # Code references
    file_path = Column(String(512), nullable=True)
    line_number = Column(Integer, nullable=True)
    code_snippet = Column(Text, nullable=True)
    evidence = Column(Text, nullable=True)  # Ground-truth stdout/trace or AST snippet
    
    # Reviewer moderation (Human-in-the-loop)
    reviewer_status = Column(String(32), nullable=False, default="PENDING")  # PENDING, APPROVED, REJECTED, MODIFIED
    reviewer_notes = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    review = relationship("Review", back_populates="findings")


class ExecutionLog(Base):
    __tablename__ = "execution_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    review_id = Column(String(36), ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    
    stage = Column(String(64), nullable=False)  # CLONE, INSPECT, BUILD, TEST, BOM_PARSE
    exit_code = Column(Integer, nullable=True)
    stdout = Column(Text, nullable=False, default="")
    stderr = Column(Text, nullable=False, default="")
    duration_ms = Column(Integer, nullable=True)
    is_env_failure = Column(Boolean, nullable=False, default=False)
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    review = relationship("Review", back_populates="logs")


class BOMRecord(Base):
    __tablename__ = "bom_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    review_id = Column(String(36), ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    
    component_name = Column(String(256), nullable=False)
    part_number = Column(String(128), nullable=True)
    quantity = Column(Integer, nullable=True, default=1)
    designator = Column(String(64), nullable=True)  # U1, R1, D12, etc.
    
    detected_in_code = Column(Boolean, nullable=False, default=False)
    code_references = Column(JSON, nullable=True, default=list)  # Files, pin mappings, include directives
    discrepancy_type = Column(String(64), nullable=False, default="NONE")  # NONE, MISSING_IN_CODE, UNUSED, PIN_MISMATCH, LIB_MISMATCH
    details = Column(Text, nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    review = relationship("Review", back_populates="bom_records")


class GitHubIssueDraft(Base):
    __tablename__ = "github_issue_drafts"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    review_id = Column(String(36), ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    
    title = Column(String(256), nullable=False)
    body = Column(Text, nullable=False)
    labels = Column(JSON, nullable=True, default=list)
    published = Column(Boolean, nullable=False, default=False)
    github_issue_url = Column(String(512), nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)

    review = relationship("Review", back_populates="issue_drafts")


# ==============================================================================
# PARTSPILOT NEW PRODUCT MODELS: HARDWARE INVENTORY & PROJECT GENERATION
# ==============================================================================

class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    component_name = Column(String(256), nullable=False, index=True)
    category = Column(String(64), nullable=False, default="other", index=True)
    model = Column(String(128), nullable=True)
    quantity = Column(Integer, nullable=False, default=1)
    
    # Electrical specifications
    voltage_min = Column(Float, nullable=True)
    voltage_max = Column(Float, nullable=True)
    logic_voltage = Column(Float, nullable=True)
    current_draw_ma = Column(Float, nullable=True)
    requires_external_power = Column(Boolean, nullable=False, default=False)
    
    # Interfaces and pinout
    interfaces = Column(JSON, nullable=True, default=list)  # ["GPIO", "PWM", "I2C", "SPI", "UART", "ANALOG"]
    pin_count = Column(Integer, nullable=True)
    pin_definitions = Column(JSON, nullable=True, default=dict)
    
    # Datasheet and metadata
    datasheet_url = Column(String(512), nullable=True)
    notes = Column(Text, nullable=True)
    spec_status = Column(String(32), nullable=False, default="INFERRED")  # USER_PROVIDED, VERIFIED_DATASHEET, INFERRED, UNKNOWN
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class ProjectCandidate(Base):
    __tablename__ = "project_candidates"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(256), nullable=False, index=True)
    description = Column(Text, nullable=False)
    working_principle = Column(Text, nullable=False)
    target_board = Column(String(128), nullable=False, default="Arduino Uno R3")
    difficulty = Column(String(32), nullable=False, default="BEGINNER")  # BEGINNER, INTERMEDIATE, ADVANCED
    estimated_complexity = Column(String(32), nullable=False, default="LOW")  # LOW, MEDIUM, HIGH

    # Component requirements
    required_components = Column(JSON, nullable=False, default=list)
    available_components = Column(JSON, nullable=False, default=list)
    missing_components = Column(JSON, nullable=False, default=list)
    
    # One-Part-Away mode
    is_one_part_away = Column(Boolean, nullable=False, default=False, index=True)
    one_part_away_details = Column(JSON, nullable=True, default=dict)

    # Technical ranking and feasibility
    feasibility_category = Column(String(32), nullable=False, default="CONDITIONALLY_FEASIBLE", index=True)  # VERIFIED_FEASIBLE, CONDITIONALLY_FEASIBLE, NOT_FEASIBLE
    ranking_score = Column(Float, nullable=False, default=0.0)
    ranking_reasons = Column(JSON, nullable=True, default=list)

    # Hardware connection & wiring plan
    wiring_plan = Column(JSON, nullable=True, default=list)  # [{"component": ..., "component_pin": ..., "board_pin": ..., "electrical_note": ...}]
    safety_warnings = Column(JSON, nullable=True, default=list)

    # Firmware code and compilation
    generated_code = Column(Text, nullable=True)
    required_libraries = Column(JSON, nullable=True, default=list)
    build_status = Column(String(32), nullable=False, default="PENDING")  # PENDING, SUCCESS, FAILED, SKIPPED
    build_stdout = Column(Text, nullable=True)
    build_stderr = Column(Text, nullable=True)
    repair_attempts = Column(Integer, nullable=False, default=0)
    repair_history = Column(JSON, nullable=True, default=list)

    # Human-in-the-loop review and save state
    reviewer_approved = Column(Boolean, nullable=False, default=False, index=True)
    reviewer_notes = Column(Text, nullable=True)
    is_saved = Column(Boolean, nullable=False, default=False, index=True)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    compatibility_checks = relationship("CompatibilityCheckRecord", back_populates="project", cascade="all, delete-orphan", lazy="selectin")
    logs = relationship("ProjectExecutionLog", back_populates="project", cascade="all, delete-orphan", lazy="selectin")


class CompatibilityCheckRecord(Base):
    __tablename__ = "compatibility_checks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("project_candidates.id", ondelete="CASCADE"), nullable=False, index=True)

    check_category = Column(String(64), nullable=False)  # PIN, VOLTAGE, CURRENT_POWER, INTERFACE, QUANTITY, WIRING
    check_name = Column(String(256), nullable=False)
    result = Column(String(32), nullable=False)  # PASS, FAIL, WARNING, UNKNOWN
    evidence = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False)
    severity = Column(String(32), nullable=False, default="INFO")  # INFO, LOW, MEDIUM, HIGH, CRITICAL
    required_correction = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    project = relationship("ProjectCandidate", back_populates="compatibility_checks")


class ProjectExecutionLog(Base):
    __tablename__ = "project_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    project_id = Column(String(36), ForeignKey("project_candidates.id", ondelete="CASCADE"), nullable=False, index=True)

    stage = Column(String(64), nullable=False)  # UNDERSTAND, RESEARCH, GENERATE, COMPATIBILITY, CODEGEN, COMPILE, REPAIR
    attempt = Column(Integer, nullable=False, default=1)
    exit_code = Column(Integer, nullable=True)
    stdout = Column(Text, nullable=False, default="")
    stderr = Column(Text, nullable=False, default="")
    duration_ms = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    project = relationship("ProjectCandidate", back_populates="logs")
