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


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    email = Column(String(320), nullable=False, unique=True, index=True)
    full_name = Column(String(128), nullable=False, default="")
    hashed_password = Column(String(255), nullable=False)
    # Reviewer rubric: free-text standards the agent applies to every review
    rubric = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    reviews = relationship("Review", back_populates="owner", cascade="all, delete-orphan")
    api_keys = relationship("ApiKey", back_populates="user", cascade="all, delete-orphan")


class ApiKey(Base):
    """Long-lived keys for automation tools such as n8n. Only a SHA-256 hash is stored."""

    __tablename__ = "api_keys"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    prefix = Column(String(16), nullable=False)  # first characters, shown in the UI to recognise the key
    key_hash = Column(String(64), nullable=False, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="api_keys")


class RevokedToken(Base):
    """JWT IDs that were signed out before they expired."""

    __tablename__ = "revoked_tokens"

    jti = Column(String(64), primary_key=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class Review(Base):
    __tablename__ = "reviews"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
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
    rubric = Column(Text, nullable=True)  # Rubric snapshot used for this review
    current_step = Column(String(64), nullable=True)  # Agent node currently running
    # Who submitted the project (filled when a submission comes in through n8n or the API)
    submitter_name = Column(String(128), nullable=True)
    submitter_email = Column(String(320), nullable=True)
    source = Column(String(32), nullable=False, default="web")  # web | n8n | api
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    owner = relationship("User", back_populates="reviews")
    events = relationship(
        "AgentEvent",
        back_populates="review",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="AgentEvent.sequence",
    )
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
    # Reviewer memory: note about how the reviewer handled similar findings before
    memory_hint = Column(Text, nullable=True)
    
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
    finding_id = Column(String(36), ForeignKey("findings.id", ondelete="CASCADE"), nullable=True, index=True)
    # ISSUE (one per finding) or NOTE (the overall review note)
    kind = Column(String(16), nullable=False, default="ISSUE")

    title = Column(String(256), nullable=False)
    body = Column(Text, nullable=False)
    labels = Column(JSON, nullable=True, default=list)
    published = Column(Boolean, nullable=False, default=False)
    github_issue_url = Column(String(512), nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    published_at = Column(DateTime(timezone=True), nullable=True)

    review = relationship("Review", back_populates="issue_drafts")


class AgentEvent(Base):
    """Timeline of what the agent did during a review (shown live in the UI)."""

    __tablename__ = "agent_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    review_id = Column(String(36), ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence = Column(Integer, nullable=False, default=0)
    step = Column(String(64), nullable=False)  # CLONE, INVENTORY, PLAN, CLAIMS, BUILD, TEST, VERIFY, BOM, DRAFT
    level = Column(String(16), nullable=False, default="INFO")  # INFO, SUCCESS, WARNING, ERROR
    message = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    review = relationship("Review", back_populates="events")
