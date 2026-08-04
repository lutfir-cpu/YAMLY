# YAMLY Architecture

## Overview

YAMLY is a modular monolith with a React frontend and one FastAPI backend.
GitHub access, scanner ingestion, workflow composition, persistence, and
LLM-based PR review are internal backend modules rather than separately
deployed services.

```mermaid
flowchart LR
    U[User] --> FE[React frontend]
    FE --> C[FastAPI controllers]
    C --> S[Domain services]
    S --> GH[GitHub API]
    S --> LLM[Ollama or llama.cpp]
    S --> DB[(SQLite)]
    GH --> GA[GitHub Actions artifacts]
```

## Backend Layers

```text
backend/app/
├── main.py
├── controllers/
│   ├── github_connection.py
│   ├── repositories.py
│   ├── dashboard.py
│   ├── findings.py
│   ├── scans.py
│   ├── pr_reviews.py
│   └── workflows.py
├── models/
│   ├── database.py
│   └── schemas.py
└── services/
    ├── github.py
    ├── repositories.py
    ├── reviewer/
    ├── scanning/
    └── workflows/
```

### Controllers

Controllers own HTTP routing, input validation, database-session injection,
and conversion of service errors into HTTP responses. They do not call GitHub
or an LLM provider directly.

### Models

`models/database.py` owns the SQLAlchemy engine, session factory, ORM models,
and schema initialization. `models/schemas.py` owns Pydantic request, response,
and normalized-data contracts.

SQLite contains:

- `repositories`
- `scan_runs`
- `findings`
- `pr_reviews`
- `polling_settings`
- `recommendations`
- `attack_attempts`
- `patch_attempts`

The final three sandbox-era tables remain empty compatibility placeholders.
The current application uses `Base.metadata.create_all()` and does not use
Alembic.

### Services

- `github.py`: PAT storage and GitHub repository, PR, workflow, comment, run,
  and artifact operations.
- `reviewer/`: prompt construction, selectable Ollama or llama.cpp inference,
  response parsing, review persistence, and optional PR comments.
- `scanning/`: workflow-run resolution, artifact validation, scanner
  normalization, ingestion, and polling.
- `workflows/`: deterministic Jinja workflow generation and installation.

Service modules do not import FastAPI. The reviewer receives bounded PR data;
it does not fetch GitHub data itself.

## Main Data Flows

### Repository and workflow

```text
Connect PAT -> validate repository -> store repository
-> preview workflow -> install workflow through GitHub Contents API
```

### Scan ingestion

```text
Select PR -> resolve completed workflow run -> download recognized artifacts
-> validate JSON contracts -> create scan runs -> normalize findings -> persist
```

Recognized artifacts are:

- `yamly-semgrep-report`
- `yamly-trivy-report`
- `yamly-gitleaks-report`
- `yamly-zap-report`

### PR review

```text
Select PR -> fetch metadata/files/diff -> send diff to the configured LLM
-> validate Markdown -> save review -> optionally post saved feedback to GitHub
```

A GitHub comment failure does not discard a successful stored review. A newer
ingested workflow run marks the stored review as stale.

## Current Boundaries

- The frontend remains a separate Vite process.
- GitHub credentials are stored in the local gitignored `.env`; this is not
  suitable for a public multi-user deployment.
- Scanner execution happens in GitHub Actions, not in the YAMLY backend.
- Sandbox exploitation and automatic patching are not implemented.
- Hosted authentication, durable workers, PostgreSQL, and webhooks are future
  POC work documented in `future_POC_blueprint.md`.
