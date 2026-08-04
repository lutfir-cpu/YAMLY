# Project Decisions

## Current Product Scope

YAMLY connects GitHub repositories, composes security workflows, retrieves and
normalizes GitHub Actions artifacts, presents PR-scoped findings, and produces
LLM-assisted PR reviews through Ollama or llama.cpp.

Sandbox exploitation, automatic patching, and automatic merge decisions are
out of scope.

## Architecture Decisions

### Modular monolith

The scanner and PR-reviewer repositories were absorbed into `yamly-v1.2`.
The backend is organized as controllers, models, and services and runs as one
FastAPI process. The old remote repositories remain available as history but
are no longer dependencies or submodules.

### Shared GitHub boundary

GitHub authentication and API operations belong to `services/github.py`.
The LLM reviewer does not own credentials or retrieve repository data.

### Database

The local MVP uses SQLite and `Base.metadata.create_all()`. The database was
reset during the monolith refactor; existing local data is not migrated.
Recommendations, attack attempts, and patch attempts remain empty schema
placeholders.

### PR review persistence

The latest successful review is stored per repository and pull request before
an optional comment is attempted. Comment failure does not remove the review.
A newer ingested workflow run marks the review stale.

### Findings context

The frontend requests findings from the latest ingested workflow run for the
selected pull request. Search, tool, severity, status, and pagination filters
remain server-side.

### Workflow generation

Workflow YAML is generated deterministically from validated scanner selection.
AI-generated unrestricted workflow YAML is not accepted. Future AI-assisted
ZAP planning must produce a validated structured plan consumed by the
deterministic renderer.

## Deferred Hosted Work

- GitHub App installation tokens instead of a deployment PAT
- User accounts, sessions, workspaces, and authorization
- PostgreSQL and Alembic
- Durable background jobs and webhook reconciliation
- Managed secrets and production deployment

See `future_POC_blueprint.md` and `docs/refactor.md`.
