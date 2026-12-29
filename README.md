# SavdoOS

Multi-tenant SaaS for wholesale and retail shops in Uzbekistan.
Primary interface: **Telegram Mini App** (Uzbek UI). Backend is the single source of truth.

> Status: **M1 — Foundation.** Backend and frontend skeletons exist and pass their checks.
> Docker/Postgres run is pending (see *Toolchain status* below).

---

## Why this exists

Small shops in Uzbekistan run on notebooks and WhatsApp. SavdoOS gives them:

- a fast POS that handles **retail and wholesale** from one screen,
- **real inventory** with an auditable movement ledger,
- **customer debt** tracked properly (the normal way wholesale works here),
- **returns and refunds** that don't corrupt the books,
- **honest numbers** — gross profit from the cost the owner actually entered.

## Non-negotiables

1. Money is calculated on the backend only. The frontend never sends totals.
2. Every stock change writes a movement row. No exceptions.
3. Completed financial records are never deleted — they are reversed and audited.
4. Every business query is scoped to a shop. Cross-tenant access is a P0 bug.
5. A sale captures snapshots (product name, pack size, pack label, price, cost). Later edits never rewrite history.

## Stack

| Layer | Choice |
| --- | --- |
| Backend | Python 3.12, Django 5.2, DRF, PostgreSQL 16, Redis, Celery, Simple JWT, drf-spectacular |
| Frontend | React 19, TypeScript 7 (strict), Vite 8, Tailwind 4, TanStack Query, React Router, RHF + Zod, Dexie |
| Tooling | uv (Python), npm, oxlint, Vitest, Pytest, ruff, mypy + django-stubs |
| Infra | Docker Compose, Nginx, Ubuntu Server (M6) |

Modular monolith. Microservices are not on the table.

## Quickstart (Docker)

Prerequisite: Docker (Docker Desktop with WSL integration, or Docker Engine inside WSL).

```bash
git clone <repo> && cd SavdoOS
cp .env.example .env          # edit SECRET_KEY, TELEGRAM_BOT_TOKEN, CUSTOMER_BOT_TOKEN

docker compose up -d --build  # db, redis, api, worker, bot, frontend
```

Open `http://localhost:5173` (web app), `http://localhost:8000/health` (API health) and
`http://localhost:8000/api/docs` (API docs).

```bash
docker compose ps             # service status
docker compose logs -f api    # follow API logs (also: worker, bot, frontend)
docker compose down           # stop the stack (DB/Redis data stays in volumes)
docker compose down -v        # stop and delete DB/Redis data and uploaded media
```

The `frontend` service runs Vite with the source mounted for hot reload and proxies `/api`
to the `api` service. The `api` container applies migrations on start. `deploy/docker-compose.yml`
holds the service definitions; the root `docker-compose.yml` includes it, and `make up` /
`make down` wrap the same commands.

On Windows, start **Docker Desktop** first and run the same `docker compose` commands from
PowerShell in the repo root. The stack then appears in Docker Desktop under **Containers**
(project `savdoos`) with direct links to the web app and API ports.

When opened in a normal browser outside Telegram, the login screen shows **Lokal demo
sifatida kirish** if `DEV_LOGIN_ENABLED=true` is set in `.env` (enabled in `.env.example`).
This local-only option reuses the first active shop owner and shop, or creates a local user
for onboarding on a fresh database. Production settings always force it off. Set
`DEV_LOGIN_TELEGRAM_ID` to choose a specific local account by Telegram ID.

Without Docker, you can still run every check:

```bash
make backend     # uv sync + ruff + mypy + pytest
make frontend    # tsc + oxlint + vitest + vite build
```

## Project structure

```
SavdoOS/
├── backend/            Django project (config/) + core app
│   ├── core/           request id, error envelope, health, base models
│   ├── config/         settings (base/dev/test/prod), urls, wsgi, celery
│   └── tests/          health, error-envelope and settings contracts
├── frontend/           React + TS + Vite + Tailwind
│   └── src/
│       ├── features/   health card (first vertical slice)
│       ├── lib/        api client, i18n (uz), money formatting, telegram bridge
│       └── pages/      POS placeholder, settings
├── deploy/             docker-compose (db, redis, api, worker, bot, frontend)
├── .github/workflows/  CI: lint, types, tests, compose validation
└── docs/               product + architecture documentation
```

## Toolchain status

| Tool | Where | Verified |
| --- | --- | --- |
| Git 2.53 | WSL Ubuntu 26.04 | yes |
| uv 0.13.15 + Python 3.12.16 | WSL (`~/.local/bin`) | yes |
| Node 20.20.2 + npm 10.8.2 | WSL (nvm) | yes |
| Docker + Postgres 16 + Redis 7 | WSL Ubuntu | yes |

## Documentation index

| Doc | Purpose |
| --- | --- |
| [docs/PRD.md](docs/PRD.md) | Product requirements, personas, journeys |
| [docs/MVP_SCOPE.md](docs/MVP_SCOPE.md) | What ships in v0.1 and what does not |
| [docs/BUSINESS_RULES.md](docs/BUSINESS_RULES.md) | Testable rules — the contract for backend and QA |
| [docs/METRICS.md](docs/METRICS.md) | Exact definitions of every reported number |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Module boundaries, tenancy, async, frontend shape |
| [docs/ARCHITECTURE_DECISIONS.md](docs/ARCHITECTURE_DECISIONS.md) | ADR log (why, not what) |
| [docs/DATABASE.md](docs/DATABASE.md) | Conventions, constraints, indexes, transactions |
| [docs/ERD.md](docs/ERD.md) | Entities and relationships |
| [docs/API.md](docs/API.md) | API conventions, endpoints, error codes |
| [docs/SECURITY.md](docs/SECURITY.md) | Controls and review checklists |
| [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) | Threats and mitigations |
| [docs/TEST_PLAN.md](docs/TEST_PLAN.md) | Test strategy and mandatory scenarios |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Local and pilot deployment |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Milestones and exit criteria |
| [docs/TASKS.md](docs/TASKS.md) | Backlog and Sprint 0 checklist |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Change history |
