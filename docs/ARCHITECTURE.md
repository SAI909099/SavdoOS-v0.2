# Architecture

Modular Django monolith + React SPA served as a Telegram Mini App / PWA.
Read this with [ARCHITECTURE_DECISIONS.md](ARCHITECTURE_DECISIONS.md).

---

## 1. Shape

```
Telegram Mini App (React/TS)  ─┐
                               ├─ HTTPS ─▶ Nginx ─▶ Gunicorn (Django) ─▶ PostgreSQL
Browser / PWA (same bundle)   ─┘                     │
                                                     ├─▶ Redis (cache + broker)
                                                     └─▶ Celery worker/beat ─▶ Telegram Bot API
```

- **One deployable backend.** No services, no queues other than Celery, no GraphQL.
- **One frontend bundle** that runs inside Telegram and as an installed PWA.
- **One database.** Tenant isolation is logical (`shop_id`), not physical.

## 2. Backend module boundaries

Django apps, each owning its own models, services and API:

| App | Owns | May import |
| --- | --- | --- |
| `core` | base models, managers, tenancy, errors, idempotency, audit | — |
| `accounts` | users, memberships, roles, permissions | `core` |
| `shops` | shops, locations, settings | `core`, `accounts` |
| `catalog` | categories, suppliers, products, tiers | `core`, `shops` |
| `inventory` | balances, movements, purchases, adjustments | `core`, `catalog` |
| `sales` | sales, sale items, pricing engine | `core`, `catalog`, `inventory`, `customers` |
| `payments` | payments, reversals, balances | `core`, `sales` |
| `customers` | customers, debt projection | `core` |
| `returns` | returns, refunds | `core`, `sales`, `inventory`, `payments` |
| `analytics` | read models, dashboard queries | read-only imports of others |
| `notifications` | outbox, templates, Celery tasks, bot | `core` |
| `telegram_auth` | initData validation, JWT issuance, device tokens | `core`, `accounts` |

**Hard rules**
- No cross-app writes through another app's models. Use a service function.
- `analytics` is read-only. It never mutates.
- Views and serializers contain no business logic — they validate, call a service, render.
- Only the owning app may write its tables.

## 3. Service layer

Business operations are functions in `<app>/services/`, e.g.:

```
sales/services/create_sale.py      create_sale(shop, actor, payload) -> Sale
sales/services/pricing.py          pure price resolution, no DB writes
payments/services/record_payment.py
returns/services/create_return.py  create_return(...) -> Return
inventory/services/adjust_stock.py
```

Requirements:
- One public function per business operation, explicit typed input/output.
- Opens its own transaction (`transaction.atomic`) and does all writes inside it.
- Raises domain errors from `core.errors`, which the API layer maps to HTTP codes.
- Idempotency and audit are applied here, not in views.

**Pricing engine is pure**: it takes product/tier/quantity/mode and returns price + mode, with no
database access. That makes it exhaustively unit-testable — which is where rounding bugs live.

## 4. Multi-tenancy

- `shop_id` on every business row, present in every unique/partial index.
- Request resolution: JWT → user → active membership → `request.shop`.
- A shop-scoped manager (`ShopScopedManager`) filters by `request.shop` by default; bypassing it
  requires an explicit `.unscoped()` and a code-review justification.
- Object fetch helper always filters by `shop_id`; misses return `404`.
- Cross-tenant test suite runs on every PR against every endpoint.

Not using Postgres RLS in v0.1 (ADR-009): it complicates migrations and hides scoping mistakes
behind a second layer. It remains an option for hardening once the app layer is proven.

## 5. Frontend structure

```
src/
├── app/            routes, providers, shell
├── features/       auth, catalog, pos, sales, payments, customers, returns, analytics
├── lib/            api client, tma sdk, money/format, i18n, errors
├── components/     shared UI primitives
├── stores/         cart, session
└── workers/        service worker, sync engine (v1.1)
```

Rules:
- TypeScript `strict`, no `any` in public APIs.
- TanStack Query owns server state; no duplicated server state in stores.
- Money is `string` in transit, formatted at the edge; never `number` arithmetic in the client for
  authoritative totals.
- Backend responses are authoritative: the client renders what it receives, it does not recompute
  totals.
- Every screen implements loading / empty / error / offline states.
- All strings go through i18n keys (`uz` default) — no literals in components.

## 6. Authentication flow

```
TMA opened → telegram.initData
  → POST /api/v1/auth/telegram { initData }
  → backend: HMAC check (bot token), auth_date freshness, replay cache
  → upsert user, ensure shop, issue JWT access (15 min) + refresh (14 days)
  → frontend stores tokens in memory + refresh in secure storage
  → (v1.1) issue long-lived device token for offline use
```

Refresh rotation with reuse detection. Logout revokes the refresh family.

## 7. Asynchronous work

| Task | Trigger |
| --- | --- |
| Send notification (outbox row) | Celery beat polls / task enqueued after commit |
| Daily summary | Celery beat, 23:59 Asia/Tashkent |
| Low-stock digest | Celery beat after stock-mutating operations |
| Image post-processing (resize) | on upload |

Hooks: `transaction.on_commit` enqueues tasks. No task depends on an open transaction.
Redis outage must degrade notifications only — never sales.

## 8. Offline readiness (built now, shipped v1.1)

Already in v0.1: `operation_id` on writes, idempotent endpoints, price/cost snapshots,
`sales.source`, `sales.needs_review`, `stock_conflicts` table definition.
v1.1 adds: Service Worker, Dexie queue, sync endpoint `/api/v1/sync/sales`, conflict review UI,
device token.

## 9. Environments

| Env | Purpose | Data |
| --- | --- | --- |
| local | development | seeded fixtures, no real data |
| staging | integration + Playwright | anonymised, reset on demand |
| production | pilot shops | real |

Config via environment variables only. `.env.example` documents every key. No secrets in Git.

## 10. What we deliberately do not have

Microservices, Kafka, GraphQL, k8s, event sourcing, CQRS, multi-region, feature flags SaaS,
custom auth, or a second database. Each was considered and rejected as premature for 1–50 shops.
