# Business Rules

Every rule is testable. Backend and QA treat this file as the contract.
IDs are stable; cite them in code comments, tests and PR descriptions.

Legend: **MUST** = invariant, violation is a bug. **SHOULD** = default, deviation needs an ADR.

---

## A. Money and rounding

- **BR-MON-01** All money is `NUMERIC(14,2)`. All arithmetic uses Python `Decimal`. Floats are forbidden in money paths.
- **BR-MON-02** UZS has no subunits in practice: every persisted total is a whole number of so'm. Values are quantized with `ROUND_HALF_UP` at the moment of persistence, not at display time.
- **BR-MON-03** Percentage discounts are computed on the discounted base, then rounded `ROUND_HALF_UP` to 2 decimals: `discount = round(base * pct / 100, 2)`.
- **BR-MON-04** A discount can never make a line or a sale negative. `discount_amount <= base` MUST be enforced.
- **BR-MON-05** Quantities are **whole packs** (`pachka`) and are persisted as `NUMERIC(14,3)` only for schema compatibility. Every sale, purchase, adjustment and return quantity MUST be a positive whole number of packs (signed whole, non-zero for stock adjustments); fractional, zero (where positive is required), negative (where signed is not allowed) or non-numeric values are rejected with `422 invalid_quantity`. Products have no measurement-unit selection: there is no `Unit` model or unit API, and onboarding creates no default units. Each product has `pack_size >= 1` (default `1`), the number of items inside one pack. All prices, tiers, stock balances, movements, purchases and returns are expressed per pack; the pack label is exactly `pachka`. Money and quantity never share a field type.
- **BR-MON-06** The backend recomputes every total. Any client-supplied total is ignored and logged as a mismatch event.

## B. Pricing

- **BR-PRC-01** Each product has exactly one `cost_price`, `retail_price`, `wholesale_price`, all per whole pack (`pachka`).
- **BR-PRC-02** Price resolution for a line, in priority order:
  1. `custom` — explicit value, requires permission `sale.custom_price`;
  2. `tier` — highest tier whose `min_quantity <= line quantity` (fallback `wholesale_price` if none);
  3. `wholesale` — `wholesale_price`;
  4. `retail` — `retail_price` (default).
- **BR-PRC-03** Tiers are evaluated **per line**, on that line's whole-pack quantity only; `min_quantity` is a whole-pack threshold (`>= 2`). Cart-wide tiering is explicitly not supported.
- **BR-PRC-04** The resolved `pricing_mode` MUST be stored on the sale item, so the receipt and the audit can explain the price.
- **BR-PRC-05** Selling below `cost_price` is allowed but MUST be logged in `audit_log` with actor, product and delta. (Open question Q2 — default accepted.)
- **BR-PRC-06** Price changes affect future sales only. They never modify existing sale items.
- **BR-PRC-07** A product with no `retail_price` cannot be sold retail; the API returns `price_missing`.

## C. Sales

- **BR-SAL-01** A sale is created in one database transaction and is immutable once `completed`.
- **BR-SAL-02** Sale creation requires a client `operation_id` (UUID). Unique per `(shop, operation_id)`. A repeat returns the original result with `200`, applies no side effects.
- **BR-SAL-03** A sale with `total_amount > paid_amount` MUST have a `customer`. Otherwise `customer_required`.
- **BR-SAL-04** Every sale item stores snapshots: `product_name`, `unit_name` (pack label `pachka`), `pack_size`, `unit_price`, `unit_cost`, `pricing_mode`. These are never updated.
- **BR-SAL-05** `total_amount = sum(line_total) - line_discounts - sale_discount`, floored at 0.
- **BR-SAL-06** `paid_amount <= total_amount` at creation unless a future store-credit feature exists (`overpayment_rejected`).
- **BR-SAL-07** Sale numbers are per shop, per year, gap-free, generated under a row lock: `S-2026-000123`.
- **BR-SAL-08** Completed sales cannot be deleted or edited. Corrections happen through returns and payment reversals only.
- **BR-SAL-09** A sale must contain at least one line with a positive whole-pack `quantity` (`quantity > 0`).

## D. Inventory

- **BR-INV-01** Every stock change writes exactly one `stock_movement` row with a signed whole-pack `quantity_delta`.
- **BR-INV-02** Balance and movement are written in the same transaction. No movement exists without a balance update.
- **BR-INV-03** `stock_movement` is append-only: no UPDATE, no DELETE, enforced in the service layer and by DB permissions where practical.
- **BR-INV-04** Online sales MUST NOT take stock below 0. Enforcement uses `SELECT ... FOR UPDATE` on the balance row, in ascending `product_id` order to avoid deadlocks.
- **BR-INV-05** Offline sales (v1.1) MAY take stock below 0, but MUST create a `stock_conflict` record and set `sale.needs_review = true`. The sale is never rewritten.
- **BR-INV-06** A purchase increases stock at the purchased whole-pack quantity and records the per-pack `unit_cost`. It updates `product.cost_price` only when the user confirms "update cost".
- **BR-INV-07** A stock adjustment requires a non-zero whole-pack `quantity_delta` and a `reason_code` from a fixed list (`damage`, `loss`, `found`, `recount`, `expired`, `other`) plus optional note.
- **BR-INV-08** Low stock means `stock_balance.quantity <= product.min_stock`, evaluated when `min_stock > 0`.
- **BR-INV-09** Stock is per `(location, product)`. v0.1 uses one default location per shop.
- **BR-INV-10** Returning goods restores stock exactly once, linked to the return record. A second return beyond the sold quantity is rejected.
- **BR-INV-11** Creating a product may include an optional `initial_quantity` in whole packs (`>= 0`). A positive value writes one `initial` stock movement and updates the default location balance in the product-creation transaction. `0` creates no movement. Invalid, fractional or negative starting quantities are rejected with `422 invalid_quantity` and create no product, balance or movement.

