"""Retrieve and validate YAMLY scanner reports from GitHub Actions."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import urlparse

import requests


MAX_ARCHIVE_BYTES = 25 * 1024 * 1024
MAX_REPORT_BYTES = 25 * 1024 * 1024

REPORT_CONTRACTS = {
    "yamly-semgrep-report": ("semgrep", "yamly-semgrep.json", dict),
    "yamly-trivy-report": ("trivy", "yamly-trivy.json", dict),
    "yamly-gitleaks-report": ("gitleaks", "yamly-gitleaks.json", list),
    "yamly-zap-report": ("zap", "yamly-zap.json", dict),
}


class GitHubArtifactError(RuntimeError):
    """Base error raised for GitHub API and artifact failures."""


class PullRequestNotFound(GitHubArtifactError):
    """The requested pull request or repository was not found."""


class WorkflowRunNotFound(GitHubArtifactError):
    """No completed YAMLY workflow run exists for the pull request head."""


class ReportValidationError(GitHubArtifactError):
    """An artifact does not satisfy its scanner report contract."""


@dataclass(frozen=True)
class WorkflowRun:
    id: int
    head_sha: str
    run_attempt: int


@dataclass(frozen=True)
class Artifact:
    id: int
    name: str
    expired: bool = False


@dataclass(frozen=True)
class ScannerReport:
    artifact_id: int
    scanner: str
    raw_json: dict | list


def parse_github_repo_url(github_url: str) -> tuple[str, str]:
    """Return ``(owner, repository)`` for a canonical GitHub HTTPS URL."""
    parsed = urlparse(github_url)
    if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"}:
        raise ValueError("Repository URL must be an HTTPS github.com URL")

    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) != 2:
        raise ValueError("Repository URL must have the form https://github.com/owner/repo")

    owner, repository = parts
    if repository.endswith(".git"):
        repository = repository[:-4]
    if not owner or not repository:
        raise ValueError("Repository URL must include an owner and repository")
    return owner, repository


class GitHubArtifactClient:
    """Read YAMLY workflow runs and scanner artifacts through GitHub's REST API."""

    def __init__(self, token: str, session=None, api_url: str = "https://api.github.com"):
        if not token:
            raise ValueError("A GitHub access token is required")
        self.session = session or requests.Session()
        self.api_url = api_url.rstrip("/")
        self.headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def resolve_pull_workflow_run(
        self,
        owner: str,
        repository: str,
        pull_number: int,
        workflow_file: str = "yamly-security.yml",
    ) -> WorkflowRun:
        pull_response = self.session.get(
            f"{self.api_url}/repos/{owner}/{repository}/pulls/{pull_number}",
            headers=self.headers,
            timeout=30,
        )
        if pull_response.status_code == 404:
            raise PullRequestNotFound("Pull request or repository not found")
        pull = self._json_response(pull_response, "retrieve pull request")
        head_sha = pull.get("head", {}).get("sha")
        if not head_sha:
            raise GitHubArtifactError("GitHub pull request response did not include a head SHA")

        runs_response = self.session.get(
            f"{self.api_url}/repos/{owner}/{repository}/actions/workflows/{workflow_file}/runs",
            headers=self.headers,
            params={
                "head_sha": head_sha,
                "status": "completed",
                "per_page": 100,
            },
            timeout=30,
        )
        if runs_response.status_code == 404:
            raise WorkflowRunNotFound(
                "No accessible YAMLY workflow is installed for this repository"
            )
        runs = self._json_response(runs_response, "retrieve workflow runs").get(
            "workflow_runs", []
        )
        run = next(
            (item for event in ("pull_request", "workflow_dispatch") for item in runs if item.get("event") == event),
            None,
        )
        if not run:
            raise WorkflowRunNotFound(
                "No completed YAMLY workflow run exists for this pull request head"
            )
        return WorkflowRun(
            id=int(run["id"]),
            head_sha=head_sha,
            run_attempt=int(run.get("run_attempt") or 1),
        )

    def list_artifacts(self, owner: str, repository: str, run_id: int) -> list[Artifact]:
        response = self.session.get(
            f"{self.api_url}/repos/{owner}/{repository}/actions/runs/{run_id}/artifacts",
            headers=self.headers,
            params={"per_page": 100},
            timeout=30,
        )
        payload = self._json_response(response, "retrieve workflow artifacts")
        return [
            Artifact(
                id=int(item["id"]),
                name=item.get("name", ""),
                expired=bool(item.get("expired", False)),
            )
            for item in payload.get("artifacts", [])
            if item.get("name") in REPORT_CONTRACTS
        ]

    def download_report(
        self, owner: str, repository: str, artifact: Artifact
    ) -> ScannerReport:
        if artifact.name not in REPORT_CONTRACTS:
            raise ReportValidationError(f"Unsupported artifact name: {artifact.name}")
        if artifact.expired:
            raise ReportValidationError(f"Artifact {artifact.id} has expired")

        response = self.session.get(
            f"{self.api_url}/repos/{owner}/{repository}/actions/artifacts/{artifact.id}/zip",
            headers=self.headers,
            timeout=60,
        )
        if len(response.content) > MAX_ARCHIVE_BYTES:
            raise ReportValidationError(f"Artifact {artifact.id} exceeds the size limit")
        if response.status_code >= 400:
            self._json_response(response, f"download artifact {artifact.id}")

        scanner, expected_filename, expected_type = REPORT_CONTRACTS[artifact.name]
        try:
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                members = archive.infolist()
                if len(members) != 1 or members[0].is_dir():
                    raise ReportValidationError(
                        f"Artifact {artifact.id} must contain exactly one report file"
                    )
                member = members[0]
                path = PurePosixPath(member.filename)
                is_symlink = (member.external_attr >> 16) & 0o170000 == 0o120000
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or member.filename != expected_filename
                    or is_symlink
                ):
                    raise ReportValidationError(
                        f"Artifact {artifact.id} does not contain {expected_filename}"
                    )
                if member.file_size > MAX_REPORT_BYTES:
                    raise ReportValidationError(f"Artifact {artifact.id} report is too large")
                raw_json = json.loads(archive.read(member))
        except ReportValidationError:
            raise
        except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ReportValidationError(
                f"Artifact {artifact.id} is not a valid JSON report archive"
            ) from exc

        if not isinstance(raw_json, expected_type):
            expected = "object" if expected_type is dict else "array"
            raise ReportValidationError(
                f"Artifact {artifact.id} report must contain a JSON {expected}"
            )
        return ScannerReport(artifact_id=artifact.id, scanner=scanner, raw_json=raw_json)

    @staticmethod
    def _json_response(response, action: str) -> dict:
        if response.status_code >= 400:
            raise GitHubArtifactError(
                f"GitHub could not {action} (HTTP {response.status_code})"
            )
        try:
            payload = response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise GitHubArtifactError(f"GitHub returned invalid JSON while trying to {action}") from exc
        if not isinstance(payload, dict):
            raise GitHubArtifactError(f"GitHub returned an invalid response while trying to {action}")
        return payload
