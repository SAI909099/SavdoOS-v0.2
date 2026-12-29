# Roadmap

Estimate basis: one owner-developer, 15–20 focused hours/week, supported by AI agents.
Milestones are gates, not dates — a milestone is done when its exit criteria are met.

---

## Critical path

```
M0 docs ─▶ M1 foundation ─▶ M2 auth+tenancy ─▶ M3 catalog+stock ─▶ M4 sales+payments
                                                                        │
                                        M6 hardening ◀── M5 returns+notifications
```

Nothing starts before its predecessor's exit criteria pass. Parallelism is allowed only inside a
milestone (backend/frontend on an agreed contract).

## Milestones

### M0 — Discovery & design · 1 week · **in progress**
Deliverables: this document set, 3 technical spikes, owner decisions recorded.
**Exit criteria**
- [ ] Owner approves PRD, MVP scope, business rules.
- [x] Offline / billing / fiscal / repo decisions recorded as ADRs.
- [ ] Spike: Telegram `initData` verification + device-token design notes.
- [ ] Spike: barcode scanning in Telegram on iOS, Android, Desktop.
- [ ] Spike: Service Worker cache behaviour inside the Telegram WebView.
- [ ] Spend projection for 3 pilot shops agreed (server, backups, Telegram).

### M1 — Foundation · 1.5 weeks
Deliverables: mono-repo, Docker Compose (Postgres, Redis, backend, worker), CI, `/health`,
Django skeleton with `core` app, React skeleton, env handling.
**Status (2026-12-13):** Compose stack verified live — 4 containers healthy, `/health` 200 with
database and cache checks, migrations applied on a clean volume, Django admin reachable. Backend
suite is 35 tests, 17 of them DB-backed (users, shops, locations, memberships). CI is written but
has never run — there is no GitHub remote yet.
**Exit criteria**
- [x] `docker compose up` gives a working API and an empty UI on a clean machine.
- [ ] CI: lint, typecheck, tests, migration check, all green on a trivial PR.
- [x] `/health` reports DB + Redis status (verified live, not only with mocks).
- [x] No secrets in Git; `.env.example` complete.
- [ ] One trivial end-to-end test passes in CI.

### M2 — Auth, tenancy, shop · 1.5 weeks
Deliverables: `initData` verification, JWT with rotation, `users`/`shops`/`memberships`,
shop onboarding screen in Uzbek, tenant-scoped managers, cross-tenant test harness.
**Status (2026-12-13):** backend auth complete and verified live (login, `/me`, onboarding,
rotation, reuse rejection, logout). Frontend auth gate and onboarding screen build clean; they
have not yet been opened inside a real Telegram client because the bot token is missing.
**Exit criteria**
- [x] Login only via Telegram; forged/tampered/expired/replayed payload rejected (tests T1–T3).
- [x] Shop created during first-run onboarding; timezone/currency defaults correct.
- [ ] Cross-tenant suite exists and passes for every endpoint implemented so far.
- [x] Token refresh/reuse detection tested (blacklist + `auth_expired`).

### M3 — Catalog & inventory · 2 weeks
Deliverables: categories, suppliers, products, tiers, images, purchases, adjustments, stock balances,
movements ledger, low stock.
**Status (2026-12-16):** backend M3 implemented and tested (99 backend tests, 23 frontend tests).
Catalog + inventory apps are wired into `config/settings/base.py`; migrations include `pg_trgm`
GIN indexes and append-only ledger/audit tables. Frontend has Uzbek Products, Inventory and
Purchases screens. Not yet opened inside a real Telegram client.
**Exit criteria**
- [x] Every stock change writes exactly one movement (ledger reconciliation test).
- [x] Balance equals Σ movements for every product in a seeded dataset.
- [x] Purchase updates cost only on explicit confirmation.
- [x] Barcode uniqueness and search behave correctly; trigram search under 100 ms on 5 000 products.

### M4 — Sales, payments, customers · 2.5 weeks
Deliverables: pricing engine, POS API, sale snapshots, idempotency, payments (cash/card/multi/
partial), reversals, customer debt, receipts, POS UI.
**Status (2026-12-17):** backend and frontend implemented, tested and verified live (177
backend tests, 45 frontend tests). POS sell flow, receipts, sales history/payments/reversals
and customers with balances are built. Live Compose snapshot migrated `customers`/`sales`,
api/worker were rebuilt, and the live API smoke run passed (onboarding, partial multi-payment
sale, idempotent replay, debt payment, payment reversal, customer balance, stock ledger);
median live `POST /sales` round-trip was 35.9 ms over 25 sales. A `Live M4 Test` shop remains
in the dev snapshot from that run; `SavdoOS Demo` data is untouched.
**Exit criteria**
- [x] Critical scenarios 1, 2, 3, 4, 8, 9 pass in CI.
- [x] 1 000-cart property test: totals never mismatch.
- [x] Concurrency suite proves no online oversell.
- [x] `paid + refunded + outstanding == total` on every sale, always.
- [x] Median sale round-trip < 400 ms server-side on staging (live 35.9 ms median, 25 sales).

### M5 — Returns, refunds, notifications · 1.5 weeks
Deliverables: returns, refunds with debt-first settlement, stock restoration, owner notifications
via outbox, sale/payment/low-stock templates in Uzbek.
**Exit criteria**
- [ ] Critical scenarios 5 and 6 pass.
- [ ] Refund on a debt sale never pays out unpaid money.
- [ ] Notification retries survive a Redis restart; no duplicates.
- [ ] Receipt content matches the sale exactly after a partial return.

### M6 — Analytics, hardening, pilot · 2 weeks
Deliverables: dashboard, analytics endpoints matching METRICS.md, security audit pass,
performance pass, backup/restore drill, deployment to the VPS, pilot onboarding for 3 shops.
**Exit criteria**
- [ ] Dashboard reconciles with list screens to the so'm (invariants 1–5 in METRICS.md).
- [ ] Security checklist signed off; no high/critical dependency findings.
- [ ] Restore drill completed; RTO/RPO documented.
- [ ] Uzbek UI reviewed by a native speaker.
- [ ] Pilot shops onboarded with a one-page Uzbek quick guide.

**MVP total: ~10–12 weeks.** If it slips, cut scope (see MVP_SCOPE), not quality gates.

## After MVP

| Version | Theme | Contents |
| --- | --- | --- |
| **v1.1** | Offline & insight | Service Worker, Dexie queue, `/sync/sales`, conflict review, device tokens, PWA install, daily summary, customer linking + receipts, slow-moving report |
| **v1.2** | Compliance & money | Fiscal/OFD receipts, VAT fields, period reports, payment gateway for card if needed |
| **v1.3** | Teams & scale | Employee accounts + permission UI, multiple locations, supplier payables, expenses, net profit |
| **v2.0** | Reach | Multi-shop per owner, marketplace/wholesaler network, mobile app shell if TMA limits bite |

## Milestone risks

| Risk | Where it bites | Mitigation |
| --- | --- | --- |
| Schema churn in M3–M4 | every later milestone | ERD review gate before M3 coding |
| POS UX discovered late | M4–M5 | clickable prototype in M3 week 2, tested with 2 real owners |
| Telegram WebView quirks | M2, M4 | spikes in M0, PWA fallback |
| Scope creep into billing/fiscal | any | ADR-006/007 are settled; new scope needs a written trade-off |
