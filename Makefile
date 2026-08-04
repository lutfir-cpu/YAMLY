.PHONY: setup run-backend run-frontend docker-up docker-down test clean

setup:
	@echo "Setting up development environment..."
	@./scripts/setup.sh

run-backend:
	cd backend && .venv/bin/python -m uvicorn app.main:app --reload --port 8000

run-frontend:
	cd frontend/yamly_frontend && npm run dev

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

test:
	backend/.venv/bin/pytest backend/tests

clean:
	@echo "Cleaning temporary files..."
	@find . -type d -name "__pycache__" -exec rm -r {} +
	@find . -type f -name "*.pyc" -delete
