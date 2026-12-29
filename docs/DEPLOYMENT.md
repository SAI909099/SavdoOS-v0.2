# Deployment

v0.1 target: one Ubuntu VPS, Docker Compose, Nginx in front. This file records what
exists today and separates it from what is planned.

---

## 1. Local development (verified)

Environment: WSL2 Ubuntu, Docker Engine in WSL (Docker Desktop also works).

```bash
cp .env.example .env           # required: edit SECRET_KEY, Telegram tokens
docker compose up -d --build   # db, redis, api, worker, bot, frontend
```

- Web: http://localhost:5173
- API: http://localhost:8000 (`/health`, `/api/docs`)

`docker compose up -d --build` works from the repo root (root `docker-compose.yml` includes
`deploy/docker-compose.yml`); `make up` / `make down` wrap the same commands. Use
`docker compose down` to stop without deleting named volumes (`pgdata`, `redisdata`,
`frontend_node_modules`, `media`), or `docker compose down -v` to reset the database and uploaded
media.

For frontend-only local work without Docker: `cd frontend && npm install && npm run dev`.

Without Docker, every static check still runs (`make backend`, `make frontend`), because
the current test suite needs no database. Database-backed tests will require Postgres.

### Ports

| Service | Port |
| --- | --- |
| Django (gunicorn) | 8000 |
| Vite dev server | 5173 |
| PostgreSQL | 5432 |
| Redis | 6379 |

## 2. Compose topology (`deploy/docker-compose.yml`)

| Service | Image | Notes |
| --- | --- | --- |
| `db` | postgres:16-alpine | named volume `pgdata`, `pg_isready` healthcheck |
| `redis` | redis:7-alpine | AOF enabled, `redis-cli ping` healthcheck |
| `api` | built from `backend/Dockerfile` | runs `migrate` then gunicorn with `--reload` (dev only) |
| `worker` | same image | `celery -A config.celery worker`; waits for API health; mounts `media:/app/media` for receipt photos |
| `bot` | same image | `python manage.py run_customer_bot` — customer bot long polling; run exactly one replica. Requires `CUSTOMER_BOT_TOKEN` (and `CUSTOMER_BOT_USERNAME` for share links). Mounts `media:/app/media`. No public webhook is needed. Opening the plain bot link reuses a returning customer's last shop; new customers must use the shop's `?start=<shop-id>` link. |
| `frontend` | built from `frontend/Dockerfile` | Vite dev server on 5173, source bind-mounted for hot reload, proxies `/api` and `/media` to `http://api:8000` (`VITE_API_PROXY_TARGET`) |

Verified locally on WSL2: `docker compose up -d --build` brings the full stack healthy and
serves the web app, API health check and bot long-poller. `docker compose config --quiet`
is also validated in CI.

**Upgrading an older stack:** before the first start with the shared `media` volume, copy any
uploads that live only inside the old API container (`docker cp savdoos-api-1:/app/media/. ./media-backup`),
then copy them into the new volume after `up` (`docker cp ./media-backup/. savdoos-api-1:/app/media`).
Otherwise the empty volume hides those old container files.

> Windows note: start Docker Desktop first, then run Docker Compose from PowerShell at the
> repo root (`D:\Coding\SavdoOS`). The stack appears in the Docker Desktop **Containers**
> view under project `savdoos` with links to ports 5173 and 8000. The commands also work
> inside WSL (`wsl -d Ubuntu`), but that uses the separate WSL Docker engine and is not the
> stack shown in Docker Desktop.

## 3. Production changes required before pilot (M6)

1. `DJANGO_SETTINGS_MODULE=config.settings.prod`, `DEBUG=false`.
2. Real `SECRET_KEY`, `ALLOWED_HOSTS`, `SECURE_SSL_REDIRECT=true`.
3. Gunicorn without `--reload`, 3 workers, behind Nginx with TLS (Let's Encrypt).
4. Static files collected into a volume; uploads use the shared `media` volume mounted at
   `/app/media` in `api`, `worker` and `bot`. Django serves `/media/` directly, and the frontend
   Vite proxy forwards `/media`; if Nginx fronts the app, proxy `/media/` to the API (or serve the
   same volume) and enforce an upload size cap at the proxy.
5. Postgres not exposed publicly; only the compose network reaches it.
6. Nightly `pg_dump` to an offsite location + a documented restore drill.
7. Firewall: 22 (key-only), 80, 443. Nothing else.
8. Sentry DSN configured; `/health` monitored externally.

## 4. Backup and restore

```bash
# backup
docker compose -f deploy/docker-compose.yml exec -T db \
  pg_dump -U savdoos -d savdoos -Fc > backup-$(date +%F).dump

# restore into a fresh database
docker compose -f deploy/docker-compose.yml exec -T db \
  pg_restore -U savdoos -d savdoos --clean --if-exists < backup-2026-12-13.dump
```

Retention: 7 daily, 4 weekly, one offsite copy. A restore is not "done" until the app reads
the restored data and `/health` is green.
