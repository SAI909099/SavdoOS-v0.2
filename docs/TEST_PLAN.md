# Test Plan

Correctness of money and stock is the product. Testing is not a phase; it is the gate.

---

## 1. Shape of the suite

| Layer | Tool | Scope | Target |
| --- | --- | --- | --- |
| Unit | Pytest | pure functions: pricing, rounding, refund allocation, formatters | 100% of `pricing` and money helpers |
| Service | Pytest + DB | transactions, locks, invariants, idempotency | every service function |
| API | Pytest + DRF client | auth, tenancy, validation, error codes, pagination | every endpoint |
| Cross-tenant | Pytest (parametrised) | every endpoint × shop B → 404 | 100% of endpoints |
| Concurrency | Pytest + threads/`TransactionTestCase` | oversell, double refund, parallel payments | the 5 race cases below |
| Frontend unit | Vitest + Testing Library | cart maths display, form validation, formatting | critical components |
| E2E | Playwright | login → sell → pay → return → dashboard reconcile | 6 golden paths |
| Security | Pytest + ZAP baseline (manual) | auth bypass, IDOR, XSS payloads, upload abuse | per release |

Coverage rule: no percentage target on the whole codebase; **90%+ on `services/` and
`pricing/`**, because that is where money is decided.

## 2. The ten mandatory scenarios (from the brief)

| # | Scenario | Assertion |
| --- | --- | --- |
| 1 | Completed sale decreases stock | one movement, balance −qty, exactly once |
| 2 | Duplicate sale request | one sale, one movement, second call `dedupe: true` |
| 3 | Partial payment | `outstanding == total − paid`, exact to the so'm |
| 4 | Multiple payments | balance decreases correctly, overpayment rejected |
| 5 | Item cannot be returned twice | second return → `return_exceeds_sold` |
| 6 | Refund cannot exceed eligible amount | `refund_exceeds_paid` |
| 7 | Shop cannot access another shop's data | `404` on every resource type |
| 8 | Sale preserves historical snapshots | edit product afterwards → sale unchanged |
| 9 | Concurrent sales cannot oversell online | exactly one of two parallel sales succeeds |
| 10 | Offline sync handles duplicate operation IDs | v1.1: replay applies once |

## 3. Additional financial cases (must exist)

1. **Refund on a debt sale** offsets debt first; cash refund only for the paid portion (BR-RET-04).
2. **Return of a partially paid sale** does not create free money.
3. **Discount rounding**: 5% of 499 999 → exact expected value; line and sale discounts stack
   without going negative.
4. **Tier boundary**: quantity exactly at `min_quantity` uses the tier, one below does not.
5. **Below-cost sale** is allowed and audited.
6. **Sale total = Σ lines − discounts**, verified on 1 000 randomised carts (property-style test).
7. **Gross profit** equals revenue − cost snapshot, and reverses on return.
8. **Payment reversal** cannot push outstanding negative.
9. **Zero, negative and fractional-pack quantities** lines rejected: sales, purchases and adjustments
   only accept whole packs; fractional (`"0.1"`, `"1.500"`, `"2.333"`), zero and (for positive
   quantities) negative values return `422 invalid_quantity` with no stock/sale writes.
10. **Customer required** when `paid < total`.
11. **Pack size** (`pack_size >= 1`, default `1`) validated on create/update (`422 invalid_quantity`);
    `SaleItem.pack_size` snapshots the value at sale time and is unaffected by later product changes.
12. **Whole-pack tier boundary**: tier applies at exact whole-pack `min_quantity`; one pack below falls back.
13. **Pack-only catalog**: `/api/v1/units` is absent (`404`); product payloads contain no `unit` or
    `unit_id`; onboarding creates no measurement units; the product UI has no unit-of-measure
    control and labels pack size as the number of items inside one pack.
14. **Product opening stock**: creating a product with `initial_quantity` writes one `initial`
    movement and the balance in the same transaction; zero creates no movement; fractional,
    negative or non-numeric stock is rejected with `422 invalid_quantity` and rolls back the
    product. Product responses and product cards expose the current pack stock.
15. **Three-step Kassa**: step 1 keeps only pack quantity and line discount in the cart (no price-type
    control); step 2 shows payment plus applied line discounts and has no sale-level discount
    input; step 3 allows completing a paid sale without a customer and requires a customer for a
    debt sale.
16. **Sotuvlar and debtor totals**: the default list shows all dates with page size 20; page sizes
    10–50 and the calendar date filters produce the expected request and reset to page 1; each row
    is one customer (or the single Chakana mijoz group) with combined totals and last purchase;
    customer names open customer details, and `/customers/debtors` sums outstanding debt across
    all sales for the same customer.
17. **Kassa category-first selection**: step 1 initially shows category choices and no products;
    choosing a category displays its name and only its products; switching categories replaces the
    product grid; **Kategoriyasiz** loads uncategorized products via `category_id=none`.
