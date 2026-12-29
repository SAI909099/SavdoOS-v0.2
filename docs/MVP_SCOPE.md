# MVP Scope — v0.1

Rule: if it is not on this page, it is not in the MVP. Anything added must remove something else.

---

## In scope

### Shop & access
- Telegram `initData` login, JWT access + refresh, shop creation, shop settings (name, timezone)
- Role model exists in the schema (`owner`); UI exposes owner only
- Tenant scoping on every endpoint

### Catalog
- Categories (flat, per shop)
- Products: name, SKU, barcode, category, **pack size (number of items inside one pack, default 1)**, cost price, retail price, wholesale price, min stock, image, archive; prices and minimum stock are per pack. There is no unit-of-measure field or unit catalog.
- Adding a product may include an initial whole-pack quantity, recorded as an `initial` stock movement; product cards show current pack stock.
- Quantity-based wholesale tiers per product (thresholds in whole packs)
- All quantities (sales, purchases, adjustments, returns, stock) are whole packs labelled `pachka`; fractional quantities are rejected
- Search by name (trigram), exact scan by barcode

### Inventory
- Stock balance per product
- Append-only stock movement ledger (`purchase`, `sale`, `return`, `adjustment`, `initial`)
- Purchases: supplier, items, whole-pack quantity, per-pack unit cost → increases stock, updates product cost if confirmed
- Manual adjustments with a required reason code
- Low-stock list (`quantity <= min_stock`)

### Sales (POS)
- Three-step Kassa: **1)** choose products and whole-pack quantities, **2)** review applied
  discounts and take payment, **3)** choose a customer or continue without one
- Kassa sells at the per-pack retail price; the API pricing engine still supports
  `retail`, `wholesale`, `tier`, `custom` for other clients
- Per-line discount (amount or percent) stays in the cart; the former sale-level discount input
  is not shown in Kassa
- Customer optional for fully paid sales, **required** when a sale creates debt
- Sale item snapshots: product name, fixed pack label (`pachka`), pack size, price per pack, cost per pack, pricing mode
- Idempotent sale creation via client `operation_id`
- Receipt (internal, non-fiscal) rendered in the app and printable/exportable

### Payments
- Cash and card; multiple payments per sale; partial payment
- Outstanding balance per sale and per customer
- Payment reversal (creates a reversing record, never deletes)
- Payment history per sale and per customer

### Customers
- Profile: name, phone, note, archive
- Purchase history, outstanding debt, payment history
- Unique phone per shop

### Returns & refunds
- Full and partial returns per sale line, with reason
- Return quantity capped by (sold − already returned)
- Stock restored exactly once
- Cost snapshot reversal included in profit calculations
- Refund settles debt first; only paid amount can be refunded cash/card
- Return and refund are separate records

### Notifications
- Owner: new sale, payment received, low stock
- Outbox-based queue with retry and dedupe keys
- Deep link from notification to the relevant object

### Analytics
- Revenue, sales count, gross profit (+ cost coverage %), cash received, card received, receivables
- Top products by quantity and by revenue
- Stock value at cost and at retail
- Low-stock list
- Date range filter with Tashkent day boundaries

---

## Out of scope (and when)

| Item | Target |
| --- | --- |
| Offline sale queue, Service Worker, conflict review UI | v1.1 — schema/API hooks built in v0.1 |
| Daily summary, customer Telegram linking, customer receipts | v1.1 |
| Slow-moving products, retail vs wholesale comparison | v1.1 |
| Subscriptions, plans, limits, billing (Payme/Click) | **removed** — no plans in v1 (ADR-006) |
| Fiscal receipts, OFD / virtual cash register, VAT reporting | v1.2 — internal receipts now (ADR-007) |
| Employee accounts and permission UI | v1.3 |
| Multiple locations | v1.3 (column exists, one default row used) |
| Supplier payables, purchase returns | v1.3 |
| Expenses module, net profit | v1.3 |
| Store credit / overpayment balance | not planned |
| Scheduled installment contracts | not planned |
| Multi-currency | not planned |

---

## MVP acceptance gate

v0.1 is releasable when all of the following hold:

1. All ten critical scenarios in [TEST_PLAN.md](TEST_PLAN.md) pass in CI.
2. Cross-tenant suite passes (no shop can read another shop's data).
3. A sale, a partial payment, a return and a refund reconcile exactly in the dashboard.
4. Backup → restore drill completed on the target server.
5. Uzbek UI reviewed by a native speaker; no untranslated strings.
6. Security checklist in [SECURITY.md](SECURITY.md) signed off.
