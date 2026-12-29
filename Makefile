# SavdoOS — developer entry points.
# Requires: uv + Python 3.12, Node 20, Docker (for `make up`).

.PHONY: help
help:
	@echo "make up            Start the whole stack with Docker (db, redis, API, worker, bot, web)"
	@echo "make down          Stop the stack"
	@echo "make logs          Follow API logs"
	@echo "make migrate       Apply migrations inside the API container"
	@echo "make shell         Django shell inside the API container"
	@echo "make backend       Lint + type check + test the backend (no Docker needed)"
	@echo "make frontend      Type check + lint + test + build the frontend"
	@echo "make check         Everything CI runs"

.PHONY: up
up:
	docker compose -f deploy/docker-compose.yml up --build -d
	@echo "Web: http://localhost:5173   API: http://localhost:8000/health   Docs: http://localhost:8000/api/docs"

.PHONY: down
down:
	docker compose -f deploy/docker-compose.yml down

.PHONY: logs
logs:
	docker compose -f deploy/docker-compose.yml logs -f api

.PHONY: migrate
migrate:
	docker compose -f deploy/docker-compose.yml exec api python manage.py migrate

.PHONY: shell
shell:
	docker compose -f deploy/docker-compose.yml exec api python manage.py shell

.PHONY: backend
backend:
	cd backend && uv sync --quiet && uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run pytest

.PHONY: frontend
frontend:
	cd frontend && npm run typecheck && npm run lint && npm run test && npm run build

.PHONY: check
check: backend frontend
