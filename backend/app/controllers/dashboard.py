"""
Dashboard API
=============
Aggregated statistics for the frontend dashboard.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.database import get_db
from app.models import Finding, Repository, ScanRun

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)):
    """
    Return aggregated counts for the dashboard overview:
      - Total repos, scans, findings
      - Findings grouped by severity
      - Findings grouped by status
      - Recent scans
    """
    total_repos = db.query(func.count(Repository.id)).scalar() or 0
    total_scans = db.query(func.count(ScanRun.id)).scalar() or 0
    total_findings = db.query(func.count(Finding.id)).scalar() or 0

    # Severity breakdown
    severity_rows = (
        db.query(Finding.severity, func.count(Finding.id))
        .group_by(Finding.severity)
        .all()
    )
    severity_counts = {row[0]: row[1] for row in severity_rows}

    # Status breakdown
    status_rows = (
        db.query(Finding.status, func.count(Finding.id))
        .group_by(Finding.status)
        .all()
    )
    status_counts = {row[0]: row[1] for row in status_rows}

    # Recent scans (last 10)
    recent_scans = (
        db.query(ScanRun)
        .order_by(ScanRun.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "totals": {
            "repositories": total_repos,
            "scans": total_scans,
            "findings": total_findings,
        },
        "severity_breakdown": {
            "CRITICAL": severity_counts.get("CRITICAL", 0),
            "HIGH": severity_counts.get("HIGH", 0),
            "MEDIUM": severity_counts.get("MEDIUM", 0),
            "LOW": severity_counts.get("LOW", 0),
        },
        "status_breakdown": {
            "PENDING": status_counts.get("PENDING", 0),
            "EXPLOIT_CONFIRMED": status_counts.get("EXPLOIT_CONFIRMED", 0),
            "PATCHED": status_counts.get("PATCHED", 0),
            "FALSE_POSITIVE": status_counts.get("FALSE_POSITIVE", 0),
        },
        "recent_scans": [
            {
                "id": s.id,
                "repository_id": s.repository_id,
                "scanner_name": s.scanner_name,
                "status": s.status,
                "findings_count": s.findings_count,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in recent_scans
        ],
    }
