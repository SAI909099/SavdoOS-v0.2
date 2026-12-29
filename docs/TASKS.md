# Tasks

Backlog. IDs are stable. Status: `todo` · `doing` · `review` · `done` · `blocked`.
One task = one reviewable change. If a task needs more than 2 days, split it.

---

## Sprint 0 — Discovery (current)

| ID | Task | Owner role | Status | Acceptance |
| --- | --- | --- | --- | --- |
| M0-01 | Approve PRD, MVP scope, business rules | Owner | **done** | Approved before M1 started |
| M0-02 | Record ADR decisions (offline, billing, fiscal, repo) | Architect | **done** | ADR-005/006/007 accepted |
| M0-03 | ERD review gate | Data | **todo** | ERD signed off before M3 coding starts |
| M0-04 | Spike: `initData` verification + device token design | Telegram | **done (synthetic)** | `telegram_auth` implementation + 12 tests; real bot payload pending token; device token design in SECURITY.md §1 |
| M0-05 | Spike: barcode scanning in Telegram (iOS/Android/Desktop) | Frontend | **todo** | Report: works / partial / unusable per platform |
| M0-06 | Spike: Service Worker inside Telegram WebView | Frontend | **todo** | Report: cache hit rate, iOS behaviour |
| M0-07 | Define permission matrix + role enum | Security | **todo** | Table in SECURITY.md §2 expanded |
| M0-08 | Define error catalogue | Backend | **done** | API.md §3 |
| M0-09 | Decide hosting + cost for pilot | DevOps | **todo** | VPS spec, backup target, monthly cost |
| M0-10 | Install local toolchain (Git, Python 3.12, Node 20, Docker) | Owner | **done** | Git 2.53, uv + Python 3.12.16, Node 20.20.2, Docker 29.1.3 + Compose 2.40.3 in WSL |
| M0-11 | Answer open product questions (PRD §8) | Owner | **todo** | 5 answers recorded |

## Epic M1 — Foundation

| ID | Task | Owner role | Status | Evidence |
| --- | --- | --- | --- | --- |
| M1-01 | Mono-repo layout + Git init | DevOps | **done** | `git log`, directory tree |
| M1-02 | Django project + split settings | Backend | **done** | `manage.py check`, settings tests |
| M1-03 | Error envelope + request IDs | Backend | **done** | 6 tests in `tests/test_errors.py` |
| M1-04 | Health endpoint + logging | Backend | **done** | 4 tests; `/health` returns 200/503 |
| M1-05 | Frontend shell (Vite/TS/Tailwind/router) | Frontend | **done** | `tsc -b`, `oxlint`, 7 tests, build |
| M1-06 | Compose stack + backend Dockerfile | DevOps | **done** | `docker compose up --build -d`: 4 containers healthy, `/health` 200 with DB + cache |
| M1-07 | CI workflow | DevOps | **written, unverified** | needs a GitHub remote |
| M1-08 | First database migration + DB-backed tests | Backend | **done** | `accounts.User`, `shops.Shop/Location`, `accounts.Membership`; 17 DB tests, 35 total |
| M1-09 | Telegram `initData` spike (M0-04) | Telegram | **done (synthetic)** | verifier + replay/freshness tests; real payload needs the token |

## Epic M2 — Auth, tenancy, onboarding (current)

| ID | Task | Owner role | Status | Evidence |
| --- | --- | --- | --- | --- |
| M2-01 | `initData` HMAC, freshness, replay guard | Telegram | **done (synthetic)** | 12 unit tests; real payload blocked on token |
| M2-02 | Telegram identity → user upsert + JWT pair | Backend | **done** | API tests; live login 200 |
| M2-03 | Refresh rotation, blacklist, logout | Backend | **done** | reuse → `auth_expired`; logout revokes outstanding tokens |
| M2-04 | `/me` + `POST /shop` onboarding | Backend | **done** | 201 creates shop/location/owner; second call 409 |
| M2-05 | Frontend auth gate, boot refresh, onboarding UI | Frontend | **review** | typecheck/lint/14 tests/build green; not yet opened inside Telegram |
| M2-06 | Verify a real Telegram payload | Telegram | **blocked** | needs `TELEGRAM_BOT_TOKEN` from @BotFather |
| M2-07 | Shop settings screen (`PATCH /shop`) | Frontend | **todo** | rename shop, view currency/timezone |
| M2-08 | Cross-tenant suite on auth/shop endpoints | Backend | **todo** | second shop token → 404 on every endpoint |

## Epics (post-approval)

| Epic | Scope | Milestone |
| --- | --- | --- |
| **E1 Repo & CI** | mono-repo layout, Docker, Compose, GitHub Actions, pre-commit, env | M1 |
| **E2 Backend skeleton** | `core` app, base models, shop manager, error mapping, OpenAPI | M1 |
| **E3 Frontend skeleton** | Vite app, TMA bootstrap, router, i18n, API client, design tokens | M1 |
| **E4 Auth & tenancy** | initData, JWT, refresh rotation, memberships, onboarding | M2 |
| **E5 Catalog** | categories, suppliers, products, tiers, images, search | M3 |
| **E6 Inventory** | balances, movements, purchases, adjustments, low stock | M3 |
| **E7 Sales** | pricing engine, sale creation, snapshots, idempotency, POS UI | M4 |
| **E8 Payments** | cash/card, partial, multi, reversals, customer balance | M4 |
| **E9 Returns** | returns, refunds, settlement, stock restore | M5 |
| **E10 Notifications** | outbox, Celery, templates, bot, retry | M5 |
| **E11 Analytics** | summary, top products, stock value, dashboard | M6 |
| **E12 Hardening** | security audit, perf, backup drill, deploy, monitoring | M6 |

## Immediate next tasks (the order I recommend)

1. **M0-11 + M0-01** — you answer the 5 product questions and approve the docs. This unblocks
   everything and costs one conversation.
2. **M0-10** — install the toolchain. Without Git/Python/Node/Docker nothing from M1 can run.
   Docker + Postgres/Redis now run via Compose.
3. **M0-04/05/06** — three spikes, timeboxed to one day each. Their results decide two things:
   whether barcode scanning is viable in v0.1, and how honest we can be about offline.
4. **M1-01** — create the mono-repo skeleton (backend, frontend, deploy, .github).
5. **M1-02** — Docker Compose + `/health` + CI green on an empty test.

## Backlog grooming rules

- Every task names the business-rule IDs it satisfies.
- Every task lists the tests it must ship with.
- A task is `done` only when CI is green and the reviewer (not the author) approves.
- Blocked tasks state exactly what they wait for — no silent stalls.

## Known blockers

| Blocker | Impact | Unblock |
| --- | --- | --- |
| No Git on the machine | cannot version anything | resolved: Git 2.53 in WSL, repo initialised |
| `python` is the Store stub | cannot run Django | resolved: uv + Python 3.12.16 in WSL |
| No Docker | cannot run Postgres/Redis locally or build images | resolved: Docker 29.1.3 + Compose, stack healthy |
| Telegram bot token not yet created | blocks M2 | create a bot with @BotFather, store the token in `.env` only |
| No GitHub remote | CI workflow never executed | create the remote and push `main` |
