import os
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.controllers import github_connection, repositories
from app.models import Base, Finding, PRReview, Repository, ScanRun
from app.services import github as github_service
from app.services import repositories as repository_service


class Response:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


class Session:
    def __init__(self, responses):
        self.responses = iter(responses)

    def get(self, *args, **kwargs):
        return next(self.responses)


def patch_repository_client(monkeypatch, responses):
    session = Session(responses)
    monkeypatch.setattr(
        repository_service,
        "GitHubClient",
        lambda token: github_service.GitHubClient(token, session=session),
    )


def database():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_connection_status_without_token(monkeypatch):
    monkeypatch.delenv("GITHUB_ACCESS_TOKEN", raising=False)
    result = github_connection.connection_status()
    assert result.model_dump() == {
        "configured": False,
        "connected": False,
        "github_login": None,
    }


def test_connection_status_reports_revoked_token(monkeypatch):
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "revoked-token")

    class RevokedClient:
        def __init__(self, token):
            pass

        def authenticated_login(self):
            raise github_service.GitHubError("revoked", 401)

    monkeypatch.setattr(github_connection, "GitHubClient", RevokedClient)
    result = github_connection.connection_status()
    assert result.configured is True
    assert result.connected is False
    assert result.github_login is None


def test_connect_validates_and_persists_token(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("OLLAMA_HOST=http://localhost:11434\n")
    monkeypatch.setattr(github_service, "ENV_FILE", env_file)
    monkeypatch.setattr(
        github_service.GitHubClient,
        "authenticated_login",
        lambda self: "octocat",
    )

    result = github_connection.connect_github(
        github_connection.GitHubConnectionRequest(pat="new-secret-token")
    )

    assert result.connected is True
    assert result.github_login == "octocat"
    assert "OLLAMA_HOST=http://localhost:11434" in env_file.read_text()
    assert "GITHUB_ACCESS_TOKEN='new-secret-token'" in env_file.read_text()
    assert os.environ["GITHUB_ACCESS_TOKEN"] == "new-secret-token"
    assert env_file.stat().st_mode & 0o777 == 0o600
    assert "new-secret-token" not in str(result.model_dump())


def test_invalid_token_does_not_replace_env(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("GITHUB_ACCESS_TOKEN=existing-token\n")
    monkeypatch.setattr(github_service, "ENV_FILE", env_file)

    def rejected(self):
        raise github_service.GitHubError("GitHub PAT is invalid or expired", 401)

    monkeypatch.setattr(github_service.GitHubClient, "authenticated_login", rejected)

    with pytest.raises(HTTPException) as exc:
        github_connection.connect_github(
            github_connection.GitHubConnectionRequest(pat="invalid-token")
        )

    assert exc.value.status_code == 401
    assert env_file.read_text() == "GITHUB_ACCESS_TOKEN=existing-token\n"


def test_repository_creation_requires_connection(monkeypatch):
    monkeypatch.delenv("GITHUB_ACCESS_TOKEN", raising=False)
    db = database()
    with pytest.raises(HTTPException) as exc:
        repositories.create_repository(
            repositories.RepoCreate(github_url="https://github.com/owner/repo"),
            db,
        )
    assert exc.value.status_code == 428


def test_repository_creation_uses_canonical_github_metadata(monkeypatch):
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")
    responses = iter(
        [
            Response(
                200,
                {
                    "id": 12345,
                    "name": "Repo",
                    "html_url": "https://github.com/Owner/Repo",
                    "default_branch": "trunk",
                },
            ),
            Response(200, {"total_count": 0, "workflows": []}),
        ]
    )
    patch_repository_client(monkeypatch, responses)
    db = database()

    result = repositories.create_repository(
        repositories.RepoCreate(
            github_url="https://github.com/owner/repo.git",
            description="Test repository",
        ),
        db,
    )

    assert result.name == "Repo"
    assert result.github_url == "https://github.com/Owner/Repo"
    assert result.default_branch == "trunk"
    assert db.query(Repository).count() == 1
    stored = db.query(Repository).one()
    assert stored.github_repository_id == 12345
    assert stored.validated_at is not None


def test_repository_polling_can_be_toggled():
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()

    result = repositories.update_repository_polling(
        repo.id, repositories.RepoPollingRequest(enabled=False), db
    )

    assert result.polling_enabled is False
    assert db.get(Repository, repo.id).polling_enabled is False


def test_repository_is_not_saved_without_actions_access(monkeypatch):
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")
    responses = iter(
        [
            Response(
                200,
                {
                    "id": 12345,
                    "name": "repo",
                    "html_url": "https://github.com/owner/repo",
                    "default_branch": "main",
                },
            ),
            Response(403),
        ]
    )
    patch_repository_client(monkeypatch, responses)
    db = database()

    with pytest.raises(HTTPException) as exc:
        repositories.create_repository(
            repositories.RepoCreate(github_url="https://github.com/owner/repo"),
            db,
        )

    assert exc.value.status_code == 403
    assert db.query(Repository).count() == 0


def test_duplicate_github_repository_id_is_rejected(monkeypatch):
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")
    responses = iter(
        [
            Response(
                200,
                {
                    "id": 12345,
                    "name": "renamed-repo",
                    "html_url": "https://github.com/owner/renamed-repo",
                    "default_branch": "main",
                },
            ),
            Response(200, {"total_count": 0, "workflows": []}),
        ]
    )
    patch_repository_client(monkeypatch, responses)
    db = database()
    db.add(
        Repository(
            name="old-name",
            github_url="https://github.com/owner/old-name",
            github_repository_id=12345,
        )
    )
    db.commit()

    with pytest.raises(HTTPException) as exc:
        repositories.create_repository(
            repositories.RepoCreate(
                github_url="https://github.com/owner/renamed-repo"
            ),
            db,
        )

    assert exc.value.status_code == 409
    assert db.query(Repository).count() == 1


def test_list_open_pull_requests(monkeypatch):
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    patch_repository_client(
        monkeypatch,
        [
            Response(
            200,
            [
                {
                    "number": 7,
                    "title": "Fix auth flow",
                    "head": {"ref": "feature/auth", "sha": "abc123"},
                    "base": {"ref": "main"},
                    "updated_at": "2026-07-20T01:02:03Z",
                }
            ],
            )
        ],
    )

    pulls = repositories.list_open_pull_requests(repo.id, db)

    assert pulls[0].number == 7
    assert pulls[0].title == "Fix auth flow"
    assert pulls[0].source_branch == "feature/auth"
    assert pulls[0].target_branch == "main"


def test_update_selected_context_uses_github_pull_metadata(monkeypatch):
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    patch_repository_client(
        monkeypatch,
        [
            Response(
            200,
            {
                "number": 8,
                "title": "Add checkout",
                "head": {"ref": "feature/checkout"},
                "base": {"ref": "main"},
            },
            )
        ],
    )

    result = repositories.update_selected_context(
        repo.id,
        repositories.SelectedContextRequest(pull_number=8),
        db,
    )

    assert result.last_selected_pull_number == 8
    assert result.last_selected_pull_title == "Add checkout"
    assert result.last_selected_source_branch == "feature/checkout"
    assert result.last_selected_target_branch == "main"


def test_update_selected_context_falls_back_to_scan_run(monkeypatch):
    monkeypatch.delenv("GITHUB_ACCESS_TOKEN", raising=False)
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    db.add(
        ScanRun(
            repository_id=repo.id,
            scanner_name="semgrep",
            status="completed",
            pull_number=9,
            pull_title="Closed PR",
            source_branch="feature/old",
            target_branch="main",
        )
    )
    db.commit()

    result = repositories.update_selected_context(
        repo.id,
        repositories.SelectedContextRequest(pull_number=9),
        db,
    )

    assert result.last_selected_pull_number == 9
    assert result.last_selected_pull_title == "Closed PR"
    assert result.last_selected_source_branch == "feature/old"


def test_update_selected_context_rejects_unknown_pull(monkeypatch):
    monkeypatch.delenv("GITHUB_ACCESS_TOKEN", raising=False)
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()

    with pytest.raises(HTTPException) as exc:
        repositories.update_selected_context(
            repo.id,
            repositories.SelectedContextRequest(pull_number=404),
            db,
        )

    assert exc.value.status_code == 404


def test_repo_response_counts_all_findings_without_selected_pull():
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    scan = ScanRun(repository_id=repo.id, scanner_name="semgrep", status="completed")
    db.add(scan)
    db.commit()
    db.add_all([
        Finding(scan_run_id=scan.id, tool="semgrep", severity="CRITICAL", description="crit"),
        Finding(scan_run_id=scan.id, tool="semgrep", severity="MEDIUM", description="med"),
        Finding(scan_run_id=scan.id, tool="semgrep", severity="LOW", description="low"),
    ])
    db.commit()
    db.refresh(repo)

    result = repositories._repo_to_response(repo)

    assert result.finding_count == 3
    assert result.severity_breakdown == {
        "critical": 1,
        "high": 0,
        "medium": 1,
        "low": 1,
        "medium_low": 2,
        "total": 3,
    }
    assert result.last_scan_ingested_at == scan.created_at


def test_repo_response_counts_selected_pull_findings_only():
    db = database()
    repo = Repository(
        name="repo",
        github_url="https://github.com/owner/repo",
        last_selected_pull_number=13,
    )
    db.add(repo)
    db.commit()
    selected = ScanRun(repository_id=repo.id, scanner_name="zap", status="completed", pull_number=13)
    other = ScanRun(repository_id=repo.id, scanner_name="zap", status="completed", pull_number=14)
    db.add_all([selected, other])
    db.commit()
    db.add_all([
        Finding(scan_run_id=selected.id, tool="zap", severity="HIGH", description="selected"),
        Finding(scan_run_id=other.id, tool="zap", severity="CRITICAL", description="other"),
    ])
    db.commit()
    db.refresh(repo)

    result = repositories._repo_to_response(repo)

    assert result.finding_count == 2
    assert result.severity_breakdown["critical"] == 0
    assert result.severity_breakdown["high"] == 1
    assert result.severity_breakdown["total"] == 1
    assert result.last_scan_ingested_at == selected.created_at


def test_repo_response_marks_review_stale_after_new_workflow_run():
    db = database()
    now = datetime.utcnow()
    repo = Repository(
        name="repo",
        github_url="https://github.com/owner/repo",
        last_selected_pull_number=13,
    )
    db.add(repo)
    db.commit()
    db.add_all([
        ScanRun(
            repository_id=repo.id,
            scanner_name="semgrep",
            status="completed",
            pull_number=13,
            workflow_run_id=101,
            workflow_run_attempt=1,
            created_at=now,
        ),
        PRReview(
            repository_id=repo.id,
            pull_number=13,
            reviewed_workflow_run_id=101,
            reviewed_workflow_run_attempt=1,
            updated_at=now,
        ),
    ])
    db.commit()
    db.expire_all()
    repo = db.query(Repository).filter_by(id=repo.id).one()

    assert repositories._repo_to_response(repo).latest_pr_review_stale is False

    db.add(ScanRun(
        repository_id=repo.id,
        scanner_name="semgrep",
        status="completed",
        pull_number=13,
        workflow_run_id=102,
        workflow_run_attempt=1,
        created_at=now + timedelta(minutes=1),
    ))
    db.commit()
    db.expire_all()
    repo = db.query(Repository).filter_by(id=repo.id).one()

    assert repositories._repo_to_response(repo).latest_pr_review_stale is True


def test_repo_response_uses_newest_scan_ingestion_without_selected_pull():
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    older = ScanRun(
        repository_id=repo.id,
        scanner_name="semgrep",
        status="completed",
        created_at=datetime.utcnow() - timedelta(days=1),
    )
    newer = ScanRun(
        repository_id=repo.id,
        scanner_name="zap",
        status="completed",
        created_at=datetime.utcnow(),
    )
    db.add_all([older, newer])
    db.commit()
    db.refresh(repo)

    result = repositories._repo_to_response(repo)

    assert result.last_scan_ingested_at == newer.created_at


def test_repo_response_has_no_scan_ingestion_timestamp_without_matching_scan():
    db = database()
    repo = Repository(
        name="repo",
        github_url="https://github.com/owner/repo",
        last_selected_pull_number=13,
    )
    db.add(repo)
    db.commit()
    db.add(ScanRun(repository_id=repo.id, scanner_name="zap", status="completed", pull_number=12))
    db.commit()
    db.refresh(repo)

    result = repositories._repo_to_response(repo)

    assert result.last_scan_ingested_at is None


def test_repo_response_returns_selected_pull_review_only():
    db = database()
    repo = Repository(
        name="repo",
        github_url="https://github.com/owner/repo",
        last_selected_pull_number=13,
    )
    db.add(repo)
    db.commit()
    db.add_all([
        PRReview(repository_id=repo.id, pull_number=12, summary="old", security_finding="old risk"),
        PRReview(repository_id=repo.id, pull_number=13, summary="current", security_finding="current risk", raw_feedback="full review"),
    ])
    db.commit()
    db.refresh(repo)

    result = repositories._repo_to_response(repo)

    assert result.latest_pr_review_summary == "current"
    assert result.latest_pr_review_security_finding == "current risk"
    assert result.latest_pr_review_feedback == "full review"
