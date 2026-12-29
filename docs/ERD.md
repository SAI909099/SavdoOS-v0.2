# ERD — Entity Relationship Diagram

v0.1 core. Support tables omitted for readability (outbox, audit, counters, idempotency).

```mermaid
erDiagram
    USERS ||--o{ MEMBERSHIPS : has
    SHOPS ||--o{ MEMBERSHIPS : grants
    SHOPS ||--o{ LOCATIONS : contains
    SHOPS ||--o{ CATEGORIES : owns
    SHOPS ||--o{ PRODUCTS : owns
    SHOPS ||--o{ SUPPLIERS : owns
    SHOPS ||--o{ CUSTOMERS : owns
    SHOPS ||--o{ SALES : records
    SHOPS ||--o{ PURCHASES : records
    SHOPS ||--o{ RETURNS : records

    CATEGORIES ||--o{ PRODUCTS : classifies
    PRODUCTS ||--o{ PRODUCT_PRICE_TIERS : has
    PRODUCTS ||--o{ STOCK_BALANCES : holds
    LOCATIONS ||--o{ STOCK_BALANCES : stores
    PRODUCTS ||--o{ STOCK_MOVEMENTS : moves

    SUPPLIERS ||--o{ PURCHASES : supplies
    PURCHASES ||--o{ PURCHASE_ITEMS : contains
    PURCHASES ||--o{ STOCK_MOVEMENTS : produces
    PURCHASE_ITEMS }o--|| PRODUCTS : refers

    CUSTOMERS ||--o{ SALES : buys
    SALES ||--o{ SALE_ITEMS : contains
    SALES ||--o{ PAYMENTS : receives
    SALES ||--o{ RETURNS : reversed_by
    SALE_ITEMS }o--|| PRODUCTS : refers
    SALE_ITEMS ||--o{ RETURN_ITEMS : returned_as
    RETURNS ||--o{ RETURN_ITEMS : contains
    RETURNS ||--o{ REFUNDS : settles

    USERS ||--o{ SALES : created_by
    USERS ||--o{ PAYMENTS : recorded_by
```

## Entity notes

### `products` — pack sizing
Each product has `pack_size` (integer `>= 1`, default `1`): the number of items inside one pack.
There is no separate units-of-measure entity or product unit field. Prices, tiers, stock and
purchase quantities are all per whole pack (`pachka`).

### `sale_items` — the immutable core
Holds `product_name`, `unit_name` (fixed pack label `pachka`), `pack_size`, `unit_price`, `unit_cost`, `pricing_mode`, `quantity`,
`discount_amount`, `line_total`, `returned_quantity`.
The `product_id` FK is for analytics and returns; **all display and profit maths use the snapshots.**
Deleting or editing a product must never change a historical sale. `quantity` and `returned_quantity`
are whole packs; `pack_size` is snapshotted at sale time so historical receipts stay accurate.

### `stock_movements` — the ledger
`type ∈ {initial, purchase, sale, return, adjustment}`, signed `quantity_delta`,
optional `reference_type`/`reference_id` pointing at the document that caused it.
Balance is a cache of this ledger and must always reconcile.

### `payments` vs `refunds` — direction
Payments are money the shop receives. Refunds are money the shop pays out.
A return can have a refund of `0` (full debt offset) — that is a valid, normal case.

### `returns` → `refunds` — separation
`returns` captures goods coming back and the value of those goods.
`refunds` captures the actual money movement, split by method (`cash`, `card`, `debt_offset`).
This split is what makes BR-RET-04 auditable.

### `customers.balance` — derived
A cached projection of `Σ(sale totals) − Σ(payments) − Σ(refunds credited)`. Recomputed inside
each financial transaction; verified against the ledger by an automated test.

## Cardinality summary

| Relationship | Cardinality |
| --- | --- |
| shop → products, customers, sales, purchases, returns | 1 : N |
| user ↔ shops | N : M via `memberships` (v0.1 enforced 1 : 1) |
| sale → sale_items, payments, returns | 1 : N |
| sale_item → return_items | 1 : N (total quantity bounded) |
| return → refunds | 1 : N (usually 1) |
| purchase → purchase_items | 1 : N |
| product → price_tiers | 1 : N |

## Future-proofing already present

- `locations` exists with a single default row → multi-location later without a schema rewrite.
- `memberships.role` exists → employee accounts later without touching `sales`.
- `sales.operation_id` exists → offline sync later without a migration.
- `sales.source` (`online`/`offline`) and `needs_review` exist → conflict review later.
- `sale_items.pricing_mode` exists → retail vs wholesale reporting later.