## E. Payments

- **BR-PAY-01** Payments are append-only. A mistake is fixed with a reversing payment, never an edit.
- **BR-PAY-02** `outstanding = total_amount - paid_amount - refunded_amount`, never below 0.
- **BR-PAY-03** A payment cannot exceed the current outstanding amount (`payment_exceeds_outstanding`).
- **BR-PAY-04** A reversal requires permission `payment.reverse` and a reason. It creates a new row with `reversal_of_id`.
- **BR-PAY-05** A reversal is rejected if it would make `outstanding` negative; the user is directed to the return flow instead.
- **BR-PAY-06** A payment records `method` (`cash`, `card`) only. No card gateway exists in v0.1.
- **BR-PAY-07** `paid_at` is server time. Backdating is not permitted in v0.1.
- **BR-PAY-08** Payment creation accepts an `operation_id` and is idempotent.

## F. Returns and refunds

- **BR-RET-01** A return is a separate record referencing an original sale; a refund is a separate record referencing a return.
- **BR-RET-02** `return_quantity <= sold_quantity - already_returned_quantity` per sale line in whole packs (`return_exceeds_sold`).
- **BR-RET-03** A return requires a `reason_code` (`defective`, `wrong_item`, `not_needed`, `damaged`, `other`) plus optional note.
- **BR-RET-04** Settlement on a return of value `R`, given outstanding `O` and refundable paid `P`:
  - `debt_offset = min(R, O)`
  - `refundable = min(R - debt_offset, P)`
  - Only `refundable` may be paid out in cash/card. The split is stored explicitly.
- **BR-RET-05** A refund can never exceed the refundable amount (`refund_exceeds_paid`).
- **BR-RET-06** Returns restore stock only when the item is physically back. Partial returns restore only the returned quantity.
- **BR-RET-07** Return items carry the original `unit_cost` snapshot so gross profit reverses correctly.
- **BR-RET-08** A fully returned sale moves to status `returned`; partially returned to `returned_partially`.
- **BR-RET-09** Returns reverse revenue, not cost of goods only. Both sides are booked.

## G. Customers and debt

- **BR-CUS-01** A non-empty `phone` is unique per shop and normalised to `+998XXXXXXXXX`. Bot-created customers may have a blank phone until they share contact.
- **BR-CUS-02** Customer debt is derived from financial records (sales, payments, refunds), never stored as an editable number.
- **BR-CUS-03** A cached `balance` may exist for performance but MUST be recomputable and verified by a test.
- **BR-CUS-04** Deleting a customer with history is forbidden; archive only.
- **BR-CUS-05** Pressing Start in the customer bot creates (or reuses) a shop-scoped customer linked by `telegram_id`, visible in `Mijozlar`. A later shared contact links the existing customer with that phone; an unused Start placeholder is archived, never deleted.
- **BR-CUS-06** A `telegram_id` is unique per shop; one Telegram account cannot link to two customers in the same shop.

## H. Tenancy and authorisation

- **BR-TEN-01** Every business table carries `shop_id` except `user` and global reference data.
- **BR-TEN-02** Every query is scoped through a shop-aware manager or service. `shop_id` from the request is validated against the caller's membership.
- **BR-TEN-03** Accessing another shop's object returns `404` (not `403`) to avoid resource enumeration.
- **BR-TEN-04** Permissions are checked server-side on every mutating endpoint. UI hiding is not a control.
- **BR-TEN-05** A Telegram `telegram_id` maps to one user; a user maps to one shop in v0.1 (model supports many).

## I. History and audit

- **BR-HIS-01** Sale item snapshots are the historical truth, not the current product row.
- **BR-HIS-02** `audit_log` records: sale created, discount above threshold, below-cost sale, stock adjustment, purchase, payment reversal, refund, price change, archive/unarchive, auth events.
- **BR-HIS-03** Audit rows are append-only and include `actor_id`, `action`, `entity`, `before`, `after`, `created_at`.
- **BR-HIS-04** Analytics read snapshots and ledgers, never recompute from current product data.

## J. Notifications

- **BR-NOT-01** Notifications are queued in an outbox table inside the same transaction as the business event.
- **BR-NOT-02** Delivery is at-least-once with a `dedupe_key`; duplicates are suppressed.
- **BR-NOT-03** Retries use exponential backoff with a cap; permanently failed rows stay `failed` and visible.
- **BR-NOT-04** A customer receives messages only after linking and explicit consent.
- **BR-NOT-05** Notification failure never rolls back a completed sale or payment.
- **BR-NOT-06** The customer bot uses its own `CUSTOMER_BOT_TOKEN` (separate from the owner Mini App token). When a sale is created for a customer linked to Telegram, the bot sends the receipt text derived from `GET /sales/{id}/receipt` after commit; one successful receipt per sale, with failures logged as a visible bot event.

## K. Offline (v1.1, designed now)

- **BR-OFF-01** Every offline operation carries a UUID `operation_id`.
- **BR-OFF-02** Sync is idempotent per `(shop, operation_id)`; replays return the stored result.
- **BR-OFF-03** Sync responses are per operation: `applied`, `duplicate`, `rejected`, `conflict`.
- **BR-OFF-04** Completed transactions are never silently rewritten during sync.
- **BR-OFF-05** Offline pricing uses the client-cached catalog, but the server revalidates prices and flags material drift in the response.
- **BR-OFF-06** Server-side validation always applies during sync; a rejected operation stays on the device with a visible reason.
