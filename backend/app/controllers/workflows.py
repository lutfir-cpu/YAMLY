"""HTTP controllers for workflow composition."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.models.schemas import WorkflowRequest
from app.services.workflows.service import (
    WorkflowServiceError,
    install_workflow as install,
    preview_workflow as preview,
)


router = APIRouter(prefix="/api/repos/{repo_id}/workflow", tags=["workflows"])


@router.post("/preview")
def preview_workflow(
    repo_id: int,
    payload: WorkflowRequest,
    db: Session = Depends(get_db),
):
    try:
        return preview(db, repo_id, payload)
    except WorkflowServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.put("/install")
def install_workflow(
    repo_id: int,
    payload: WorkflowRequest,
    db: Session = Depends(get_db),
):
    try:
        return install(db, repo_id, payload)
    except WorkflowServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
