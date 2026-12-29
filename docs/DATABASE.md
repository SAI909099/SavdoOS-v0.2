# Database Design

PostgreSQL 16 · UUID primary keys · UTC timestamps · `NUMERIC` money and quantities.

---

## 1. Conventions

| Concern | Decision |
| --- | --- |
| Primary keys | `UUID` (`uuid4`, generated in app to keep IDs available before insert) |
| Timestamps | `created_at`, `updated_at` as `timestamptz`, UTC, server default `now()` |
| Money | `NUMERIC(14,2)`; max ≈ 99 999 999 999 999.99 so'm |
| Quantities | Whole packs (`pachka`); stored as `NUMERIC(14,3)` for schema compatibility, enforced whole in services/serializers |
| Enums | Django `TextChoices` stored as `varchar` + `CHECK` constraint (not PG enums — easier to migrate) |
| Soft delete | `is_archived` on catalog entities; **no** soft delete on financial rows (they are immutable) |
| Tenant column | `shop_id` on every business table, indexed, always part of composite indexes |
| Naming | tables `snake_case` plural, FKs `<entity>_id`, indexes `ix_<table>_<cols>` |
| Money math | Python `Decimal`; DB `CHECK` constraints where the invariant is expressible |

## 2. Core tables

### Identity and tenancy
| Table | Purpose | Key constraints |
| --- | --- | --- |
| `users` | Telegram identity + profile | `telegram_id` unique nullable; `phone` nullable |
| `shops` | Tenant root | `owner_id` FK; `timezone` default `Asia/Tashkent`; `currency` default `UZS` |
| `memberships` | user ↔ shop with role | unique `(shop_id, user_id)`; `role` in `owner, manager, cashier` |
| `locations` | Stock location | unique `(shop_id, name)`; exactly one `is_default` per shop in v0.1 |

### Catalog
| Table | Purpose | Key constraints |
| --- | --- | --- |
| `categories` | Flat categories | unique `(shop_id, lower(name))` |
| `products` | Sellable items | partial unique `(shop_id, sku)` and `(shop_id, barcode)` where not null; `cost_price >= 0`, `retail_price >= 0`; `pack_size >= 1` (default 1, number of items inside one pack) |
| `product_price_tiers` | Pack quantity breakpoints | unique `(product_id, min_quantity)`; `min_quantity > 1` (1 is base price), whole packs |
| `suppliers` | Purchase counterparties | unique `(shop_id, lower(name))` |

### Inventory
| Table | Purpose | Key constraints |
| --- | --- | --- |
| `stock_balances` | Current quantity | unique `(location_id, product_id)`; `quantity` may go negative only with a conflict flag |
| `stock_movements` | Append-only ledger | `quantity_delta <> 0`; `type` enum; `reason_code` required for `adjustment`; `reference_type/reference_id` |
| `purchases` | Goods in | number per shop/year |
| `purchase_items` | Purchase lines | `quantity > 0`, `unit_cost >= 0` |

### Sales
| Table | Purpose | Key constraints |
| --- | --- | --- |
| `sales` | Sale header | unique `(shop_id, operation_id)`; unique `(shop_id, number)`; `paid_amount + refunded_amount <= total_amount`; `total_amount >= 0` |
| `sale_items` | Immutable snapshots | `quantity > 0` (whole packs); `pack_size >= 1`; `returned_quantity <= quantity`; snapshots non-null; `unit_name` snapshot is `pachka` |
| `payments` | Money in | `amount > 0`; `reversal_of_id` self-FK unique |
| `returns` | Goods back | number per shop/year; `status` |
| `return_items` | Return lines | FK to `sale_items`; `quantity <= sold - returned` enforced in service + trigger |
| `refunds` | Money out | `amount > 0`; `method` in `cash, card, debt_offset` |

