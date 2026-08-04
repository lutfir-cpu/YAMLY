"""Workflow generation and GitHub installation."""

import base64
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Repository
from app.models.schemas import WorkflowRequest
from app.services.github import (
    GitHubClient,
    GitHubError,
    get_github_token,
    parse_github_repo_url,
)
from app.services.workflows.generator import WorkflowGenerator


WORKFLOW_PATH = ".github/workflows/yamly-security.yml"


class WorkflowServiceError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def preview_workflow(db: Session, repo_id: int, payload: WorkflowRequest) -> dict:
    _repository(db, repo_id)
    return {"path": WORKFLOW_PATH, "workflow": _render(payload)}


def install_workflow(db: Session, repo_id: int, payload: WorkflowRequest) -> dict:
    repository = _repository(db, repo_id)
    token = get_github_token()
    if not token:
        raise WorkflowServiceError("GitHub connection is required", 428)

    try:
        owner, name = parse_github_repo_url(repository.github_url)
        github = GitHubClient(token)
        branch = github.repository(owner, name).get("default_branch")
        if not branch:
            raise WorkflowServiceError("GitHub did not return a default branch")

        content = _render(payload)
        sha, encoded = github.get_repository_file(
            owner,
            name,
            WORKFLOW_PATH,
            branch,
        )
        if encoded is not None:
            try:
                existing = base64.b64decode(encoded).decode()
            except (ValueError, UnicodeDecodeError) as exc:
                raise WorkflowServiceError(
                    "GitHub returned invalid workflow content"
                ) from exc
            if existing == content:
                _store_workflow_config(repository, payload, db)
                return {
                    "status": "unchanged",
                    "path": WORKFLOW_PATH,
                    "branch": branch,
                }

        result = github.put_repository_file(
            owner,
            name,
            WORKFLOW_PATH,
            branch,
            "Configure YAMLY security scanning",
            base64.b64encode(content.encode()).decode(),
            sha,
        )
    except GitHubError as exc:
        raise WorkflowServiceError(str(exc), exc.status_code) from exc
    except ValueError as exc:
        raise WorkflowServiceError(str(exc), 400) from exc

    _store_workflow_config(repository, payload, db)
    return {
        "status": "updated" if sha else "created",
        "path": WORKFLOW_PATH,
        "branch": branch,
        "commit_sha": result.get("commit", {}).get("sha"),
    }


def _repository(db: Session, repo_id: int) -> Repository:
    repository = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repository:
        raise WorkflowServiceError("Repository not found", 404)
    return repository


def _render(payload: WorkflowRequest) -> str:
    return WorkflowGenerator().generate(
        list(payload.scanners),
        str(payload.zap_target_url) if payload.zap_target_url else None,
    )


def _store_workflow_config(
    repository: Repository,
    payload: WorkflowRequest,
    db: Session,
) -> None:
    repository.configured_workflow_scanners = ",".join(payload.scanners)
    repository.workflow_configured_at = datetime.utcnow()
    db.commit()
    db.refresh(repository)
