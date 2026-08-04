"""
Repositories API
================
CRUD endpoints for managing connected Git repositories.
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.models import Repository, ScanRun
from app.models.schemas import (
    PullRequestResponse,
    RepoCreate,
    RepoPollingRequest,
    RepoResponse,
    SelectedContextRequest,
)
from app.services.repositories import (
    RepositoryServiceError,
    fetch_pull,
    list_open_pulls,
    validate_repository,
)

router = APIRouter(prefix="/api/repos", tags=["repositories"])


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/", response_model=RepoResponse, status_code=201)
def create_repository(payload: RepoCreate, db: Session = Depends(get_db)):
    """Validate and register a GitHub repository."""
    try:
        metadata = validate_repository(payload.github_url)
    except RepositoryServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    github_repository_id = metadata.get("id")
    canonical_url = metadata.get("html_url")
    default_branch = metadata.get("default_branch")
    canonical_name = metadata.get("name")
    if not all((github_repository_id, canonical_url, default_branch, canonical_name)):
        raise HTTPException(status_code=502, detail="GitHub returned incomplete repository metadata")

    existing = (
        db.query(Repository)
        .filter(
            (Repository.github_repository_id == github_repository_id)
            | (Repository.github_url == canonical_url)
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Repository already registered")

    repo = Repository(
        name=canonical_name,
        github_url=canonical_url,
        github_repository_id=github_repository_id,
        default_branch=default_branch,
        validated_at=datetime.utcnow(),
        polling_enabled=True,
        description=payload.description or "",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    return _repo_to_response(repo)


@router.get("/", response_model=list[RepoResponse])
def list_repositories(db: Session = Depends(get_db)):
    """List all registered repositories."""
    repos = db.query(Repository).order_by(Repository.created_at.desc()).all()
    return [_repo_to_response(r) for r in repos]


@router.get("/{repo_id}", response_model=RepoResponse)
def get_repository(repo_id: int, db: Session = Depends(get_db)):
    """Fetch a single repository by ID."""
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return _repo_to_response(repo)


@router.get("/{repo_id}/pulls", response_model=list[PullRequestResponse])
def list_open_pull_requests(repo_id: int, db: Session = Depends(get_db)):
    """List open GitHub pull requests for a registered repository."""
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    try:
        pulls = list_open_pulls(repo.github_url)
    except RepositoryServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return [_pull_to_response(item) for item in pulls]


@router.patch("/{repo_id}/selected-context", response_model=RepoResponse)
def update_selected_context(
    repo_id: int,
    payload: SelectedContextRequest,
    db: Session = Depends(get_db),
):
    """Persist the PR context the user last selected in the UI."""
    if payload.pull_number < 1:
        raise HTTPException(status_code=422, detail="pull_number must be positive")

    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    try:
        pull = fetch_pull(repo.github_url, payload.pull_number)
    except RepositoryServiceError:
        pull = None
    if pull:
        _set_repo_pull_context(
            repo,
            pull["number"],
            pull.get("title") or f"Pull request #{pull['number']}",
            pull.get("head", {}).get("ref") or "unknown",
            pull.get("base", {}).get("ref") or "unknown",
        )
    else:
        scan = (
            db.query(ScanRun)
            .filter(ScanRun.repository_id == repo.id, ScanRun.pull_number == payload.pull_number)
            .order_by(ScanRun.created_at.desc())
            .first()
        )
        if not scan:
            raise HTTPException(status_code=404, detail="Pull request context not found")
        _set_repo_pull_context(
            repo,
            scan.pull_number,
            scan.pull_title,
            scan.source_branch,
            scan.target_branch,
        )

    db.commit()
    db.refresh(repo)
    return _repo_to_response(repo)


@router.patch("/{repo_id}/polling", response_model=RepoResponse)
def update_repository_polling(
    repo_id: int,
    payload: RepoPollingRequest,
    db: Session = Depends(get_db),
):
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    repo.polling_enabled = payload.enabled
    db.commit()
    db.refresh(repo)
    return _repo_to_response(repo)


@router.delete("/{repo_id}", status_code=204)
def delete_repository(repo_id: int, db: Session = Depends(get_db)):
    """Delete a repository and all associated data (cascading)."""
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    db.delete(repo)
    db.commit()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _repo_to_response(repo: Repository) -> RepoResponse:
    scan_count = len(repo.scan_runs)
    finding_count = sum(len(sr.findings) for sr in repo.scan_runs)
    severity_breakdown = _severity_breakdown(repo)
    latest_review = _latest_selected_pr_review(repo)
    return RepoResponse(
        id=repo.id,
        name=repo.name,
        github_url=repo.github_url,
        default_branch=repo.default_branch,
        last_selected_pull_number=repo.last_selected_pull_number,
        last_selected_pull_title=repo.last_selected_pull_title,
        last_selected_source_branch=repo.last_selected_source_branch,
        last_selected_target_branch=repo.last_selected_target_branch,
        workflow_configured=bool(repo.configured_workflow_scanners),
        workflow_tools=_workflow_tools(repo),
        polling_enabled=repo.polling_enabled,
        description=repo.description or "",
        scan_count=scan_count,
        finding_count=finding_count,
        last_scan_ingested_at=_last_scan_ingested_at(repo),
        severity_breakdown=severity_breakdown,
        latest_pr_review_summary=latest_review.summary if latest_review else None,
        latest_pr_review_security_finding=latest_review.security_finding if latest_review else None,
        latest_pr_review_feedback=latest_review.raw_feedback if latest_review else None,
        latest_pr_review_stale=_pr_review_is_stale(repo, latest_review),
    )


def _pull_to_response(item: dict) -> PullRequestResponse:
    return PullRequestResponse(
        number=int(item["number"]),
        title=item.get("title") or f"Pull request #{item['number']}",
        source_branch=item.get("head", {}).get("ref") or "unknown",
        target_branch=item.get("base", {}).get("ref") or "unknown",
        head_sha=item.get("head", {}).get("sha") or "",
        updated_at=item["updated_at"],
    )


def _set_repo_pull_context(
    repo: Repository,
    pull_number: int,
    title: Optional[str],
    source_branch: Optional[str],
    target_branch: Optional[str],
):
    repo.last_selected_pull_number = pull_number
    repo.last_selected_pull_title = title or f"Pull request #{pull_number}"
    repo.last_selected_source_branch = source_branch or "unknown"
    repo.last_selected_target_branch = target_branch or "unknown"


def _severity_breakdown(repo: Repository) -> dict[str, int]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for scan in _latest_selected_scans(repo):
        for finding in scan.findings:
            key = str(finding.severity).lower()
            if key in counts:
                counts[key] += 1
    return {
        **counts,
        "medium_low": counts["medium"] + counts["low"],
        "total": sum(counts.values()),
    }


def _latest_selected_pr_review(repo: Repository):
    if not repo.last_selected_pull_number:
        return None
    reviews = [
        review for review in repo.pr_reviews
        if review.pull_number == repo.last_selected_pull_number
    ]
    return max(reviews, key=lambda review: review.updated_at) if reviews else None


def _pr_review_is_stale(repo: Repository, review) -> bool:
    if not review:
        return False
    scans = _latest_selected_scans(repo)
    if not scans:
        return False
    latest = max(scans, key=lambda scan: (scan.created_at or datetime.min, scan.id or 0))
    if latest.workflow_run_id is not None and review.reviewed_workflow_run_id is not None:
        return (
            latest.workflow_run_id != review.reviewed_workflow_run_id
            or latest.workflow_run_attempt != review.reviewed_workflow_run_attempt
        )
    return bool(latest.created_at and review.updated_at and latest.created_at > review.updated_at)


def _last_scan_ingested_at(repo: Repository) -> Optional[datetime]:
    scans = _latest_selected_scans(repo)
    return max((scan.created_at for scan in scans if scan.created_at), default=None)


def _latest_selected_scans(repo: Repository) -> list[ScanRun]:
    scans = [
        scan for scan in repo.scan_runs
        if not repo.last_selected_pull_number or scan.pull_number == repo.last_selected_pull_number
    ]
    if not scans:
        return []
    latest = max(scans, key=lambda scan: (scan.created_at or datetime.min, scan.id or 0))
    if latest.workflow_run_id is not None:
        return [
            scan for scan in scans
            if scan.workflow_run_id == latest.workflow_run_id
            and scan.workflow_run_attempt == latest.workflow_run_attempt
        ]
    if latest.head_sha:
        return [scan for scan in scans if scan.head_sha == latest.head_sha]
    return scans


def _workflow_tools(repo: Repository) -> list[str]:
    return [
        value for value in (repo.configured_workflow_scanners or "").split(",")
        if value
    ]

