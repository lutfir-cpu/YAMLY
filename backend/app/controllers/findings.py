"""
Findings API
============
Query and manage normalised vulnerability findings.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.models import AttackAttempt, Finding, PatchAttempt, ScanRun
from app.models.schemas import (
    AttackAttemptResponse,
    FindingResponse,
    FindingsPageResponse,
    PatchAttemptResponse,
)

router = APIRouter(prefix="/api/findings", tags=["findings"])


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get("/", response_model=FindingsPageResponse)
def list_findings(
    repo_id: Optional[int] = Query(None, description="Filter by repository ID"),
    scan_run_id: Optional[int] = Query(None, description="Filter by scan run ID"),
    pull_number: Optional[int] = Query(None, gt=0, description="Filter by pull request number"),
    severity: Optional[str] = Query(None, description="Filter by severity: LOW, MEDIUM, HIGH, CRITICAL"),
    status: Optional[str] = Query(None, description="Filter by status: PENDING, EXPLOIT_CONFIRMED, PATCHED, FALSE_POSITIVE"),
    tool: Optional[str] = Query(None, description="Filter by scanner tool"),
    cwe: Optional[str] = Query(None, description="Filter by CWE identifier"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    keyword: Optional[str] = Query(None, description="Search finding content excluding tool, severity, and status"),
    db: Session = Depends(get_db),
    latest_only: bool = Query(False, description="Limit repository findings to the latest workflow run"),
):
    """List a page of findings with full-context summary metadata."""
    base_query = db.query(Finding)

    if repo_id is not None or pull_number is not None:
        base_query = base_query.join(ScanRun)
    if repo_id is not None:
        base_query = base_query.filter(ScanRun.repository_id == repo_id)
    if pull_number is not None:
        base_query = base_query.filter(ScanRun.pull_number == pull_number)
    if scan_run_id is not None:
        base_query = base_query.filter(Finding.scan_run_id == scan_run_id)
    elif latest_only:
        if repo_id is None:
            raise HTTPException(status_code=400, detail="repo_id is required when latest_only is true")
        latest_scan_query = db.query(ScanRun).filter(ScanRun.repository_id == repo_id)
        if pull_number is not None:
            latest_scan_query = latest_scan_query.filter(ScanRun.pull_number == pull_number)
        latest_scan = latest_scan_query.order_by(
            ScanRun.created_at.desc(), ScanRun.id.desc()
        ).first()
        if latest_scan and latest_scan.workflow_run_id is not None:
            base_query = base_query.filter(
                ScanRun.workflow_run_id == latest_scan.workflow_run_id,
                ScanRun.workflow_run_attempt == latest_scan.workflow_run_attempt,
            )
        elif latest_scan and latest_scan.head_sha:
            base_query = base_query.filter(ScanRun.head_sha == latest_scan.head_sha)

    available_tools = [
        row[0] for row in base_query.with_entities(Finding.tool).distinct().order_by(Finding.tool).all()
    ]
    severity_breakdown = {key: 0 for key in ("critical", "high", "medium", "low")}
    for severity_value, count in (
        base_query.with_entities(Finding.severity, func.count(Finding.id))
        .group_by(Finding.severity)
        .all()
    ):
        key = str(severity_value).lower()
        if key in severity_breakdown:
            severity_breakdown[key] = count

    query = base_query
    if severity:
        query = query.filter(Finding.severity == severity.upper())
    if status:
        query = query.filter(Finding.status == status.upper())
    if tool:
        query = query.filter(Finding.tool == tool.lower())
    if cwe:
        query = query.filter(Finding.cwe == cwe)
    if keyword and keyword.strip():
        escaped = keyword.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        query = query.filter(or_(
            Finding.confidence.ilike(pattern, escape="\\"),
            Finding.file_path.ilike(pattern, escape="\\"),
            cast(Finding.line, String).ilike(pattern, escape="\\"),
            Finding.url_path.ilike(pattern, escape="\\"),
            Finding.parameter.ilike(pattern, escape="\\"),
            Finding.method.ilike(pattern, escape="\\"),
            Finding.attack.ilike(pattern, escape="\\"),
            Finding.cwe.ilike(pattern, escape="\\"),
            Finding.description.ilike(pattern, escape="\\"),
            Finding.evidence.ilike(pattern, escape="\\"),
            Finding.solution.ilike(pattern, escape="\\"),
        ))

    total = query.count()
    findings = (
        query
        .order_by(Finding.created_at.desc(), Finding.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return FindingsPageResponse(
        items=[_finding_to_response(f) for f in findings],
        total=total,
        limit=limit,
        offset=offset,
        has_more=offset + len(findings) < total,
        available_tools=available_tools,
        severity_breakdown=severity_breakdown,
    )


@router.get("/{finding_id}", response_model=FindingResponse)
def get_finding(finding_id: int, db: Session = Depends(get_db)):
    """Get a single finding by ID."""
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")
    return _finding_to_response(finding)


@router.patch("/{finding_id}/status")
def update_finding_status(finding_id: int, status: str, db: Session = Depends(get_db)):
    """Update the status of a finding (e.g., mark as FALSE_POSITIVE)."""
    valid = {"PENDING", "EXPLOIT_CONFIRMED", "PATCHED", "FALSE_POSITIVE"}
    if status.upper() not in valid:
        raise HTTPException(status_code=400, detail=f"Invalid status. Valid: {valid}")

    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=404, detail="Finding not found")

    finding.status = status.upper()
    db.commit()
    return {"message": f"Finding {finding_id} status updated to {status.upper()}"}


@router.get("/{finding_id}/attacks", response_model=list[AttackAttemptResponse])
def list_attack_attempts(finding_id: int, db: Session = Depends(get_db)):
    """List all Red Agent attack attempts for a finding."""
    attempts = (
        db.query(AttackAttempt)
        .filter(AttackAttempt.finding_id == finding_id)
        .order_by(AttackAttempt.try_number)
        .all()
    )
    return attempts


@router.get("/{finding_id}/patches", response_model=list[PatchAttemptResponse])
def list_patch_attempts(finding_id: int, db: Session = Depends(get_db)):
    """List all Blue Agent patch attempts for a finding."""
    attempts = (
        db.query(PatchAttempt)
        .filter(PatchAttempt.finding_id == finding_id)
        .order_by(PatchAttempt.try_number)
        .all()
    )
    return attempts


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _finding_to_response(f: Finding) -> FindingResponse:
    return FindingResponse(
        id=f.id,
        scan_run_id=f.scan_run_id,
        tool=f.tool,
        severity=f.severity,
        confidence=f.confidence or "MEDIUM",
        file_path=f.file_path,
        line=f.line,
        url_path=f.url_path,
        parameter=f.parameter,
        method=f.method,
        attack=f.attack,
        cwe=f.cwe,
        description=f.description,
        evidence=f.evidence,
        solution=f.solution,
        status=f.status,
        created_at=f.created_at,
        attack_attempts_count=len(f.attack_attempts),
        patch_attempts_count=len(f.patch_attempts),
    )
