"""
YAMLY Database Models
=====================
SQLAlchemy ORM models mapping to the schema defined in architecture.md.

Tables:
  - repositories:     Connected Git repositories
  - scan_runs:        Scanner execution events
  - findings:         Normalised vulnerability entries
  - recommendations:  LLM-generated summaries and verdicts
  - attack_attempts:  Red Agent exploit audit logs
  - patch_attempts:   Blue Agent patch audit logs
"""

import datetime
import os
from pathlib import Path

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    Boolean,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker


# ---------------------------------------------------------------------------
# Enable SQLite foreign keys on every connection
# ---------------------------------------------------------------------------

@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------

class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# Enums (stored as uppercase strings)
# ---------------------------------------------------------------------------

SEVERITY_ENUM = Enum(
    "LOW", "MEDIUM", "HIGH", "CRITICAL",
    name="severity_enum",
    create_constraint=True,
)

FINDING_STATUS_ENUM = Enum(
    "PENDING", "EXPLOIT_CONFIRMED", "PATCHED", "FALSE_POSITIVE",
    name="finding_status_enum",
    create_constraint=True,
)

VERDICT_ENUM = Enum(
    "safe", "exploitable", "success", "failed",
    name="verdict_enum",
    create_constraint=True,
)

CONFIDENCE_ENUM = Enum(
    "LOW", "MEDIUM", "HIGH",
    name="confidence_enum",
    create_constraint=True,
)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Repository(Base):
    __tablename__ = "repositories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    github_url = Column(String(512), nullable=False, unique=True)
    github_repository_id = Column(Integer, nullable=True, unique=True)
    default_branch = Column(String(255), nullable=True)
    validated_at = Column(DateTime, nullable=True)
    last_selected_pull_number = Column(Integer, nullable=True)
    last_selected_pull_title = Column(String(512), nullable=True)
    last_selected_source_branch = Column(String(255), nullable=True)
    last_selected_target_branch = Column(String(255), nullable=True)
    configured_workflow_scanners = Column(String(255), nullable=True)
    workflow_configured_at = Column(DateTime, nullable=True)
    polling_enabled = Column(Boolean, nullable=False, default=True)
    description = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # relationships
    scan_runs = relationship("ScanRun", back_populates="repository", cascade="all, delete-orphan")
    pr_reviews = relationship("PRReview", back_populates="repository", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Repository id={self.id} name={self.name!r}>"


class ScanRun(Base):
    __tablename__ = "scan_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    repository_id = Column(Integer, ForeignKey("repositories.id"), nullable=False)
    scanner_name = Column(String(64), nullable=False)   # zap, semgrep, trivy, gitleaks
    raw_report_path = Column(String(512), default="")
    status = Column(String(32), default="processing")   # processing, completed, failed
    findings_count = Column(Integer, default=0)
    pull_number = Column(Integer, nullable=True)
    pull_title = Column(String(512), nullable=True)
    source_branch = Column(String(255), nullable=True)
    target_branch = Column(String(255), nullable=True)
    head_sha = Column(String(64), nullable=True)
    workflow_run_id = Column(Integer, nullable=True)
    workflow_run_attempt = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # relationships
    repository = relationship("Repository", back_populates="scan_runs")
    findings = relationship("Finding", back_populates="scan_run", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ScanRun id={self.id} scanner={self.scanner_name!r}>"


class Finding(Base):
    __tablename__ = "findings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scan_run_id = Column(Integer, ForeignKey("scan_runs.id"), nullable=False)
    tool = Column(String(64), nullable=False)
    severity = Column(SEVERITY_ENUM, nullable=False)
    confidence = Column(CONFIDENCE_ENUM, default="MEDIUM")

    # SAST fields
    file_path = Column(String(512), nullable=True)
    line = Column(Integer, nullable=True)

    # DAST fields
    url_path = Column(String(512), nullable=True)
    parameter = Column(String(128), nullable=True)
    method = Column(String(16), nullable=True)
    attack = Column(Text, nullable=True)

    # Common
    cwe = Column(String(32), nullable=True)
    description = Column(Text, nullable=False)
    evidence = Column(Text, nullable=True)
    solution = Column(Text, nullable=True)
    status = Column(FINDING_STATUS_ENUM, default="PENDING")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # relationships
    scan_run = relationship("ScanRun", back_populates="findings")
    recommendations = relationship("Recommendation", back_populates="finding", cascade="all, delete-orphan")
    attack_attempts = relationship("AttackAttempt", back_populates="finding", cascade="all, delete-orphan")
    patch_attempts = relationship("PatchAttempt", back_populates="finding", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Finding id={self.id} cwe={self.cwe} severity={self.severity}>"


class Recommendation(Base):
    __tablename__ = "recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    finding_id = Column(Integer, ForeignKey("findings.id"), nullable=False)
    source_agent = Column(String(32), nullable=False)   # red, blue, core_llm
    verdict = Column(VERDICT_ENUM, nullable=True)
    verdict_message = Column(Text, default="")
    priority = Column(String(16), default="medium")     # high, medium, low
    fix_steps = Column(Text, default="")
    status = Column(String(16), default="open")         # open, closed
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # relationships
    finding = relationship("Finding", back_populates="recommendations")

    def __repr__(self):
        return f"<Recommendation id={self.id} verdict={self.verdict}>"


class PRReview(Base):
    __tablename__ = "pr_reviews"
    __table_args__ = (
        UniqueConstraint("repository_id", "pull_number", name="uq_pr_reviews_repository_pull"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    repository_id = Column(Integer, ForeignKey("repositories.id"), nullable=False)
    pull_number = Column(Integer, nullable=False)
    summary = Column(Text, default="")
    security_finding = Column(Text, default="")
    raw_feedback = Column(Text, default="")
    reviewed_workflow_run_id = Column(Integer, nullable=True)
    reviewed_workflow_run_attempt = Column(Integer, nullable=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)

    repository = relationship("Repository", back_populates="pr_reviews")

    def __repr__(self):
        return f"<PRReview repo={self.repository_id} pull={self.pull_number}>"


class PollingSettings(Base):
    __tablename__ = "polling_settings"

    id = Column(Integer, primary_key=True, default=1)
    enabled = Column(Boolean, nullable=False, default=True)
    interval_seconds = Column(Integer, nullable=False, default=120)
    last_checked_at = Column(DateTime, nullable=True)


class AttackAttempt(Base):
    __tablename__ = "attack_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    finding_id = Column(Integer, ForeignKey("findings.id"), nullable=False)
    try_number = Column(Integer, nullable=False, default=1)
    max_tries = Column(Integer, nullable=False, default=3)
    payload = Column(Text, default="")
    stdout = Column(Text, default="")
    stderr = Column(Text, default="")
    exit_code = Column(Integer, nullable=True)
    is_exploitable = Column(Boolean, default=False)
    outcome = Column(String(32), default="pending")     # exploited, failed, pending
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # relationships
    finding = relationship("Finding", back_populates="attack_attempts")

    def __repr__(self):
        return f"<AttackAttempt id={self.id} outcome={self.outcome}>"


class PatchAttempt(Base):
    __tablename__ = "patch_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    finding_id = Column(Integer, ForeignKey("findings.id"), nullable=False)
    try_number = Column(Integer, nullable=False, default=1)
    max_tries = Column(Integer, nullable=False, default=3)
    proposed_patch = Column(Text, default="")
    syntax_valid = Column(Boolean, default=False)
    verification_result = Column(String(32), default="pending")  # verified, not_verified, pending
    escalated_to_human = Column(Boolean, default=False)
    log_output = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    # relationships
    finding = relationship("Finding", back_populates="patch_attempts")

    def __repr__(self):
        return f"<PatchAttempt id={self.id} result={self.verification_result}>"


# ---------------------------------------------------------------------------
# Engine and sessions
# ---------------------------------------------------------------------------

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_DATA_DIR = _BACKEND_DIR / "data"
_DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{_DATA_DIR / 'yamly.db'}")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create the complete application schema."""
    Base.metadata.create_all(bind=engine)


def get_db():
    """Yield one SQLAlchemy session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
