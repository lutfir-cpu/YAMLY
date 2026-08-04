# Backend Walkthrough

## Entry Point

`app/main.py` loads `.env`, initializes SQLite, configures CORS, and registers
the controllers. Run it with:

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Request Path

```text
HTTP request
-> app/controllers
-> app/services
-> app/services/github and app/models/database
-> Pydantic response from app/models/schemas
```

Controllers are grouped by public API area. Services contain GitHub,
workflow, scanner, and reviewer orchestration. The models package contains the
database and serialization contracts.

## Database

`app/models/database.py` defines:

- `Repository`
- `ScanRun`
- `Finding`
- `PRReview`
- `PollingSettings`
- `Recommendation`
- `AttackAttempt`
- `PatchAttempt`

The final three feature areas are retained as empty placeholders. Startup
creates all tables; no additive upgrade or migration path is provided.

## Important Workflows

### Ingest a scan

`POST /api/repos/{repo_id}/scans/ingest` resolves the selected PR workflow run,
downloads recognized artifacts, creates scan runs, and schedules report
normalization.

### Poll scans

`POST /api/scan-polling/check` checks enabled repositories and their open PRs.
Already-ingested artifact IDs are skipped.

### Review a PR

`POST /api/pr-review/github/{repo_id}/{pull_number}` retrieves the diff and
changed files, calls Ollama, saves the result, and optionally posts it.

### Configure workflow

Workflow preview and installation use the deterministic generator under
`app/services/workflows`.

## Verification

```bash
backend/.venv/bin/pytest backend/tests
```
