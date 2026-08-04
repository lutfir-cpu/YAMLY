import base64

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.controllers import workflows
from app.models import Base, Repository
from app.services import github as github_service
from app.services.workflows import service as workflow_service


class Response:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_installs_workflow_on_default_branch(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    repo = Repository(name="repo", github_url="https://github.com/owner/repo")
    db.add(repo)
    db.commit()

    class Session:
        def __init__(self):
            self.get_responses = iter(
                [
                    Response(200, {"default_branch": "main"}),
                    Response(404, {}),
                ]
            )

        def get(self, *args, **kwargs):
            return next(self.get_responses)

        def put(self, url, **kwargs):
            sent.update(kwargs["json"])
            return Response(201, {"commit": {"sha": "commit123"}})

    sent = {}
    session = Session()
    monkeypatch.setattr(
        workflow_service,
        "GitHubClient",
        lambda token: github_service.GitHubClient(token, session=session),
    )
    monkeypatch.setenv("GITHUB_ACCESS_TOKEN", "test-token")

    result = workflows.install_workflow(
        repo.id,
        workflows.WorkflowRequest(scanners=["semgrep", "trivy"]),
        db,
    )
    assert result["status"] == "created"
    assert result["branch"] == "main"
    assert result["commit_sha"] == "commit123"
    db.refresh(repo)
    assert repo.configured_workflow_scanners == "semgrep,trivy"
    assert repo.workflow_configured_at is not None
    installed = base64.b64decode(sent["content"]).decode()
    assert "yamly-semgrep-report" in installed
    assert "yamly-trivy-report" in installed
    assert sent["branch"] == "main"
