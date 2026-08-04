import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.controllers import pr_reviews
from app.models import Base, PRReview, Repository, ScanRun
from app.models.schemas import GitHubReviewRequest, ReviewResult
from app.services.reviewer import service


def database():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


class FakeGitHub:
    comment_error = None

    def __init__(self, token):
        assert token == "token"

    def fetch_pull_metadata(self, owner, repo, pull_number):
        assert (owner, repo, pull_number) == ("owner", "repo", 7)
        return {
            "pr_title": "Test",
            "target_branch": "main",
            "source_branch": "feature",
        }

    def fetch_pull_files(self, *_):
        return ["README.md"]

    def fetch_pull_diff(self, *_):
        return "+Updated README"

    def post_pull_comment(self, owner, repo, pull_number, body):
        stored = self.db.query(PRReview).filter_by(
            repository_id=self.repo_id,
            pull_number=pull_number,
        ).one()
        assert stored.raw_feedback == body
        if self.comment_error:
            raise RuntimeError(self.comment_error)
        return "https://github.com/owner/repo/pull/7#issuecomment-1"


class FakeReviewer:
    error = None

    def review_diff(self, *args, **kwargs):
        if self.error:
            raise RuntimeError(self.error)
        return ReviewResult(
            summary="Updates README text.",
            security_summary=(
                "No actionable security vulnerabilities were identified in this diff."
            ),
            risk_level="low",
            verdict="approve",
            feedback=(
                "## Summary of Changes\n"
                "Updates README text.\n\n"
                "## Security Vulnerabilities to Look Out For\n"
                "**Security Summary:** No actionable security vulnerabilities "
                "were identified in this diff."
            ),
        )


def configure(monkeypatch, db=None, repo_id=None):
    FakeReviewer.error = None
    FakeGitHub.comment_error = None
    FakeGitHub.db = db
    FakeGitHub.repo_id = repo_id
    monkeypatch.setattr(service, "get_github_token", lambda: "token")
    monkeypatch.setattr(service, "GitHubClient", FakeGitHub)
    monkeypatch.setattr(service, "PRReviewer", FakeReviewer)


def test_github_review_uses_stored_repo_and_persists(monkeypatch):
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    db.add(
        ScanRun(
            repository_id=repo.id,
            scanner_name="semgrep",
            pull_number=7,
            workflow_run_id=123,
            workflow_run_attempt=2,
        )
    )
    db.commit()
    configure(monkeypatch, db, repo.id)

    result = pr_reviews.review_github_pr(
        repo.id,
        7,
        GitHubReviewRequest(post_comment=False),
        db,
    )

    assert result.review.summary == "Updates README text."
    stored = db.query(PRReview).filter_by(
        repository_id=repo.id,
        pull_number=7,
    ).one()
    assert stored.summary == "Updates README text."
    assert stored.reviewed_workflow_run_id == 123
    assert stored.reviewed_workflow_run_attempt == 2


def test_github_review_missing_repo_returns_404():
    with pytest.raises(HTTPException) as exc:
        pr_reviews.review_github_pr(999, 1, None, database())
    assert exc.value.status_code == 404


def test_failed_review_keeps_last_successful_review(monkeypatch):
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    db.add(
        PRReview(
            repository_id=repo.id,
            pull_number=7,
            summary="Last successful review",
            raw_feedback="Saved feedback",
        )
    )
    db.commit()
    configure(monkeypatch, db, repo.id)
    FakeReviewer.error = "AI reviewer timed out after 240 seconds"

    with pytest.raises(HTTPException) as exc:
        pr_reviews.review_github_pr(
            repo.id,
            7,
            GitHubReviewRequest(post_comment=False),
            db,
        )

    assert exc.value.status_code == 504
    stored = db.query(PRReview).filter_by(
        repository_id=repo.id,
        pull_number=7,
    ).one()
    assert stored.summary == "Last successful review"
    assert stored.raw_feedback == "Saved feedback"


def test_review_is_saved_before_comment_failure(monkeypatch):
    db = database()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()
    configure(monkeypatch, db, repo.id)
    FakeGitHub.comment_error = "GitHub comment post failed: 403"

    result = pr_reviews.review_github_pr(
        repo.id,
        7,
        GitHubReviewRequest(post_comment=True),
        db,
    )

    assert result.comment_url is None
    assert result.comment_error == "GitHub comment post failed: 403"
    assert db.query(PRReview).filter_by(
        repository_id=repo.id,
        pull_number=7,
    ).one().summary == "Updates README text."
