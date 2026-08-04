"""Scan artifact ingestion, normalization, and polling."""

import threading
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Finding, PollingSettings, Repository, ScanRun
from app.models.schemas import PollingSettingsUpdate
from app.services.github import GitHubClient, GitHubError, get_github_token, parse_github_repo_url
from app.services.scanning.artifacts import (
    GitHubArtifactError,
    PullRequestNotFound,
    ReportValidationError,
    WorkflowRunNotFound,
)
from app.services.scanning.normaliser import ScanNormaliser


_normaliser = ScanNormaliser()
_ingest_lock = threading.Lock()
_poll_lock = threading.Lock()
_SCANNER_MAP = {
    "zap": "normalize_zap",
    "semgrep": "normalize_semgrep",
    "trivy": "normalize_trivy",
    "gitleaks": "normalize_gitleaks",
}


class ScanServiceError(RuntimeError):
    def __init__(self, detail, status_code: int = 502):
        super().__init__(str(detail))
        self.detail = detail
        self.status_code = status_code


def ingest_scan(
    db: Session,
    repo_id: int,
    pull_number: int,
) -> dict:
    repo = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repo:
        raise ScanServiceError("Repository not found", 404)
    token = get_github_token()
    if not token:
        raise ScanServiceError("GITHUB_ACCESS_TOKEN is not configured", 503)
    try:
        owner, name = parse_github_repo_url(repo.github_url)
        client = GitHubClient(token)
        run = client.resolve_pull_workflow_run(owner, name, pull_number)
        pull = client.fetch_pull(owner, name, pull_number)
        pull_context = _pull_context_from_item(pull, run.head_sha)
        pull_context.update(
            workflow_run_id=run.id,
            workflow_run_attempt=run.run_attempt,
        )
        artifacts = client.list_artifacts(owner, name, run.id)
    except PullRequestNotFound as exc:
        raise ScanServiceError(str(exc), 404) from exc
    except WorkflowRunNotFound as exc:
        raise ScanServiceError(str(exc), 409) from exc
    except GitHubError as exc:
        raise ScanServiceError(str(exc), exc.status_code) from exc
    except GitHubArtifactError as exc:
        raise ScanServiceError(str(exc), 502) from exc
    except ValueError as exc:
        raise ScanServiceError(str(exc), 400) from exc

    if not artifacts:
        raise ScanServiceError(
            "The workflow run has no supported YAMLY scanner artifacts",
            409,
        )

    repo.last_selected_pull_number = pull_number
    repo.last_selected_pull_title = pull_context["pull_title"]
    repo.last_selected_source_branch = pull_context["source_branch"]
    repo.last_selected_target_branch = pull_context["target_branch"]
    db.commit()

    accepted, skipped, errors = _ingest_artifacts(
        db,
        repo_id,
        owner,
        name,
        client,
        artifacts,
        pull_context,
    )
    if not accepted and not skipped:
        raise ScanServiceError({"artifact_errors": errors}, 422)
    return {
        "pull_number": pull_number,
        "workflow_run_id": run.id,
        "workflow_run_attempt": run.run_attempt,
        "head_sha": run.head_sha,
        "accepted": accepted,
        "skipped": skipped,
        "errors": errors,
    }


def get_polling_settings(db: Session) -> dict:
    return _settings_response(_polling_settings(db))


def update_polling_settings(
    db: Session,
    payload: PollingSettingsUpdate,
) -> dict:
    settings = _polling_settings(db)
    if payload.enabled is not None:
        settings.enabled = payload.enabled
    if payload.interval_minutes is not None:
        settings.interval_seconds = max(30, int(payload.interval_minutes * 60))
    db.commit()
    db.refresh(settings)
    return _settings_response(settings)