18. **Formatted number entry**: typing `1000000` in any numeric field shows `1.000.000`; decimal
    fields show grouped thousands with a comma decimal mark while submitting clean dot-decimal
    values; invalid pack fractions remain rejected; editing/backspace across separators works.
19. **Ombor archived products**: after archiving a product, it disappears from the **Qoldiqlar**
    stock list and low-stock list; its past stock movements remain in **Harakatlar tarixi** and
    the adjustment product selector does not offer archived products.
20. **Buxgalteriya / analytics**: summary reconciles with sales and payment rows; date filters
    respect Tashkent day boundaries; top products rank by quantity/revenue; sales report paging
    and search work; Excel download contains Xulosa, Sotuvlar, Mahsulotlar and Kunlik sheets;
    another tenant receives empty analytics.
21. **Kassa stock limit**: with 9 packs in stock, quantity 9 reaches payment and 10 shows
    **Miqdor mavjud qoldiqdan katta** without advancing; the product card add button is disabled
    and shows **Qoldiqning barchasi savatda** when all stock is already in the cart; the API still
    rejects over-stock sales with `409 insufficient_stock` and concurrent last-unit sales cannot
    both succeed.
22. **Expired access token**: after expiry, parallel API calls and an Excel download refresh the
    session once, retry, and complete without an error banner; a rejected refresh clears the
    session and returns to the login screen; export auth errors are not masked as 500s.
23. **Product images**: uploading an image returns a product whose `/media/products/...` URL
    responds with the image bytes and `image/*` content type through both the API and web origin;
    the product card shows the `<img>` after the upload POST; Docker recreations keep the file in
    the shared `media` volume.
24. **Telegram receipt images**: a sale with one product image sends the receipt HTML followed by
    one captioned `sendPhoto`; two or more images send one `sendMediaGroup` album using
    `attach://photoN` multipart files. The receipt text is still marked sent if photo delivery
    fails, and a second call for the same sale is deduplicated.
25. **Plain bot start**: after a customer joins through `?start=<shop-id>`, opening the plain bot
    URL and sending `/start` keeps that same shop; a brand-new user with multiple active shops is
    asked for a shop invite link; a non-empty invalid payload still returns the expired-link reply.

## 4. Tenancy harness

A single parametrised test file iterates over the endpoint registry:

```
for endpoint in ALL_MUTATING_ENDPOINTS:
    assert shop_b_cannot_read(shop_a_object) == 404
    assert shop_b_cannot_mutate(shop_a_object) == 404
```

Any new endpoint must be added to the registry or the suite fails — this is the mechanism that
stops IDOR from creeping in at month three.

## 5. Concurrency harness

`TransactionTestCase` + real threads against Postgres (never SQLite):

1. Two sales of the last unit → one success, one `insufficient_stock`.
2. Two payments that together exceed outstanding → one rejected.
3. Two refunds of the same return → one succeeds.
4. Sale + adjustment of the same product → consistent final balance.
5. Two sync operations with the same `operation_id` → one applied.

## 6. Time and locale

- `freezegun` for period boundaries: a sale at 23:59:59 Asia/Tashkent belongs to that local day,
  not the next UTC day.
- Daily summary scheduled at local midnight is tested on the Tashkent boundary.
- Number/date formatting tested in `uz` locale.

## 7. E2E golden paths (Playwright)

1. Onboard → add product → sell retail with cash → stock decreases.
2. Sell wholesale with tier pricing on credit → customer balance appears.
3. Pay part of the debt → balance updates → receipt.
4. Return two of three items → stock restored → debt reduced → refund correct.
5. Dashboard totals equal the sum of the sales list for the same range.
6. Refresh page mid-cart → cart survives; expired token → re-auth → no duplicate sale.

## 8. CI gates (blocking)

1. `ruff check`, `ruff format --check`, `mypy` clean.
2. `pytest` full suite green, with the tenancy and concurrency suites included.
3. `python manage.py makemigrations --check --dry-run` → no missing migrations.
4. `npm run typecheck`, `npm run lint`, `npm run test`.
5. OpenAPI schema regenerated and committed; a contract diff fails the build.
6. `pip-audit` / `npm audit` with no high/critical findings.

## 9. Definition of Done (per feature)

- Business rules referenced by ID in tests and code.
- Unit + service + API tests exist and fail before the fix.
- Tenancy covered if the feature reads or writes shop data.
- Error codes match `API.md`.
- Docs updated (`BUSINESS_RULES.md`, `API.md`, `METRICS.md` if numbers changed).
- Reviewed by the Code Reviewer role, who is not the author.

## 10. Release test report

Every release produces `RELEASE_TEST_REPORT.md`: commit range, suites run, pass/fail counts, the
ten critical scenarios explicitly marked, known failures, and the reviewer's sign-off.
No release is announced without it. Test results are never fabricated or summarised from memory.
