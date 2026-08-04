# Refactor Follow-up

The modular-monolith refactor is complete for the local MVP. The backend now
contains its controllers, models, GitHub integration, scanner ingestion,
workflow composer, and PR reviewer in one application.

## Not Done

- Add Alembic migrations before preserving or upgrading existing databases.
  The current setup creates a fresh SQLite schema with
  `Base.metadata.create_all()`.
- Replace the deployment-wide GitHub PAT with user authentication and GitHub
  App installation tokens before hosting the application.
- Replace FastAPI in-process background tasks and browser polling with durable
  jobs and GitHub webhooks when the backend is deployed.
- Add live integration tests for GitHub Actions artifact ingestion and the
  configured LLM provider. Current tests mock those external systems.
- Replace the two recorded per-finding PR #3 attack and remediation replays for
  `yamly-cwe78-demo` with live sandbox run APIs. Other findings, repositories,
  and PRs intentionally show a no-results state; bulk remediation is also an
  unimplemented placeholder.

## Intentionally Retained

- SQLite and `create_all()` for disposable local MVP databases.
- Integer database IDs.
- Simple database queries in small controllers where another service layer
  would add no useful separation.
- The nested `external/nodegoat` repository as a manual scan target only.
- The old standalone scanner and reviewer GitHub repositories remain online,
  but this repository no longer uses them as submodules or runtime services.
