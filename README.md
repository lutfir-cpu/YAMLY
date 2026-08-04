# YAMLY

> Public Preview - First Edition

YAMLY is a local DevSecOps manager for connecting GitHub repositories,
configuring security scans, centralizing findings, and reviewing pull requests
with a locally controlled AI model.

![YAMLY repository dashboard](assets/yamly-dashboard.png)

## What YAMLY Does

- Connects to and validates GitHub repositories.
- Configures GitHub Actions workflows for Semgrep, Trivy, Gitleaks, and OWASP
  ZAP.
- Retrieves scanner artifacts and normalizes findings by pull request.
- Supports automatic polling and explicit manual artifact ingestion.
- Presents severity, tool, status, and keyword-filtered security findings.
- Reviews PR diffs with Ollama or llama.cpp and can post the review to GitHub.

## Typical Workflow

1. Connect a GitHub account using a personal access token.
2. Register a repository and configure its security workflow.
3. Open or update a pull request and let GitHub Actions run the scanners.
4. Allow YAMLY to ingest the generated artifacts automatically, or ingest them
   manually from the Scan Runs page.
5. Review the latest findings and run the AI PR reviewer for that pull request.

## Product Preview

### Security Overview

Review the latest PR-scoped scanner results, filter stored findings, and track
their remediation status.

![YAMLY security overview](assets/yamly-findings-page.png)

### AI PR Review

Generate a summary of the change and a focused security review using the
configured local LLM provider.

![YAMLY AI PR review](assets/yamly-pr-review.png)

## Current Preview Status

### AI Attack & Remediation

The sandbox-based AI Attack & Remediation feature is under construction. Its
current interface replays a limited recorded demonstration and does not yet run
live attacks or automatically apply verified patches across repositories.

### GitHub Authentication

This preview uses a GitHub personal access token stored in the local,
gitignored `.env` file. It is intended for a trusted single-user development
environment. Work is underway to replace this with GitHub user authentication
and GitHub App installation-based repository access before hosted multi-user
deployment.

## Setup

Requirements:

- Docker Desktop, or Docker Engine with the Compose plugin
- A running Ollama endpoint or llama.cpp `llama-server`
- A GitHub PAT that can read repository metadata, pull requests, Actions runs,
  and artifacts. Workflow installation additionally requires repository
  content and workflow write access; posting reviews requires comment access.

Clone and initialize the project:

```bash
git clone https://github.com/pcss-team-yamly/yamly-v1.2.git
cd yamly-v1.2
make setup
```

If `make` is not installed, run the setup script directly:

```bash
./scripts/setup.sh
```

Configure the generated `.env`. For Ollama:

```dotenv
LLM_PROVIDER=ollama
LLM_MODEL=llama3
OLLAMA_HOST=http://localhost:11434
DOCKER_OLLAMA_HOST=http://host.docker.internal:11434
GITHUB_ACCESS_TOKEN=your_github_token_here
```

For llama.cpp, start `llama-server` and use:

```dotenv
LLM_PROVIDER=llama_cpp
LLM_MODEL=your_model_name
LLAMA_CPP_HOST=http://localhost:8080
DOCKER_LLAMA_CPP_HOST=http://host.docker.internal:8080
GITHUB_ACCESS_TOKEN=your_github_token_here
```

Build and start YAMLY:

```bash
make docker-up
docker compose ps
```

Without `make`:

```bash
docker compose up --build -d
docker compose ps
```

Open:

- Application: `http://127.0.0.1:5173`
- Swagger API: `http://127.0.0.1:8000/docs`

Stop YAMLY with:

```bash
make docker-down
```

Without `make`, use `docker compose down`.

Useful development commands:

```bash
# Follow application logs
docker compose logs -f

# Rebuild after source changes
docker compose up --build -d

# Reload backend environment changes
docker compose up -d --force-recreate backend
```

See [Setup](docs/setup.md) for provider configuration, native development,
database reset instructions, and a complete manual test.

## Tests

```bash
make test
cd frontend/yamly_frontend && npm run build
```

Without `make`:

```bash
backend/.venv/bin/pytest backend/tests
cd frontend/yamly_frontend && npm run build
```

## Security Notes

- Run this preview only on a trusted development machine.
- Never commit `.env`, GitHub PATs, model API keys, raw scanner artifacts, or
  sensitive findings.
- Review generated workflows and AI output before installing, merging, or
  posting comments to GitHub.
- Do not include credentials or private vulnerability details in public bug
  reports.

## Contributing

Contributions and bug reports are welcome for this personal project:

1. Create a focused branch from the latest project branch.
2. Keep changes scoped and document any new configuration.
3. Run `make test` and the frontend build.
4. Open a pull request describing the behavior changed and how it was tested.

## Roadmap

- Live AI Attack & Remediation runs for supported findings and repositories
- GitHub user authentication and GitHub App installation tokens
- Database migrations for preserving data across schema updates
- Durable background jobs and GitHub webhooks
- Hosted multi-user deployment

## Documentation

- [Setup and manual testing](docs/setup.md)
- [Current implementation status](docs/refactor.md)
- [Future POC blueprint](future_POC_blueprint.md)
