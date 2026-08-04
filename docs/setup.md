# Setup

## Docker Setup

- Docker Desktop, or Docker Engine with the Compose plugin
- A running Ollama endpoint or llama.cpp `llama-server`
- A GitHub PAT with repository metadata, pull request, Actions, artifact, and
  workflow-content access

No Git submodules or separate reviewer process are required.

From the repository root:

```bash
make setup
```

Edit the generated `.env`:

```dotenv
DATABASE_URL=sqlite:///./data/yamly.db
LLM_PROVIDER=ollama
LLM_MODEL=llama3
OLLAMA_HOST=http://localhost:11434
DOCKER_OLLAMA_HOST=http://host.docker.internal:11434
OLLAMA_API_KEY=
LLAMA_CPP_HOST=http://localhost:8080
DOCKER_LLAMA_CPP_HOST=http://host.docker.internal:8080
LLAMA_CPP_API_KEY=
GITHUB_ACCESS_TOKEN=your_github_token_here
```

Set `LLM_PROVIDER` to `ollama` or `llama_cpp`. The matching `DOCKER_*_HOST`
is used by the backend container. The PAT is optional at startup and can instead
be validated and saved through the UI or `POST /api/github/connection`.

For llama.cpp, start an external server before YAMLY:

```bash
llama-server -m /path/to/model.gguf --host 0.0.0.0 --port 8080
```

Set `LLM_MODEL` to the model name accepted by that server. If llama-server was
started with `--api-key`, set the same value in `LLAMA_CPP_API_KEY`. After
changing providers, recreate the backend with
`docker compose up -d --force-recreate backend`.

```bash
make docker-up
docker compose ps
```

- Frontend: `http://127.0.0.1:5173`
- Backend Swagger: `http://127.0.0.1:8000/docs`

The frontend image is a static Vite build served by Nginx. Nginx proxies
browser requests under `/api` to the FastAPI container. SQLite data persists
in `backend/data`, and PAT updates persist in the root `.env`.

Useful commands:

```bash
docker compose logs -f
docker compose up --build -d
make docker-down
```

Keep this local MVP accessible only from a trusted machine. Its PAT connection
endpoint writes to `.env` and has no application authentication.

## Native Development

Install:

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'

cd ../frontend/yamly_frontend
npm install
```

Run the backend and frontend in separate terminals:

```bash
make run-backend
make run-frontend
```

## First Manual Test

1. `POST /api/github/connection`

   ```json
   {"pat": "github_pat_..."}
   ```

2. `POST /api/repos/`

   ```json
   {
     "github_url": "https://github.com/owner/repository",
     "description": "Optional"
   }
   ```

3. `POST /api/repos/{repo_id}/workflow/preview`

   ```json
   {
     "scanners": ["semgrep", "trivy", "gitleaks"],
     "zap_target_url": null
   }
   ```

4. Install with `PUT /api/repos/{repo_id}/workflow/install`.
5. Open or update a PR and wait for the YAMLY Security workflow to complete.
6. List PRs with `GET /api/repos/{repo_id}/pulls`.
7. Ingest with `POST /api/repos/{repo_id}/scans/ingest`.

   ```json
   {"pull_number": 1}
   ```

8. Query findings with:

   ```text
   GET /api/findings/?repo_id={repo_id}&pull_number=1&latest_only=true
   ```

9. Run a PR review with:

   ```text
   POST /api/pr-review/github/{repo_id}/{pull_number}
   ```

   ```json
   {"post_comment": false}
   ```

## ZAP

When ZAP is selected, `zap_target_url` must be reachable from the repository's
Docker Compose network, for example `http://web:4000`. YAMLY controls the
report path and expects the `yamly-zap-report` artifact.

## Reset Database

Local data may be discarded:

```bash
rm backend/data/yamly.db
make run-backend
```

Backend startup recreates all tables with `Base.metadata.create_all()`. There
is no migration of old data.

## Verify

```bash
make test
cd frontend/yamly_frontend && npm run build
```
