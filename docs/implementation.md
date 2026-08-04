# Implementation Notes

## Controllers

`backend/app/controllers` contains the FastAPI routers. Public paths are
unchanged:

- `/api/github/connection`
- `/api/repos`
- `/api/dashboard`
- `/api/findings`
- `/api/repos/{repo_id}/scans`
- `/api/scan-polling`
- `/api/pr-review`
- `/api/repos/{repo_id}/workflow`

Controllers validate inputs, inject SQLAlchemy sessions, call services, and
translate service errors into `HTTPException`.

## Models

`models/database.py` contains the SQLite engine, sessions, ORM entities, and
`init_db()`. Startup creates a fresh schema with
`Base.metadata.create_all()`.

`models/schemas.py` is the canonical source for Pydantic API contracts and the
normalized scanner-finding shape. Route files must not declare duplicate
Pydantic models.

## GitHub

`services/github.py` is the common GitHub integration. It:

- Reads and saves the local PAT.
- Validates the authenticated account.
- Reads repository and PR metadata.
- Fetches PR diffs and changed files.
- Posts PR comments.
- Reads and writes workflow files.
- Resolves Actions runs and downloads artifacts through the artifact client.

The PAT is never returned by an API.

## Scanner Ingestion

`services/scanning/artifacts.py` validates artifact names, ZIP shape, size,
filename, JSON type, and expiry. Reports are processed in memory.

`services/scanning/normaliser.py` supports Semgrep, Trivy, Gitleaks, and ZAP.

`services/scanning/service.py`:

1. Resolves the PR head and latest completed YAMLY workflow run.
2. Downloads recognized artifacts.
3. Creates one scan run per artifact.
4. Schedules normalization with FastAPI `BackgroundTasks`.
5. Deduplicates findings within the report.
6. Persists PR, branch, workflow-run, and finding context.

Polling checks enabled repositories and open PRs. Manual ingestion remains
available through the scan endpoint.

## Workflow Composer

The deterministic composer lives in `services/workflows`. It validates scanner
selection, renders `security.yml.j2`, parses the generated YAML, and installs
`.github/workflows/yamly-security.yml` through GitHub.

ZAP additionally requires a target URL reachable from the repository's Docker
Compose network.

## AI PR Reviewer

`services/reviewer/reviewer.py` performs prompt construction, selectable
Ollama or llama.cpp inference, Markdown validation, and risk classification.

`services/reviewer/service.py`:

1. Loads the stored repository.
2. Retrieves PR metadata, changed files, and diff through the GitHub service.
3. Runs the LLM reviewer.
4. Stores the latest successful review for the repository and PR.
5. Optionally posts the stored feedback to GitHub.

Diff content is treated as untrusted data. Invalid, empty, unavailable, or
timed-out LLM responses are surfaced explicitly and are not stored.

## Tests

All Python tests live under `backend/tests`, including the scanner and reviewer
tests previously maintained in separate repositories.

```bash
backend/.venv/bin/pytest backend/tests
```

The suite covers database creation, GitHub behavior, workflows, artifact
contracts, normalization, ingestion, polling, findings, and PR reviews.
