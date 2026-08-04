# YAMLY Frontend

React/Vite frontend for the YAMLY MVP.

## Run locally

```bash
npm install
npm run dev
```

The app expects the FastAPI backend at `http://127.0.0.1:8000` by default.
Override with:

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
```

## MVP coverage

- GitHub PAT connection
- Repository registration
- Workflow preview and install
- PR scan artifact ingestion
- Stored scan runs
- Stored findings and status updates
- GitHub PR review proxy
- Sandbox UI mock retained as in-progress UI only