def poll_scan_artifacts(db: Session) -> dict:
    settings = _polling_settings(db)
    if not settings.enabled:
        return _poll_result(settings, performed=False)
    if not _poll_lock.acquire(blocking=False):
        return _poll_result(settings, performed=False)

    try:
        now = datetime.utcnow()
        if settings.last_checked_at and (
            now - settings.last_checked_at
        ).total_seconds() < settings.interval_seconds:
            return _poll_result(settings, performed=False)
        token = get_github_token()
        if not token:
            raise ScanServiceError("GITHUB_ACCESS_TOKEN is not configured", 503)

        settings.last_checked_at = now
        db.commit()
        result = _poll_result(settings, performed=True)
        repositories = (
            db.query(Repository)
            .filter(Repository.polling_enabled.is_(True))
            .order_by(Repository.id)
            .all()
        )
        result["repositories_checked"] = len(repositories)

        for repo in repositories:
            try:
                owner, name = parse_github_repo_url(repo.github_url)
                client = GitHubClient(token)
                pulls = client.list_open_pulls(owner, name)
            except (ValueError, GitHubError, GitHubArtifactError) as exc:
                result["errors"].append(
                    {"repository_id": repo.id, "detail": str(exc)}
                )
                continue

            for pull in pulls:
                pull_number = int(pull["number"])
                result["pull_requests_checked"] += 1
                try:
                    run = client.resolve_pull_workflow_run(
                        owner,
                        name,
                        pull_number,
                    )
                except (PullRequestNotFound, WorkflowRunNotFound):
                    result["pending_pull_requests"] += 1
                    continue
                except GitHubArtifactError as exc:
                    result["errors"].append(
                        {
                            "repository_id": repo.id,
                            "pull_number": pull_number,
                            "detail": str(exc),
                        }
                    )
                    continue

                pull_context = _pull_context_from_item(pull, run.head_sha)
                pull_context.update(
                    workflow_run_id=run.id,
                    workflow_run_attempt=run.run_attempt,
                )
                try:
                    artifacts = client.list_artifacts(owner, name, run.id)
                except GitHubArtifactError as exc:
                    result["errors"].append(
                        {
                            "repository_id": repo.id,
                            "pull_number": pull_number,
                            "detail": str(exc),
                        }
                    )
                    continue
                if not artifacts:
                    result["errors"].append(
                        {
                            "repository_id": repo.id,
                            "pull_number": pull_number,
                            "detail": (
                                "The completed workflow has no supported "
                                "YAMLY scanner artifacts"
                            ),
                        }
                    )
                    continue

                accepted, skipped, errors = _ingest_artifacts(
                    db,
                    repo.id,
                    owner,
                    name,
                    client,
                    artifacts,
                    pull_context,
                )
                result["reports_ingested"] += len(accepted)
                result["reports_skipped"] += len(skipped)
                if accepted:
                    result["new_results"].append(
                        {
                            "repository_id": repo.id,
                            "pull_number": pull_number,
                            "reports_ingested": len(accepted),
                        }
                    )
                result["errors"].extend(
                    {
                        "repository_id": repo.id,
                        "pull_number": pull_number,
                        "detail": error["detail"],
                    }
                    for error in errors
                )
        return result
    finally:
        _poll_lock.release()


def process_scan(
    db: Session,
    scan_run_id: int,
    scanner: str,
    raw_json: dict | list,
) -> None:
    try:
        scan_run = db.query(ScanRun).filter(ScanRun.id == scan_run_id).first()
        if not scan_run:
            return
        normalise_fn = getattr(_normaliser, _SCANNER_MAP[scanner])
        normalised = normalise_fn(raw_json, scan_id=str(scan_run_id))

        seen_signatures = set()
        unique_findings = []
        for finding in normalised:
            signature = (
                finding.get("cwe"),
                finding.get("file_path") or finding.get("url_path"),
                finding.get("parameter"),
            )
            if signature not in seen_signatures:
                seen_signatures.add(signature)
                unique_findings.append(finding)

        for finding in unique_findings:
            db.add(
                Finding(
                    scan_run_id=scan_run_id,
                    tool=finding.get("tool", scanner),
                    severity=finding.get("severity", "LOW"),
                    confidence=finding.get("confidence", "MEDIUM"),
                    file_path=finding.get("file_path"),
                    line=finding.get("line"),
                    url_path=finding.get("url_path"),
                    parameter=finding.get("parameter"),
                    method=finding.get("method"),
                    attack=finding.get("attack"),
                    cwe=finding.get("cwe"),
                    description=finding.get("description", ""),
                    evidence=finding.get("evidence"),
                    solution=finding.get("solution"),
                    status="PENDING",
                )
            )
        scan_run.findings_count = len(unique_findings)
        scan_run.status = "completed"
        db.commit()
    except Exception:
        db.rollback()
        scan_run = db.query(ScanRun).filter(ScanRun.id == scan_run_id).first()
        if scan_run:
            scan_run.status = "failed"
            db.commit()


