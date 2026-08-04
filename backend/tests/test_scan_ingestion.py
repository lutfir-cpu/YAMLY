from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.controllers import scans
from app.controllers.repositories import _repo_to_response
from app.models import Base, Finding, PollingSettings, Repository, ScanRun
from app.services.scanning import service as scanning_service
from app.services.scanning.artifacts import WorkflowRunNotFound


class FakeClient:
    def __init__(self, token):
        assert token == "test-token"

    def resolve_pull_workflow_run(self, owner, repository, pull_number):
        assert (owner, repository, pull_number) == ("owner", "repo", 3)
        return type("Run", (), {"id": 91, "head_sha": "abc123", "run_attempt": 2})()

    def list_artifacts(self, owner, repository, run_id):
        return [type("Artifact", (), {"id": 17, "name": "yamly-semgrep-report"})()]

    def fetch_pull(self, owner, repository, pull_number):
        return {
            "number": pull_number,
            "title": "Fix auth flow",
            "head": {"ref": "feature/auth"},
            "base": {"ref": "main"},
        }

    def download_report(self, owner, repository, artifact):
        return type(
            "Report",
            (),
            {
                "artifact_id": artifact.id,
                "scanner": "semgrep",
                "raw_json": {
                    "results": [
                        {
                            "check_id": "python.lang.security.test",
                            "path": "app.py",
                            "start": {"line": 12},
                            "extra": {
                                "severity": "ERROR",
                                "message": "Unsafe operation",
                                "metadata": {
                                    "cwe": ["CWE-78"],
                                    "confidence": "HIGH",
                                },
                            },
                        }
                    ]
                },
            },
        )()


def database():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_ingest_processes_artifact_once(monkeypatch):
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")
    monkeypatch.setattr(scanning_service, "GitHubClient", FakeClient)

    first = scans.ingest_scan(repo.id, scans.IngestRequest(pull_number=3), db)
    assert first["accepted"][0]["artifact_id"] == 17
    assert first["skipped"] == []
    scan = db.query(ScanRun).one()
    assert scan.status == "completed"
    assert scan.findings_count == 1
    assert db.query(Finding).one().severity == "HIGH"
    assert _repo_to_response(repo).severity_breakdown["high"] == 1

    second = scans.ingest_scan(repo.id, scans.IngestRequest(pull_number=3), db)
    assert second["accepted"] == []
    assert second["skipped"][0]["scan_run_id"] == first["accepted"][0]["scan_run_id"]
    assert db.query(ScanRun).count() == 1
    assert db.query(Finding).count() == 1
    assert scan.raw_report_path == "github-artifact:17"
    assert scan.pull_number == 3
    assert scan.pull_title == "Fix auth flow"
    assert scan.workflow_run_id == 91
    assert scan.workflow_run_attempt == 2
    assert repo.last_selected_pull_number == 3


def test_polling_settings_preserve_repository_preferences():
    db = database()
    db.add_all([
        Repository(name="one", github_url="https://github.com/owner/one"),
        Repository(name="two", github_url="https://github.com/owner/two"),
    ])
    db.commit()

    result = scans.update_polling_settings(
        scans.PollingSettingsUpdate(enabled=False, interval_minutes=0.5), db
    )

    assert result["enabled"] is False
    assert result["interval_minutes"] == 0.5
    assert all(repo.polling_enabled for repo in db.query(Repository).all())

    result = scans.poll_scan_artifacts(db)
    assert result["performed"] is False
    assert result["repositories_checked"] == 0


class PollClient:
    downloads = 0

    def __init__(self, token):
        assert token == "test-token"

    def resolve_pull_workflow_run(self, owner, repository, pull_number):
        if pull_number == 4:
            raise WorkflowRunNotFound("not completed")
        return type("Run", (), {"id": 91, "head_sha": "abc123", "run_attempt": 2})()

    def list_open_pulls(self, owner, repository):
        return [
            {
                "number": 3,
                "title": "Fix auth",
                "head": {"ref": "feature/auth"},
                "base": {"ref": "main"},
            },
            {
                "number": 4,
                "title": "Pending scan",
                "head": {"ref": "feature/pending"},
                "base": {"ref": "main"},
            },
        ]

    def list_artifacts(self, owner, repository, run_id):
        return [type("Artifact", (), {"id": 17, "name": "yamly-semgrep-report"})()]

    def download_report(self, owner, repository, artifact):
        type(self).downloads += 1
        return type(
            "Report",
            (),
            {"artifact_id": artifact.id, "scanner": "semgrep", "raw_json": {"results": []}},
        )()


def test_poll_ingests_open_prs_once_without_changing_selected_context(monkeypatch):
    db = database()
    repo = Repository(
        name="repo",
        github_url="https://github.com/owner/repo",
        last_selected_pull_number=99,
    )
    db.add(repo)
    db.commit()
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")
    monkeypatch.setattr(scanning_service, "GitHubClient", PollClient)
    PollClient.downloads = 0

    first = scans.poll_scan_artifacts(db)
    assert first["pull_requests_checked"] == 2
    assert first["pending_pull_requests"] == 1
    assert first["reports_ingested"] == 1
    assert first["new_results"] == [
        {"repository_id": repo.id, "pull_number": 3, "reports_ingested": 1}
    ]
    assert repo.last_selected_pull_number == 99
    assert PollClient.downloads == 1
    scan = db.query(ScanRun).one()
    assert (scan.workflow_run_id, scan.workflow_run_attempt) == (91, 2)
    assert scan.status == "completed"

    settings = db.get(PollingSettings, 1)
    settings.last_checked_at = None
    db.commit()
    second = scans.poll_scan_artifacts(db)
    assert second["reports_ingested"] == 0
    assert second["reports_skipped"] == 1
    assert PollClient.downloads == 1
