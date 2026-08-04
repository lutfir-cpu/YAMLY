"""
YAMLY Backend — FastAPI Application
====================================
Central control plane for the YAMLY DevSecOps platform.

Registers all API routers, initialises the database on startup,
and configures CORS for frontend access.
"""

import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Load .env file from root
load_dotenv()

from app.models.database import init_db
from app.controllers.repositories import router as repos_router
from app.controllers.github_connection import router as github_router
from app.controllers.scans import polling_router, router as scans_router
from app.controllers.findings import router as findings_router
from app.controllers.dashboard import router as dashboard_router
from app.controllers.pr_reviews import router as pr_review_router
from app.controllers.workflows import router as workflows_router
from app.services.reviewer.reviewer import PRReviewer


# ---------------------------------------------------------------------------
# Lifespan: create tables on startup
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create database tables before the app starts serving requests."""
    init_db()
    print("✅ Database tables initialised")
    yield


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="YAMLY DevSecOps Platform",
    description="AI-powered DevSecOps assistant for security scanning, "
    "findings management, workflow composition, and pull-request review.",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS — allow the React frontend (dev on :5173)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Register routers
# ---------------------------------------------------------------------------

app.include_router(repos_router)
app.include_router(github_router)
app.include_router(scans_router)
app.include_router(polling_router)
app.include_router(findings_router)
app.include_router(dashboard_router)
app.include_router(pr_review_router)
app.include_router(workflows_router)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/", tags=["health"])
def health_check():
    return {
        "status": "ok",
        "service": "YAMLY Backend API",
        "version": "0.2.0",
    }


@app.get("/api/health", tags=["health"])
def api_health():
    """Detailed health check including LLM availability."""
    reviewer = PRReviewer()
    return {
        "status": "ok",
        "database": "connected",
        "llm_provider": reviewer.provider,
        "llm_available": reviewer.is_available(),
        "llm_host": reviewer.host,
        "llm_model": reviewer.model,
    }


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
