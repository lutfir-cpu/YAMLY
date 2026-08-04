#!/usr/bin/env bash
set -e

echo "Initializing YAMLY workspace..."

if [ ! -f .env ]; then
    cp .env.example .env
    echo ".env created from .env.example"
fi

mkdir -p backend/data

if ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose is required. Install Docker Desktop or Docker Engine with Compose."
    exit 1
fi

echo "Workspace configuration completed successfully."
echo "Configure .env, then run: docker compose up --build -d"
