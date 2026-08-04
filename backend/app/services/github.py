"""Single GitHub integration used by all YAMLY services."""

import os
from pathlib import Path

import requests
from dotenv import set_key

from app.services.scanning.artifacts import GitHubArtifactClient, parse_github_repo_url


PLACEHOLDER_TOKEN = "your_github_token_here"

# FIX: Dynamic check to support both Docker and Local file systems
if Path("/workspace").exists():
    ENV_FILE = Path("/workspace/.env")
else:
    # Local fallback: looks for .env in the root directory relative to this script
    ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class GitHubError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def get_github_token() -> str | None:
    token = os.getenv("GITHUB_ACCESS_TOKEN", "").strip()
    return token if token and token != PLACEHOLDER_TOKEN else None


def save_github_token(token: str) -> str:
    token = token.strip()
    if not token or token == PLACEHOLDER_TOKEN:
        raise ValueError("GitHub PAT is required")
    login = GitHubClient(token).authenticated_login()
    # FIX: Direct line manipulation to handle single-file Docker bind mounts safely
    try:
        lines = []
        if ENV_FILE.exists():
            lines = ENV_FILE.read_text().splitlines()

        key_found = False
        target_line = f'GITHUB_ACCESS_TOKEN="{token}"'
        
        for i, line in enumerate(lines):
            if line.strip().startswith("GITHUB_ACCESS_TOKEN="):
                lines[i] = target_line
                key_found = True
                break
        
        if not key_found:
            lines.append(target_line)

        # Overwrites the file contents to preserve the original Docker inode
        ENV_FILE.write_text("\n".join(lines) + "\n")
        
        # Only adjust system permissions locally; Docker bind mounts block chmod
        if not Path("/workspace").exists():
            ENV_FILE.chmod(0o600)
    except OSError as exc:
        raise GitHubError("Could not save GitHub PAT", 500) from exc
    os.environ["GITHUB_ACCESS_TOKEN"] = token
    return login


class GitHubClient(GitHubArtifactClient):
    """GitHub REST client for repositories, pull requests, workflows, and artifacts."""

    def authenticated_login(self) -> str:
        payload = self._json(
            self.session.get(f"{self.api_url}/user", headers=self.headers, timeout=30),
            "validate GitHub PAT",
        )
        login = payload.get("login")
        if not login:
            raise GitHubError("GitHub did not return an account login")
        return login

    def repository(self, owner: str, repo: str) -> dict:
        return self._json(
            self.session.get(
                f"{self.api_url}/repos/{owner}/{repo}",
                headers=self.headers,
                timeout=30,
            ),
            "retrieve repository",
        )

    def ensure_actions_access(self, owner: str, repo: str) -> None:
        self._json(
            self.session.get(
                f"{self.api_url}/repos/{owner}/{repo}/actions/workflows",
                headers=self.headers,
                params={"per_page": 1},
                timeout=30,
            ),
            "retrieve repository Actions workflows",
        )

    def list_open_pulls(self, owner: str, repo: str) -> list[dict]:
        payload = self._json(
            self.session.get(
                f"{self.api_url}/repos/{owner}/{repo}/pulls",
                headers=self.headers,
                params={"state": "open", "per_page": 100},
                timeout=30,
            ),
            "retrieve repository pull requests",
        )
        if not isinstance(payload, list):
            raise GitHubError("GitHub returned invalid pull request data")
        return payload

    def fetch_pull(self, owner: str, repo: str, pull_number: int) -> dict:
        payload = self._json(
            self.session.get(
                f"{self.api_url}/repos/{owner}/{repo}/pulls/{pull_number}",
                headers=self.headers,
                timeout=30,
            ),
            "retrieve pull request",
        )
        if not isinstance(payload, dict):
            raise GitHubError("GitHub returned invalid pull request data")
        return payload

    def fetch_pull_metadata(self, owner: str, repo: str, pull_number: int) -> dict:
        data = self.fetch_pull(owner, repo, pull_number)
        return {
            "pr_title": data.get("title") or "",
            "target_branch": (data.get("base") or {}).get("ref") or "",
            "source_branch": (data.get("head") or {}).get("ref") or "",
        }

    def fetch_pull_diff(self, owner: str, repo: str, pull_number: int) -> str:
        headers = {**self.headers, "Accept": "application/vnd.github.v3.diff"}
        response = self.session.get(
            f"{self.api_url}/repos/{owner}/{repo}/pulls/{pull_number}",
            headers=headers,
            timeout=30,
        )
        self._raise(response, "retrieve pull request diff")
        return response.text

    def fetch_pull_files(self, owner: str, repo: str, pull_number: int) -> list[str]:
        files: list[str] = []
        page = 1
        while True:
            payload = self._json(
                self.session.get(
                    f"{self.api_url}/repos/{owner}/{repo}/pulls/{pull_number}/files",
                    headers=self.headers,
                    params={"per_page": 100, "page": page},
                    timeout=30,
                ),
                "retrieve pull request files",
            )
            if not isinstance(payload, list):
                raise GitHubError("GitHub returned invalid pull request file data")
            files.extend(item["filename"] for item in payload if item.get("filename"))
            if len(payload) < 100:
                return files
            page += 1

    def post_pull_comment(
        self, owner: str, repo: str, pull_number: int, body: str
    ) -> str | None:
        payload = self._json(
            self.session.post(
                f"{self.api_url}/repos/{owner}/{repo}/issues/{pull_number}/comments",
                headers=self.headers,
                json={"body": body},
                timeout=30,
            ),
            "post pull request comment",
        )
        return payload.get("html_url")

    def get_repository_file(
        self, owner: str, repo: str, path: str, branch: str
    ) -> tuple[str | None, str | None]:
        response = self.session.get(
            f"{self.api_url}/repos/{owner}/{repo}/contents/{path}",
            headers=self.headers,
            params={"ref": branch},
            timeout=30,
        )
        if response.status_code == 404:
            return None, None
        payload = self._json(response, "retrieve repository file")
        return payload.get("sha"), payload.get("content")

    def put_repository_file(
        self,
        owner: str,
        repo: str,
        path: str,
        branch: str,
        message: str,
        content: str,
        sha: str | None = None,
    ) -> dict:
        body = {
            "message": message,
            "content": content,
            "branch": branch,
        }
        if sha:
            body["sha"] = sha
        return self._json(
            self.session.put(
                f"{self.api_url}/repos/{owner}/{repo}/contents/{path}",
                headers=self.headers,
                json=body,
                timeout=30,
            ),
            "install workflow",
            preserve={409, 422},
        )

    @staticmethod
    def _raise(response, action: str, preserve: set[int] | None = None) -> None:
        if response.status_code < 400:
            return
        if response.status_code == 401:
            raise GitHubError("GitHub PAT is invalid or expired", 401)
        if response.status_code == 403:
            raise GitHubError(f"GitHub PAT cannot {action}", 403)
        if response.status_code == 404:
            raise GitHubError(f"GitHub could not {action}", 404)
        status = response.status_code if response.status_code in (preserve or set()) else 502
        raise GitHubError(
            f"GitHub could not {action} (HTTP {response.status_code})",
            status,
        )

    @classmethod
    def _json(
        cls, response, action: str, preserve: set[int] | None = None
    ) -> dict | list:
        cls._raise(response, action, preserve)
        try:
            return response.json()
        except (ValueError, requests.JSONDecodeError) as exc:
            raise GitHubError(f"GitHub returned invalid JSON while trying to {action}") from exc


__all__ = [
    "GitHubClient",
    "GitHubError",
    "get_github_token",
    "parse_github_repo_url",
    "save_github_token",
]
