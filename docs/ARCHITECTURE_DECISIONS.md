# Architecture Decisions (ADR log)

One decision per entry. Status is `proposed`, `accepted`, `superseded` or `rejected`.
Adding an entry is cheap; changing an accepted one requires a new entry, never an edit.

---

## ADR-001 — Modular Django monolith
**Status:** accepted (M0) · **Deciders:** Architect, Owner

**Context.** One small team, one owner, a database-heavy domain with strong transactional
invariants across sales, stock and payments.

**Decision.** Single Django project with domain apps and a service layer. One deployable unit.

**Consequences.** Transactions across domains are trivial; refactoring boundaries is cheap;
the module graph must be enforced by review. Scaling is vertical first, then read replicas.

---

## ADR-002 — Tenant = shop, access via membership
**Status:** accepted (M0)

**Context.** The spec says "one shop per owner initially" but also "many independent shops" and
"employees later".

**Decision.** `shops` is the tenant root. Access is always through `memberships(user, shop, role)`.
v0.1 creates one `owner` membership per user; nothing in the schema or queries assumes 1:1.

**Consequences.** Employee accounts and multi-location are additive changes, not migrations of
every table. Slightly more joins on every request; cached in the request context.

---

## ADR-003 — Money as `NUMERIC(14,2)`, integer so'm in practice
**Status:** accepted (M0)

**Context.** UZS has no circulating subunits; prices are whole numbers, but percentage discounts
and per-unit wholesale costs produce fractions mid-calculation.

**Decision.** Store `NUMERIC(14,2)`; compute with `Decimal`; quantize with `ROUND_HALF_UP` to whole
so'm when persisting totals; never display decimals.

**Consequences.** No float error anywhere; one documented rounding point (BR-MON-03/04);
unit prices may legitimately carry `.00` or `.50` internally.

**Rejected alternatives.** `BIGINT` minor units (no natural subunit for UZS), `FLOAT` (unacceptable),
integer so'm only (loses fractional unit costs).

---

## ADR-004 — Manual cost snapshot, no FIFO or weighted average
**Status:** accepted (M0)

**Context.** The spec requires "gross profit using the actual manually confirmed cost snapshot".
Real shops here rarely maintain purchase batches.

**Decision.** `sale_items.unit_cost` is the confirmed cost at sale time, defaulting from
`product.cost_price`, editable per line by a permitted user. No costing engine.

**Consequences.** Profit is only as accurate as the owner's cost input → mitigated by the
cost-coverage metric and a visible warning, never by pretending the number is exact.
FIFO can be added later as an optional valuation mode without changing sales.

---

## ADR-005 — Online-first, offline-tolerant; offline ships in v1.1
**Status:** accepted (M0) · **Owner approval:** yes

**Context.** Telegram `initData` expires (minutes), JWTs are short-lived, and a Mini App is a web
page that cannot load without network. Full offline inside Telegram is not reliable.

**Decision.** v0.1 requires connectivity. The schema and API are built offline-ready now
(`operation_id`, idempotency, snapshots, `source`, `needs_review`, `stock_conflicts`).
v1.1 adds Service Worker, Dexie queue, sync endpoint, device tokens and conflict review, targeting
an installable PWA as the offline-capable surface.

**Consequences.** The MVP ships weeks earlier and the offline work is additive, not a rewrite.
Honest limitation documented for the owner: offline POS inside Telegram is best-effort, the PWA is
the reliable path.

**Rejected alternative.** Building offline into v0.1 (+3–4 weeks, high risk, device-token auth
required before the POS even works).

---

## ADR-006 — No subscription plans in v1
**Status:** accepted (M0) · **Owner approval:** yes

**Context.** The brief mentions Free/Pro/Business, but no provider, limits, trial rules or billing
flow are defined, and Uzbekistan billing (Payme/Click) requires a registered entity and a merchant
contract.

**Decision.** Remove subscription concepts from the v1 data model, API and UI. Shops are onboarded
manually by the owner during the pilot. Billing becomes a separate product area when there is
demand and a legal entity ready.

**Consequences.** Less schema, less UI, no webhook/dunning surface. If billing returns, it is an
additive module (`billing` app + `subscriptions` table), not a redesign.

---

