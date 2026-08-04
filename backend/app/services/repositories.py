"""GitHub-backed repository operations."""

from app.services.github import (
    GitHubClient,
    GitHubError,
    get_github_token,
    parse_github_repo_url,
)


class RepositoryServiceError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def validate_repository(github_url: str) -> dict:
    github, owner, name = _client_for(github_url)
    try:
        metadata = github.repository(owner, name)
        github.ensure_actions_access(owner, name)
    except GitHubError as exc:
        raise RepositoryServiceError(str(exc), exc.status_code) from exc
    required = ("id", "html_url", "default_branch", "name")
    if not all(metadata.get(field) for field in required):
        raise RepositoryServiceError("GitHub returned incomplete repository metadata")
    return metadata


def list_open_pulls(github_url: str) -> list[dict]:
    github, owner, name = _client_for(github_url)
    try:
        return github.list_open_pulls(owner, name)
    except GitHubError as exc:
        raise RepositoryServiceError(str(exc), exc.status_code) from exc


def fetch_pull(github_url: str, pull_number: int) -> dict | None:
    github, owner, name = _client_for(github_url)
    try:
        return github.fetch_pull(owner, name, pull_number)
    except GitHubError:
        return None


def _client_for(github_url: str) -> tuple[GitHubClient, str, str]:
    token = get_github_token()
    if not token:
        raise RepositoryServiceError("GitHub connection is required", 428)
    try:
        owner, name = parse_github_repo_url(github_url)
    except ValueError as exc:
        raise RepositoryServiceError(str(exc), 422) from exc
    return GitHubClient(token), owner, name
