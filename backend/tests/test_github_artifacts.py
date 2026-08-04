import io
import json
import zipfile

import pytest

from app.services.scanning.artifacts import (
    Artifact,
    GitHubArtifactClient,
    PullRequestNotFound,
    ReportValidationError,
    WorkflowRunNotFound,
    parse_github_repo_url,
)


class Response:
    def __init__(self, status_code=200, payload=None, content=b""):
        self.status_code = status_code
        self._payload = payload
        self.content = content

    def json(self):
        if self._payload is None:
            raise ValueError("not JSON")
        return self._payload


class Session:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return next(self.responses)


def report_zip(filename, payload):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(filename, json.dumps(payload))
    return output.getvalue()


def test_parse_github_repo_url():
    assert parse_github_repo_url("https://github.com/pcss-team-yamly/yamly-v1.2.git") == (
        "pcss-team-yamly",
        "yamly-v1.2",
    )
    with pytest.raises(ValueError):
        parse_github_repo_url("https://gitlab.com/org/repo")


def test_resolves_latest_completed_workflow_run():
    session = Session(
        [
            Response(payload={"head": {"sha": "abc123"}}),
            Response(
                payload={
                    "workflow_runs": [
                        {"id": 42, "event": "pull_request", "run_attempt": 3},
                        {"id": 41, "event": "workflow_dispatch"},
                    ]
                }
            ),
        ]
    )
    run = GitHubArtifactClient("token", session=session).resolve_pull_workflow_run(
        "owner", "repo", 7
    )
    assert run.id == 42
    assert run.head_sha == "abc123"
    assert run.run_attempt == 3
    assert session.calls[1][1]["params"]["head_sha"] == "abc123"
    assert "event" not in session.calls[1][1]["params"]


def test_accepts_manual_run_for_same_pull_head():
    session = Session(
        [
            Response(payload={"head": {"sha": "abc123"}}),
            Response(payload={"workflow_runs": [{"id": 43, "event": "workflow_dispatch"}]}),
        ]
    )
    run = GitHubArtifactClient("token", session=session).resolve_pull_workflow_run(
        "owner", "repo", 7
    )
    assert run.id == 43
    assert run.run_attempt == 1


def test_missing_pull_and_workflow_have_specific_errors():
    with pytest.raises(PullRequestNotFound):
        GitHubArtifactClient("token", session=Session([Response(404)])).resolve_pull_workflow_run(
            "owner", "repo", 1
        )

    session = Session(
        [Response(payload={"head": {"sha": "abc"}}), Response(payload={"workflow_runs": []})]
    )
    with pytest.raises(WorkflowRunNotFound):
        GitHubArtifactClient("token", session=session).resolve_pull_workflow_run(
            "owner", "repo", 1
        )

    session = Session(
        [Response(payload={"head": {"sha": "abc"}}), Response(status_code=404)]
    )
    with pytest.raises(WorkflowRunNotFound, match="workflow is installed"):
        GitHubArtifactClient("token", session=session).resolve_pull_workflow_run(
            "owner", "repo", 1
        )


def test_lists_only_supported_artifacts():
    session = Session(
        [
            Response(
                payload={
                    "artifacts": [
                        {"id": 1, "name": "yamly-semgrep-report", "expired": False},
                        {"id": 2, "name": "unrelated-build", "expired": False},
                    ]
                }
            )
        ]
    )
    artifacts = GitHubArtifactClient("token", session=session).list_artifacts(
        "owner", "repo", 42
    )
    assert artifacts == [Artifact(id=1, name="yamly-semgrep-report")]


@pytest.mark.parametrize(
    ("name", "filename", "payload", "scanner"),
    [
        ("yamly-semgrep-report", "yamly-semgrep.json", {"results": []}, "semgrep"),
        ("yamly-trivy-report", "yamly-trivy.json", {"Results": []}, "trivy"),
        ("yamly-gitleaks-report", "yamly-gitleaks.json", [], "gitleaks"),
        ("yamly-zap-report", "yamly-zap.json", {"site": []}, "zap"),
    ],
)
def test_downloads_valid_report(name, filename, payload, scanner):
    session = Session([Response(content=report_zip(filename, payload))])
    report = GitHubArtifactClient("token", session=session).download_report(
        "owner", "repo", Artifact(id=5, name=name)
    )
    assert report.scanner == scanner
    assert report.raw_json == payload


def test_rejects_wrong_filename_and_json_shape():
    client = GitHubArtifactClient(
        "token", session=Session([Response(content=report_zip("wrong.json", {}))])
    )
    with pytest.raises(ReportValidationError):
        client.download_report("owner", "repo", Artifact(1, "yamly-semgrep-report"))

    client = GitHubArtifactClient(
        "token", session=Session([Response(content=report_zip("yamly-gitleaks.json", {}))])
    )
    with pytest.raises(ReportValidationError):
        client.download_report("owner", "repo", Artifact(2, "yamly-gitleaks-report"))
