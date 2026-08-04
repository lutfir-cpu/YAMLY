"""Application orchestration for pull-request reviews."""

import re
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import PRReview, Repository, ScanRun
from app.models.schemas import GitHubReviewResponse, ReviewRequest, ReviewResult
from app.services.github import GitHubClient, GitHubError, get_github_token, parse_github_repo_url
from app.services.reviewer.reviewer import PRReviewer


class ReviewServiceError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def analyze_review(payload: ReviewRequest) -> ReviewResult:
    try:
        return PRReviewer().review_diff(
            payload.diff,
            [],
            changed_files=payload.changed_files,
            pr_title=payload.pr_title,
            target_branch=payload.target_branch,
            source_branch=payload.source_branch,
        )
    except RuntimeError as exc:
        raise _review_error(exc) from exc


def review_github_pr(
    db: Session,
    repo_id: int,
    pull_number: int,
    post_comment: bool,
) -> GitHubReviewResponse:
    repository = db.query(Repository).filter(Repository.id == repo_id).first()
    if not repository:
        raise ReviewServiceError("Repository not found", 404)

    token = get_github_token()
    if not token:
        raise ReviewServiceError("GitHub connection is required", 428)

    try:
        owner, name = parse_github_repo_url(repository.github_url)
        github = GitHubClient(token)
        metadata = github.fetch_pull_metadata(owner, name, pull_number)
        changed_files = github.fetch_pull_files(owner, name, pull_number)
        diff = github.fetch_pull_diff(owner, name, pull_number)
        review = PRReviewer().review_diff(
            diff,
            [],
            changed_files=changed_files,
            **metadata,
        )
    except GitHubError as exc:
        raise ReviewServiceError(str(exc), exc.status_code) from exc
    except ValueError as exc:
        raise ReviewServiceError(str(exc), 400) from exc
    except RuntimeError as exc:
        raise _review_error(exc) from exc

    _upsert_pr_review(db, repo_id, pull_number, review)

    comment_url = None
    comment_error = None
    if post_comment:
        try:
            comment_url = github.post_pull_comment(
                owner,
                name,
                pull_number,
                review.feedback,
            )
            if not comment_url:
                raise GitHubError("GitHub did not return a comment URL")
        except (GitHubError, RuntimeError) as exc:
            comment_error = str(exc)

    return GitHubReviewResponse(
        review=review,
        comment_url=comment_url,
        comment_error=comment_error,
    )


def _upsert_pr_review(
    db: Session,
    repo_id: int,
    pull_number: int,
    review: ReviewResult,
) -> None:
    existing = (
        db.query(PRReview)
        .filter(
            PRReview.repository_id == repo_id,
            PRReview.pull_number == pull_number,
        )
        .first()
    )
    row = existing or PRReview(repository_id=repo_id, pull_number=pull_number)
    row.summary = _first_useful_line(review.summary)
    row.security_finding = _clean_security_summary(review.security_summary)
    row.raw_feedback = review.feedback
    latest_scan = (
        db.query(ScanRun)
        .filter(
            ScanRun.repository_id == repo_id,
            ScanRun.pull_number == pull_number,
        )
        .order_by(ScanRun.created_at.desc(), ScanRun.id.desc())
        .first()
    )
    row.reviewed_workflow_run_id = latest_scan.workflow_run_id if latest_scan else None
    row.reviewed_workflow_run_attempt = (
        latest_scan.workflow_run_attempt if latest_scan else None
    )
    row.updated_at = datetime.utcnow()
    if not existing:
        db.add(row)
    db.commit()


def _first_useful_line(text: str) -> str:
    for line in text.splitlines():
        value = line.strip().lstrip("-* ").replace("**", "").replace("`", "")
        if value:
            return value
    return ""


def _clean_security_summary(value: str) -> str:
    value = re.sub(r"[*`]", "", value)
    value = re.sub(r"(?i)^security summary:\s*", "", value.strip())
    value = re.sub(
        r"(?i)^(critical|high|medium|low|informational)\s*:\s*",
        "",
        value,
    )
    value = re.sub(r"\s+", " ", value).strip()
    return value if len(value) <= 160 else value[:157].rstrip() + "..."


def _review_error(exc: RuntimeError) -> ReviewServiceError:
    status = 504 if "timed out" in str(exc).lower() else 502
    return ReviewServiceError(str(exc), status)