### Support
| Table | Purpose |
| --- | --- |
| `customers` | Buyer profiles, unique `(shop_id, phone)` when phone is non-empty; `telegram_id`, `telegram_username`, `telegram_linked_at` link the customer bot; unique `(shop_id, telegram_id)` |
| `customer_bot_events` | Customer bot Start/contact/receipt log for the web app (`kind`, `status`, `customer`, `sale`, `telegram_*`, `message`, `error`) |
| `notifications_outbox` | Planned queued messages: `status`, `attempts`, `next_attempt_at`, `dedupe_key` unique |
| `audit_log` | Append-only actor/action/before/after |
| `document_counters` | Per-shop, per-type, per-year counter row (locked with `SELECT FOR UPDATE`) |
| `idempotency_records` | `(shop_id, key)` unique → stored response status + body hash |
| `stock_conflicts` | v1.1: offline oversell review queue |

## 3. Invariants and where they are enforced

| Invariant | DB | Service | Test |
| --- | --- | --- | --- |
| No negative online stock | `CHECK quantity >= 0` on an online-safe path | `SELECT FOR UPDATE` + validation | concurrency test |
| Movement without balance change | — | single transaction | ledger reconciliation test |
| Payment ≤ outstanding | — | service (needs multi-row state) | unit + API |
| Return ≤ sold − returned | `CHECK returned_quantity <= quantity` | service lock on sale item | unit + API |
| Refund ≤ paid | — | service | unit + API |
| Tenancy | FK + composite indexes | shop-scoped manager | cross-tenant suite |
| Snapshot immutability | no UPDATE grants on immutable columns | serializer excludes them | API test |

## 4. Indexing strategy

| Index | Reason |
| --- | --- |
| `sales (shop_id, created_at DESC)` | history, dashboard period scans |
| `sales (shop_id, customer_id, created_at DESC)` | customer purchase history |
| `sale_items (sale_id)`, `sale_items (product_id)` | joins, product analytics |
| `stock_movements (shop_id, product_id, created_at DESC)` | movement history per product |
| `stock_movements (shop_id, reference_type, reference_id)` | traceability from a sale |
| `products (shop_id) WHERE is_archived = false` | catalog list |
| `products (shop_id, barcode)` unique partial | scan lookup |
| GIN `pg_trgm` on `products.name` | fast prefix/fuzzy search |
| `payments (shop_id, sale_id)`, `payments (shop_id, created_at DESC)` | balances, history |
| `notifications_outbox (status, next_attempt_at)` | worker polling |
| `audit_log (shop_id, created_at DESC)` | review screens |

Rule: no index without a query that uses it. Review with `EXPLAIN` before adding.

## 5. Transaction boundaries

- **Create sale:** lock document counter → lock balances (ascending `product_id`) → insert sale,
  items, movements, balance updates, initial payments, outbox rows → commit. One transaction.
- **Payment:** lock sale row → validate outstanding → insert payment → outbox → commit.
- **Return:** lock sale + sale items → validate remaining quantities → insert return, items, refund
  allocation, movements, balance restore → update sale status → commit.
- **Reversal:** lock payment + sale → validate → insert reversing payment → commit.
- Celery tasks never open the business transaction; they consume the outbox after commit.

## 6. Document numbering

`document_counters (shop_id, doc_type, year)` → `next_value` incremented under `SELECT FOR UPDATE`
inside the creating transaction. Format `S-2026-000123`, `P-2026-000045`, `R-2026-000007`.
Gap-free by design; no gaps on rollback because the increment rolls back too.

## 7. Data retention and deletion

- Financial and inventory rows: **never deleted**. Shops are deactivated, not dropped.
- A shop's data may be deleted only via a documented, audited "shop deletion" procedure that
  archives a full export first.
- Backup: nightly `pg_dump`, 7 daily + 4 weekly copies, one offsite target, restore drilled at M6.

## 8. Migration rules

1. Migrations are reviewed by the Architecture + Data role, never self-approved.
2. Destructive migrations (drop column/table) require a two-step release: stop writing, then drop.
3. Every migration that touches money or stock columns ships with a data-integrity test.
4. No data migration runs automatically in production without a dry run on a restored copy.
