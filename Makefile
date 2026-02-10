.PHONY: help dev-backend dev-frontend dev build test lint docker-build docker-up docker-down clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ---- Development ----

dev-backend: ## Start backend dev server with hot reload
	cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend: ## Start frontend dev server
	cd frontend && npm run dev

dev: ## Start both backend and frontend (requires two terminals)
	@echo "Run in separate terminals:"
	@echo "  make dev-backend"
	@echo "  make dev-frontend"

# ---- Build ----

build-backend: ## Build backend (install deps)
	cd backend && uv sync --no-dev

build-frontend: ## Build frontend static files
	cd frontend && npm ci && npm run build

build: build-backend build-frontend ## Build everything

# ---- Test ----

test-backend: ## Run backend tests
	cd backend && uv run pytest tests/ -v --timeout=10

test: test-backend ## Run all tests

# ---- Lint ----

lint-backend: ## Lint backend code
	cd backend && uv run ruff check app/ tests/

lint-frontend: ## Lint frontend code
	cd frontend && npm run lint

lint: lint-backend lint-frontend ## Lint everything

# ---- Docker ----

docker-build: ## Build Docker images
	docker compose build

docker-up: ## Start all services
	docker compose up -d

docker-down: ## Stop all services
	docker compose down

docker-logs: ## Tail logs from all services
	docker compose logs -f

# ---- Misc ----

clean: ## Clean build artifacts
	rm -rf frontend/dist frontend/node_modules backend/.venv backend/__pycache__
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

setup: ## Initial project setup (install all deps)
	cd backend && uv sync --all-extras
	cd frontend && npm install
	cp -n .env.example .env 2>/dev/null || true
	@echo "Setup complete! Run 'make dev-backend' and 'make dev-frontend' in separate terminals."