## ADR-007 — Internal receipts in v0.1, fiscal integration later
**Status:** accepted (M0) · **Owner approval:** yes

**Context.** Uzbek fiscal requirements (OFD / virtual cash register, VAT reporting) involve external
providers, contracts and device registration.

**Decision.** v0.1 issues an internal, clearly non-fiscal receipt (shop name, items, totals, payment
split, timestamp). Fiscal integration is planned as v1.2 with an accountant's input.

**Consequences.** Pilot must be run with shops aware the receipt is not a fiscal document. The
receipt renderer is designed with a provider adapter seam so an OFD client can be attached later.
**Risk owner:** human owner — legal exposure is a business decision, not a code decision.

---

## ADR-008 — Offline oversell is accepted and flagged, never rejected silently
**Status:** accepted (M0, applies to v1.1)

**Context.** Two offline devices can both sell the last item. Rejecting the second sale at sync
destroys a real, completed customer interaction.

**Decision.** The server accepts the offline sale, allows the balance to go negative, writes a
`stock_conflict` row, sets `sale.needs_review = true`, and surfaces it in a review queue.
Online sales still block negative stock (BR-INV-04).

**Consequences.** Two different stock policies exist in one system — deliberate, documented, and
tested. The owner must see the conflict; silence is a P0 bug.

---

## ADR-009 — Application-level tenancy, no RLS in v0.1
**Status:** accepted (M0)

**Decision.** Enforce tenancy with shop-scoped managers, explicit membership resolution and a
cross-tenant test suite. Postgres RLS is deferred as optional hardening.

**Consequences.** One enforcement layer to reason about; requires discipline and tests.
RLS can be layered later without schema change (`shop_id` is already everywhere).

---

## ADR-010 — Append-only ledgers for money and stock
**Status:** accepted (M0)

**Decision.** `stock_movements`, `payments`, `refunds`, `audit_log` are append-only. Corrections are
new reversing rows. Balances are derived caches, recomputable from the ledger.

**Consequences.** Full audit trail, safe reconciliation, no "where did the stock go" mysteries.
Cost: storage grows forever (acceptable at this scale) and services must never UPDATE these tables.

---

## ADR-011 — Per-shop document counters with row locks
**Status:** accepted (M0)

**Decision.** `document_counters(shop_id, doc_type, year)` incremented under `SELECT FOR UPDATE`
inside the creating transaction. Format `S-2026-000123`.

**Consequences.** Gap-free, human-readable numbers, serialised per shop (a few ms per sale —
invisible at this scale). Rejected: global sequences (leak volume), UUID-only numbers (unreadable).

---

## ADR-012 — UUID v4 primary keys
**Status:** accepted (M0)

**Decision.** UUIDv4 generated in the application, so IDs exist before insert (needed for offline
operation IDs and idempotency keys). UUIDv7 may replace it later for index locality without a
data migration if introduced at the start of a table's life.

**Consequences.** Slightly larger indexes than bigint; irrelevant at pilot scale, valuable for
offline safety.

---

## ADR-013 — Custom user model keyed by Telegram ID
**Status:** accepted (M1)

**Context.** Authentication is Telegram `initData`; there is no username or email. Django's default
`User` requires a unique username, and adding `telegram_id` later would force a table swap after
real shops already have data.

**Decision.** `accounts.User` owns the identity: UUID primary key, unique nullable `telegram_id`,
optional phone, unusable password by default. `USERNAME_FIELD = "telegram_id"`; password login is
only for Django admin. `Membership` lives in `accounts`, `Shop`/`Location` in `shops`; the
membership FK is a second migration so the two app dependency graphs stay acyclic.

**Consequences.** One identity table from day one, and admin can mint a superuser without a
Telegram account. Adding phone or email login later is additive. A user without `telegram_id`
cannot be produced by the login flow, which is intentional.

---

## ADR-013 — Custom user model keyed by Telegram ID
**Status:** accepted (M1)

**Context.** Authentication is Telegram initData; there is no username or email. Django's default
User requires a unique username, and adding 	elegram_id later would force a table swap after
real shops already have data.

**Decision.** ccounts.User owns the identity: UUID primary key, unique nullable 	elegram_id,
optional phone, unusable password by default. USERNAME_FIELD = " telegram_id\;
