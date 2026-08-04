"""HTTP controllers for AI pull-request reviews."""

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.models.database import get_db
from app.models.schemas import (
    GitHubReviewRequest,
    GitHubReviewResponse,
    ReviewRequest,
    ReviewResult,
)
from app.services.reviewer.service import (
    ReviewServiceError,
    analyze_review,
    review_github_pr as run_github_review,
)


router = APIRouter(prefix="/api/pr-review", tags=["pr-review"])


@router.post("/analyze", response_model=ReviewResult)
def analyze_pr(payload: ReviewRequest):
    try:
        return analyze_review(payload)
    except ReviewServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/github/{repo_id}/{pull_number}",
    response_model=GitHubReviewResponse,
)
def review_github_pr(
    repo_id: int,
    pull_number: int = Path(gt=0),
    payload: GitHubReviewRequest | None = None,
    db: Session = Depends(get_db),
):
    try:
        options = payload or GitHubReviewRequest()
        return run_github_review(db, repo_id, pull_number, options.post_comment)
    except ReviewServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
