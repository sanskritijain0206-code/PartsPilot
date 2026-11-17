import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy import (
    Column,
    String,
    Text,
    Integer,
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