def _polling_settings(db: Session) -> PollingSettings:
    settings = db.get(PollingSettings, 1)
    if settings is None:
        settings = PollingSettings(id=1, enabled=True, interval_seconds=120)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def _settings_response(settings: PollingSettings) -> dict:
    return {
        "enabled": settings.enabled,
        "interval_minutes": settings.interval_seconds / 60,
        "last_checked_at": settings.last_checked_at,
    }


def _poll_result(settings: PollingSettings, performed: bool) -> dict:
    return {
        "performed": performed,
        "enabled": settings.enabled,
        "checked_at": settings.last_checked_at,
        "repositories_checked": 0,
        "pull_requests_checked": 0,
        "pending_pull_requests": 0,
        "reports_ingested": 0,
        "reports_skipped": 0,
        "new_results": [],
        "errors": [],
    }


def _pull_context_from_item(pull: dict, head_sha: str) -> dict:
    pull_number = int(pull["number"])
    return {
        "pull_number": pull_number,
        "pull_title": pull.get("title") or f"Pull request #{pull_number}",
        "source_branch": pull.get("head", {}).get("ref") or "unknown",
        "target_branch": pull.get("base", {}).get("ref") or "unknown",
        "head_sha": head_sha,
    }


def _ingest_artifacts(
    db: Session,
    repo_id: int,
    owner: str,
    repository: str,
    client: GitHubClient,
    artifacts: list,
    pull_context: dict,
) -> tuple[list[dict], list[dict], list[dict]]:
    accepted: list[dict] = []
    skipped: list[dict] = []
    errors: list[dict] = []
    for artifact in artifacts:
        existing = _artifact_scan(db, repo_id, artifact.id)
        if existing and existing.status in {"processing", "completed"}:
            _apply_pull_context(existing, pull_context)
            db.commit()
            skipped.append(_ingested_report(existing, artifact.id))
            continue
        try:
            report = client.download_report(owner, repository, artifact)
            item, was_skipped = _queue_report(
                db,
                repo_id,
                report.artifact_id,
                report.scanner,
                report.raw_json,
                pull_context,
            )
            (skipped if was_skipped else accepted).append(item)
        except (ReportValidationError, GitHubArtifactError) as exc:
            errors.append(
                {
                    "artifact_id": artifact.id,
                    "scanner": None,
                    "detail": str(exc),
                }
            )
    return accepted, skipped, errors


def _artifact_scan(
    db: Session,
    repo_id: int,
    artifact_id: int,
) -> ScanRun | None:
    return (
        db.query(ScanRun)
        .filter(
            ScanRun.repository_id == repo_id,
            ScanRun.raw_report_path == f"github-artifact:{artifact_id}",
        )
        .first()
    )


def _queue_report(
    db: Session,
    repo_id: int,
    artifact_id: int,
    scanner: str,
    raw_json: dict | list,
    pull_context: dict,
) -> tuple[dict, bool]:
    signature = f"github-artifact:{artifact_id}"
    with _ingest_lock:
        scan_run = (
            db.query(ScanRun)
            .filter(
                ScanRun.repository_id == repo_id,
                ScanRun.raw_report_path == signature,
            )
            .first()
        )
        if scan_run and scan_run.status in {"processing", "completed"}:
            _apply_pull_context(scan_run, pull_context)
            db.commit()
            return _ingested_report(scan_run, artifact_id), True
        if scan_run:
            scan_run.status = "processing"
            scan_run.findings_count = 0
        else:
            scan_run = ScanRun(
                repository_id=repo_id,
                scanner_name=scanner,
                raw_report_path=signature,
                status="processing",
            )
            db.add(scan_run)
        _apply_pull_context(scan_run, pull_context)
        db.commit()
        db.refresh(scan_run)

    process_scan(db, scan_run.id, scanner, raw_json)
    return _ingested_report(scan_run, artifact_id), False


def _ingested_report(scan_run: ScanRun, artifact_id: int) -> dict:
    return {
        "scanner": scan_run.scanner_name,
        "artifact_id": artifact_id,
        "scan_run_id": scan_run.id,
    }


def _apply_pull_context(scan_run: ScanRun, pull_context: dict) -> None:
    scan_run.pull_number = pull_context["pull_number"]
    scan_run.pull_title = pull_context["pull_title"]
    scan_run.source_branch = pull_context["source_branch"]
    scan_run.target_branch = pull_context["target_branch"]
    scan_run.head_sha = pull_context["head_sha"]
    scan_run.workflow_run_id = pull_context.get("workflow_run_id")
    scan_run.workflow_run_attempt = pull_context.get("workflow_run_attempt")
