"""HTTP controllers for the local-MVP GitHub connection."""

from fastapi import APIRouter, HTTPException

from app.models.schemas import GitHubConnectionRequest, GitHubConnectionResponse
from app.services.github import (
    GitHubClient,
    GitHubError,
    get_github_token,
    save_github_token,
)


router = APIRouter(prefix="/api/github", tags=["github"])


@router.get("/connection", response_model=GitHubConnectionResponse)
def connection_status():
    token = get_github_token()
    if not token:
        return GitHubConnectionResponse(configured=False, connected=False)
    try:
        login = GitHubClient(token).authenticated_login()
    except GitHubError as exc:
        if exc.status_code in {401, 403}:
            return GitHubConnectionResponse(configured=True, connected=False)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return GitHubConnectionResponse(
        configured=True,
        connected=True,
        github_login=login,
    )


@router.post("/connection", response_model=GitHubConnectionResponse)
def connect_github(payload: GitHubConnectionRequest):
    try:
        login = save_github_token(payload.pat.get_secret_value())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GitHubError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return GitHubConnectionResponse(
        configured=True,
        connected=True,
        github_login=login,
    )
