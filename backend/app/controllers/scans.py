"""HTTP controllers for scan ingestion, runs, and polling."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.models import ScanRun
from app.models.database import get_db
from app.models.schemas import (
    IngestRequest,
    IngestResponse,
    PollingCheckResponse,
    PollingSettingsResponse,
    PollingSettingsUpdate,
    ScanRunResponse,
)
from app.services.scanning.service import (
    ScanServiceError,
    get_polling_settings as read_polling_settings,
    ingest_scan as ingest,
    poll_scan_artifacts as poll,
    update_polling_settings as update_settings,
)


router = APIRouter(prefix="/api/repos/{repo_id}/scans", tags=["scans"])
polling_router = APIRouter(prefix="/api/scan-polling", tags=["scan-polling"])


@router.post("/ingest", response_model=IngestResponse)
def ingest_scan(
    repo_id: int,
    payload: IngestRequest,
    db: Session = Depends(get_db),
):
    try:
        return ingest(db, repo_id, payload.pull_number)
    except ScanServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@polling_router.get("/settings", response_model=PollingSettingsResponse)
def get_polling_settings(db: Session = Depends(get_db)):
    return read_polling_settings(db)


@polling_router.patch("/settings", response_model=PollingSettingsResponse)
def update_polling_settings(
    payload: PollingSettingsUpdate,
    db: Session = Depends(get_db),
):
    return update_settings(db, payload)


@polling_router.post("/check", response_model=PollingCheckResponse)
def poll_scan_artifacts(
    db: Session = Depends(get_db),
):
    try:
        return poll(db)
    except ScanServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.get("/", response_model=list[ScanRunResponse])
def list_scans(
    repo_id: int,
    pull_number: int | None = Query(None, gt=0),
    db: Session = Depends(get_db),
):
    query = db.query(ScanRun).filter(ScanRun.repository_id == repo_id)
    if pull_number is not None:
        query = query.filter(ScanRun.pull_number == pull_number)
    return query.order_by(ScanRun.created_at.desc()).all()


@router.get("/{scan_id}", response_model=ScanRunResponse)
def get_scan(repo_id: int, scan_id: int, db: Session = Depends(get_db)):
    scan = (
        db.query(ScanRun)
        .filter(
            ScanRun.id == scan_id,
            ScanRun.repository_id == repo_id,
        )
        .first()
    )
    if not scan:
        raise HTTPException(status_code=404, detail="Scan run not found")
    return scan
