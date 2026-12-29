# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/). Versions are product versions.

---

## [Unreleased]

### Product images on the web and in Telegram receipts, plain bot start — 2026-12-22
- Product images now load after upload: Django serves `/media/` in every environment, Vite proxies
  `/media` to the API (keeping images on the browser origin), and `MEDIA_URL` uses the conventional
  leading slash. Product cards refetch after an image POST and render the returned image.
- Added a persistent shared `media` Docker volume mounted at `/app/media` for `api`, `worker` and
  `bot`, so uploads survive container recreation and the receipt worker can read the exact files
  uploaded through the API. Existing uploaded images were migrated into the volume.
- Customer bot receipts keep sending the HTML receipt text and then attach up to 10 distinct product
  images from the sale: one image via `sendPhoto`, or 2–10 via a `sendMediaGroup` album with product
  name captions. Files are uploaded as multipart (`attach://photoN`) from the shared media volume,
  so no public media base URL is required; a photo failure is logged and never blocks or duplicates
  the receipt text.
- Plain `https://t.me/savdo_os_bot` now sends `/start` without a payload. Returning Telegram users
  reuse the shop from their last Start/Customer link; brand-new users in a multi-shop deployment
  get a clear instruction to open the shop-provided invite link instead of the misleading
  "expired" message. Non-empty invalid payloads are still rejected.
- Tests: backend image GET after upload, Telegram multipart encoding, single-photo and album receipt
  delivery, photo failure fallback, and plain-start shop reuse; frontend upload-renders-image test.

### Kassa stock limits — 2026-12-22
- Kassa cart lines now validate pack quantity against available stock: selling the exact stock
  quantity is allowed, while one extra pack shows an inline **Miqdor mavjud qoldiqdan katta**
  error and keeps the user on step 1 instead of opening payment.
- Product cards use the current stock balance (with the product's `stock_quantity` fallback),
  stop incrementing at the available quantity, and show **Qoldiqning barchasi savatda** with
  the add button disabled once all stock is in the cart.
- A backend `409 insufficient_stock` response now refreshes the stock and product queries so the
  cart picks up changed stock without a reload. The server's existing oversell and concurrency
  guards are unchanged.
- Tests: sale-math boundary coverage plus Kassa component tests for exact-stock checkout, 11th-pack
  blocking and cart add limits.

### Docker one-command local stack — 2026-12-22
- Added `frontend/Dockerfile` and the compose `frontend` service (Vite dev server on 5173 with
  source bind mount and `/api` proxy via `VITE_API_PROXY_TARGET=http://api:8000`).
- Added root `docker-compose.yml` including `deploy/docker-compose.yml`, so
  `docker compose up -d --build` starts db, redis, api, worker, bot and frontend together.
- `worker` and `bot` now wait for API health (migrations applied); all services use
  `restart: unless-stopped`.

### Customer Telegram bot — Start events, linking and sale receipts — 2026-12-19
- Added the `notifications` backend app and a separate `CUSTOMER_BOT_TOKEN` /
  `CUSTOMER_BOT_USERNAME` configuration (never committed); the owner Mini App bot token is
  unchanged.
- Customer bot runs via long polling (`python manage.py run_customer_bot`, compose `bot`
  service), so local development needs no public HTTPS webhook.
- Pressing Start creates or reuses a shop-scoped customer linked by `telegram_id` and
  logs a visible event; sharing contact links the existing phone customer and archives an
  unused placeholder. `CustomersPage` now shows the bot share link, linked count, recent
  Start/contact/receipt events, and a Telegram badge on linked customers.
- Completing a sale for a linked customer queues a Celery task after commit that sends the
  receipt text (rendered from the internal receipt payload) from the bot to that customer;
  one successful receipt per sale, delivery failures logged without failing the sale.
- Optional contact button: `SUPPORT_TELEGRAM_URL` / `SUPPORT_TELEGRAM_BUTTON_TEXT` add a persistent
  bottom reply keyboard under the message input (not attached under receipts; only http/https/tg
  URLs accepted). New customers get it alongside the contact-request button; pressing it replies
  with the link. "✖️ Yopish" (or `/hide`) hides the keyboard and `/menu` (`/show`) opens it again.
  Empty URL hides the feature.
- Telegram receipt design (HTML): emoji section headers, bold shop/product/line-total/JAMI
  emphasis, `━━` separators, quantity × unit price per line, discount/paid/debt rows, payment
  methods with 💵/💳, note, and a "Xaridingiz uchun rahmat!" footer. The cashier line and the
  "Ichki kvitansiya (fiskal emas)" footer are removed from the bot receipt, all user text is
  HTML-escaped, and the web event preview strips tags.
- Added GET `/customer-bot/link` and `/customer-bot/events`, customer `telegram_*` fields,
  a partial unique constraint on active phones, and backend/frontend regression tests.

### SavdoOS — Emerald Fintech redesign — 2026-12-19
- Mobile-first app shell: compact sticky header with a geometric **S** brand mark and shop name,
  plus a five-item bottom navigation — **Kassa** (primary), **Tovarlar**, **Sotuvlar**,
  **Hisobot**, **Menyu**. Secondary destinations (**Mijozlar**, **Ombor**, **Xaridlar**,
  **Sozlamalar**) live in a native-style `Menyu` bottom sheet.
- Hisobot (Buxgalteriya hisoboti) refreshed as a fintech report: **MOLIYAVIY NAZORAT** eyebrow,
  compact period selector with `Bugun`, `Shu oy`, `Barcha vaqt` presets and collapsible custom
  range, a net-revenue hero card (with cost-coverage bar and average sale), separate metric cards
  for **Yalpi foyda**, **Sotuvlar soni**, **Qaytarimlar**, and **Mijozlar**, a details grid,
  daily chart, top products, Excel export, and the paginated all-sales list.
- Analytics: `/analytics/summary` now returns `customers_count` (distinct registered customers
  with sales in the selected period) and the Excel `Xulosa` sheet includes **Mijozlar soni**.
- Visual system: deep navy + white surfaces with emerald accents, 20–24px card radii, 44–48px
  touch targets, 16px page padding, safe-area-aware bottom navigation (content never sits under
  the bar), subtle 150–250ms motion, and system dark-mode support across the shell and screens.
- Login and onboarding screens now share the branded mark and surface system.

### Automatic session refresh and Excel error handling — 2026-12-19
- The API client now refreshes an expired 15-minute access token using the stored refresh token
  and retries the original request once. Concurrent requests share one refresh call, so parallel
  summary/top-product/sales calls after expiry do not rotate the refresh token several times.
- The same refresh-and-retry path covers authenticated Excel downloads. If refresh is rejected,
  the local session is cleared and `AuthProvider` returns to the login screen instead of leaving
  the user on repeated "So'rov bajarilmadi" errors.
- `XLSXRenderer` now renders DRF error envelopes instead of raising `TypeError`, so auth/filter
  errors on `/analytics/export.xlsx` return proper 401/422 responses rather than a 500.
- Tests cover refresh-and-retry, single-flight concurrent refresh, rejected-refresh cleanup,
  export errors with an XLSX Accept header, and a live browser flow with simulated expired tokens
  for all analytics requests and an Excel download.

### Buxgalteriya hisoboti — sales analytics and Excel export — 2026-12-19
- Added read-only `analytics` backend app and authenticated endpoints:
  `GET /analytics/summary`, `/analytics/top-products`, `/analytics/sales`,
  `/analytics/stock-value`, and `/analytics/export.xlsx`.
- Summary metrics: sales count, gross/net sales, refunds, cost of goods from sale-item snapshots,
  gross profit, cost coverage %, cash/card received in the period, current receivables, average
  sale, active stock value at cost and retail, low-stock count, plus daily revenue rows.
- Top products rank by quantity or revenue with sold packs, sales count, revenue, cost and gross
  profit. The all-sales report is cursor-paginated, searchable by customer/number, and includes
  product lines, cost and profit per sale.
- Added **Hisobotlar / Buxgalteriya hisoboti** page in the frontend: date range + Bugun/Shu oy/
  Barcha vaqt presets, KPI cards, daily bar chart, top-products toggle, all-sales list with
  pagination and links to sale detail.
- **Excel yuklab olish** downloads a styled four-sheet workbook (`Xulosa`, `Sotuvlar`,
  `Mahsulotlar`, `Kunlik`) for the selected period. The export is authenticated and shop-scoped.
- Navigation now uses a 4-column two-row mobile grid with **Hisobot** added, keeping all eight
  destinations readable on narrow screens.
- Added backend service/API/export tests and component tests for statistics, ranking, sales
  pagination, date presets and authenticated Excel download.

### Ombor Qoldiqlar hides archived products — 2026-12-18
- `GET /api/v1/stock` now returns only balances whose product is not archived, so the Ombor
  **Qoldiqlar** section no longer lists archived products while keeping their stock ledger history
  available through `/stock/movements`.
- Product archive/unarchive now invalidates the cached `stock` and `low-stock` queries so the
  Ombor page reflects the change immediately.
- Added service and API tests: archived products disappear from balances and low-stock, their
  purchase movements remain queryable, and active product balances still appear.

### Automatic thousand separators in numeric inputs — 2026-12-18
- Added a shared `NumericInput` used by every numeric entry field: product prices, initial
  packs, pack size, minimum stock and price-tier fields; purchase quantities and unit costs;
  inventory adjustment deltas; Kassa pack quantities, line-discount values and payment amounts;
  and sale-detail payment amounts.
- While typing `1000000` the field automatically becomes **1.000.000**. Decimal fields use dots
  for thousands and a comma for the decimal mark (`1234567.5` → **1.234.567,5**); the API still
  receives clean dot-decimal values (`"1234567.5"`).
- Invalid whole-pack fractions (e.g. `1.5`) and over-precision decimals remain in the field and
  are still rejected by existing validation instead of being silently converted. Backspace and
  digit edits work across grouping separators; negative inventory deltas format as `-2.000`.
- Added helper unit tests for grouping, decimal commas, API normalization, appended digits,
  invalid input and deletion; page tests now assert formatted displays alongside canonical API
  payloads.

### Kassa category-first product selection — 2026-12-18
- Kassa step 1 now starts with **Kategoriyani tanlang** and shows the selected category's name
  before any products. The product search and product cards only appear after a category is
  chosen; clicking another category clears the search and loads only that category's products.
- Categories are loaded from `/categories`, including a **Kategoriyasiz** button for products
  without a category. A successful sale returns to step 1 with category selection reset.
- Products API: `GET /products?category_id=none` now returns uncategorized products (previously
  only a UUID was accepted); UUID category filtering is unchanged and invalid values still fail
  with `422`.
- Tests: catalog service coverage for `category_id=none`; Kassa component coverage for initial
  category-first prompt, category name display, category switching, uncategorized products and
  category-filtered product loading.

### Sotuvlar: debtors, calendar filters, and selectable pagination — 2026-12-18
- Customers API: added `GET /api/v1/customers/debtors`, grouping all sales per customer and
  summing `total_amount - paid_amount - refunded_amount`; positive balances are returned highest
  first with `sales_count`, phone, archived flag and total `outstanding`. Repeated credit sales
  accumulate (e.g. two 100 000 sales each paid 50 000 → one 100 000 outstanding balance).
- Sales API: added `GET /api/v1/sales/by-customer`, which applies the same date/status/search
  filters then groups into one row per customer (or one `Chakana mijoz` row for walk-ins).
  Each row includes `sales_count`, combined total/paid/refunded/outstanding amounts, latest
  purchase timestamp and latest sale id; cursor pagination and page sizes apply to these
  grouped rows.
- Sotuvlar page: **Qarzdor mijozlar** appears at the top with each debtor's accumulated debt and
  sale count; clicking opens the customer detail page (balance + sales/payment history).
- Sales list now shows each registered customer once, with their sales count, combined totals and
  last purchase date. Names and **Mijoz sahifasi** link to `/customers/{id}`, where the individual
  sales remain available. The walk-in group shows **Batafsil** for its latest sale.
- Added native calendar date filters (**Boshlanish sanasi** / **Tugash sanasi**) with no dates
  selected by default (all sales), plus **Filtrlarni tozalash**.
- Added cursor pagination with page sizes **10, 20, 30, 40, 50** (default **20**), **Sahifa N**,
  and **Oldingi/Keyingi**; changing dates, status, search or page size resets to page 1.
- Invalidates the debtor cache after new sales, sale payments, payment reversals, and customer
  archive/name changes. Tests cover aggregated debt after repeat sales and payments, date/filter
  queries, page size, cursor paging, customer links and the live browser flow.

### Ombor layout and movement pagination — 2026-12-18
- Inventory page: **Qoldiqlar** now sits directly under **Kam qolgan mahsulotlar**, followed by
  **Qoldiqni tuzatish** and **Harakatlar tarixi**.
- **Harakatlar tarixi** now consumes the API's cursor page envelope, showing 10 movements per page
  with **Sahifa N**, **Oldingi**, and **Keyingi** controls. Previous is disabled on the first page,
  Next is disabled on the last, changing the movement-type filter resets to page 1, and a successful
  stock adjustment returns to the first page so the new movement is visible.
- Added loading/error handling for the stock list and frontend tests for section order, next/previous
  movement paging, boundary states and filter reset.

### Three-step Kassa checkout — 2026-12-18
- Kassa is now a guided three-step checkout with a step indicator: **(1) Mahsulot va miqdor**,
  **(2) To'lov va chegirmalar**, **(3) Mijoz**. Back/Next navigation keeps the current cart,
  payment and customer state.
- Step 1: product selection and savat. Removed the `Narx turi` selector; each cart line now shows
  **Sotilayotgan pachkalar soni** and the existing **Chegirma** (amount/percent) controls, with the
  per-pack retail price preview.
- Step 2: read-only per-line discount summary plus total discount, note, cash/card/multiple/partial
  payment controls and totals. Removed the **Sotuv chegirmasi** input from Kassa and stopped
  sending `sale_discount` from the POS; the API field remains for compatibility and historical
  records.
- Step 3: customer selection is optional for a fully paid sale; an outstanding balance shows the
  required-customer warning. New-customer creation remains available here.
- Tests: Kassa component tests cover the three steps, optional customer, partial-payment customer
  requirement, line discount summary/payload, fractional-pack blocking and idempotent retry.

### Local browser sign-in for development — 2026-12-18
- Auth: added `GET /auth/methods` and local-only `POST /auth/dev`. Local sign-in reuses the first
  active owner/shop (or a configured `DEV_LOGIN_TELEGRAM_ID`) and creates a local onboarding user
  when the database has no shop. `/auth/dev` returns `404` unless `DEV_LOGIN_ENABLED=true`, is
  excluded from the OpenAPI schema, and production settings always force the flag off.
- Login screen: when `/auth/methods` reports local login available, displays **Lokal demo sifatida
  kirish** with a short development-only note and retryable error state. The Telegram login
  flow is unchanged and still used inside Telegram.
- Config/docs: documented `DEV_LOGIN_ENABLED` and optional `DEV_LOGIN_TELEGRAM_ID` in
  `.env.example` and README. Added backend API and frontend auth tests.

### Product creation with opening stock — 2026-12-18
- Catalog API: `POST /products` accepts optional `initial_quantity` (whole packs, `>= 0`,
  default `0`). A positive value writes one `initial` stock movement and updates the default
  location balance in the same transaction as product creation; `0` creates no movement.
  Invalid, fractional or negative input returns `422 invalid_quantity` with
  `details.field = "initial_quantity"` and leaves no product, balance or movement behind.
- Product responses now include read-only `stock_quantity` (sum of the product's stock balances)
  on list, detail, create and update; the product list annotates it in the query to avoid N+1.
- Frontend Products: the add-product form leads with **Nomi**, **Kategoriya**, **Tannarx**,
  **Sotuv narxi** and **pachkalar soni** (starting stock in packs). SKU, barcode, wholesale price,
  pack size and minimum stock remain available under **Qo'shimcha ma'lumotlar**. Product cards
  show cost price, sale price and current pack stock, with wholesale price and minimum stock
  beneath.
- Tests: backend service/API coverage for initial stock movement, balance, audit, response,
  validation and rollback; frontend component coverage for the primary form fields, starting-pack
  validation and create payload.

### Units of measure removed — 2026-12-18
- Catalog: removed the per-shop `Unit` model, `Product.unit`, unit serializers, services, views,
  routes and admin registration. Onboarding no longer seeds `dona`, `kg`, `litr`, `metr` or `quti`.
  Migration `catalog/0004_remove_unit_of_measure` drops `products.unit_id` and `units`; all other
  catalog, stock and sales data is preserved.
- Products keep `pack_size` (`>= 1`, default `1`) as the number of items inside one pack. There is
  no measurement-unit selection and no default unit list; every quantity, price, cost and tier
  threshold is per pack (`pachka`).
- API: products no longer return `unit` or require `unit_id`; inventory product payloads no longer
  return `unit_name`; `/api/v1/units` no longer exists. Sale items and receipts keep the fixed pack
  label `unit_name: "pachka"`.
- Frontend: removed the unit picker, unit-management section, unit API types/calls and unit labels.
  The product form describes pack size as the number of products inside one pack. POS, purchases,
  inventory, sales and receipts remain pack-only and show `pachka`.
- Tests: backend and frontend suites cover the removed unit endpoints/fields and the pack-only
  product, stock and sale flow. Verified with backend lint/format/mypy/pytest and frontend
  typecheck/lint/test/build.
- Docs: updated the product, API, database, ERD, metrics, business-rules and roadmap documents for
  pack-only selling.

### Pack-only quantities (`pachka`) — 2026-12-18
- All quantities are now whole packs (`pachka`): sales, purchases, stock balances, stock movements,
  adjustments and returns count packs only; fractional/zero/invalid input is rejected with
  `422 invalid_quantity` (`details.field`) by both DRF fields and service guards.
- Catalog: `Product.pack_size` (`PositiveIntegerField`, default `1`, DB `CHECK >= 1`) records how
  many items are inside one pack. Product API accepts/returns `pack_size`; invalid
  values return `invalid_quantity`. Prices (`cost`, `retail`, `wholesale`), tier thresholds and
  `min_stock` are per pack. Migration `catalog/0003_product_pack_size_and_more`.
- Sales: `SaleItem.pack_size` snapshots the product pack size at sale time and `unit_name` is
  snapshotted as `pachka`; sale detail and receipt include `pack_size`. Pricing/discount rules,
  priority, rounding, idempotency and audit stay unchanged. Migration `sales/0002_saleitem_pack_size_and_more`.
- Inventory API product payloads include `pack_size`.
- Frontend: product form accepts pack size and cards show pack size; POS, purchases,
  inventory, sales and receipts label quantities `pachka` and restrict inputs to whole packs
  (client-side validation plus server error display); cart preview rejects fractional/zero packs.
  Uzbek i18n updated with `pachka` labels and whole-pack errors.
- Tests: backend coverage for `pack_size` create/update/validation/DB constraint, snapshot
  immutability, whole-pack rejection across sales/purchases/adjustments and API service paths;
  frontend unit/component tests updated and extended for whole-pack math and labels.
- Docs updated: `BUSINESS_RULES.md` (BR-MON-05, BR-PRC-*, BR-SAL-*, BR-INV-*, BR-RET-02),
  `API.md`, `DATABASE.md`, `ERD.md`, `TEST_PLAN.md`, `MVP_SCOPE.md`, `METRICS.md`, `THREAT_MODEL.md`.

### M4 — Sales, payments & customers (backend, 2026-12-17)
- `customers` app: shop-scoped customers with Uzbek phone normalisation to `+998XXXXXXXXX`,
  unique phone per shop (`customer_phone_exists`), archive/unarchive (never hard delete),
  search by name/phone (`?q=`, `?include_archived=`), append-only audit rows and a derived
  balance breakdown (`sales_count`, `total_sales`, `paid_amount`, `refunded_amount`,
  `outstanding`) computed from sales; no stored editable balance.
- `sales` app:
  - `Sale`, immutable `SaleItem` snapshots (`product_name`, `unit_name`, `unit_price`,
    `unit_cost`, `pricing_mode`, discount fields) and append-only `Payment` rows with
    `reversal_of` for corrections; DB `CHECK` constraints guard non-negativity, discount
    types, `paid_amount + refunded_amount <= total_amount` and return quantity bounds.
  - Pure pricing engine (`sales/pricing.py`): `ROUND_HALF_UP` money arithmetic, priority
    custom (permission `sale.custom_price`) → tier (line quantity only) → wholesale → retail,
    tier miss falls back to wholesale, missing/zero price → `price_missing`, line and
    sale-level amount/percent discounts rejected above base.
  - `sales.services.create_sale`: one transaction per sale, `Idempotency-Key` header must
    match body `operation_id`, replay returns the original sale with HTTP 200 and
    `dedupe: true`; gap-free per-shop/year numbers `S-YYYY-NNNNNN`; stock balances locked in
    ascending product order, aggregate per-product availability checked, one `sale` stock
    movement per line; debt sale requires a customer (`customer_required`); initial or later
    payments above total/outstanding rejected (`overpayment_rejected`); below-cost lines
    audited (`sale.below_cost`), discounts audited (`sale.discount_applied`); ignored
    client-supplied totals logged, never trusted.
  - `sales.services.add_payment` / `reverse_payment`: payments are idempotent per
    `operation_id` (reuse on another sale → `operation_id_conflict`), reversal requires
    permission `payment.reverse`, non-empty reason and creates a new row without editing
    the original; already-reversed, reversal-of-reversal and balance-breaking reversals
    rejected (`payment_already_reversed`, `reversal_not_allowed`, `reversal_rejected`).
  - Date filters (`from`/`to`) interpreted in `Asia/Tashkent`; date-only `to` covers the
    whole local day.
- REST endpoints under `/api/v1`: `/customers` (GET/POST), `/customers/{id}` (GET/PATCH),
  `/customers/{id}/balance`, `/customers/{id}/sales`, `/customers/{id}/payments`;
  `/sales` (GET/POST), `/sales/{id}` (GET, includes items/payments/returns key),
  `/sales/{id}/payments` (POST), `/sales/{id}/receipt` (GET, internal non-fiscal printable
  payload), `/payments` (GET), `/payments/{id}/reverse` (POST). All lookups are shop-scoped
  and foreign ids return `404`.
- `accounts.permissions`: role → permission mapping and `require_permission` service guard
  (`sale.custom_price`, `payment.reverse`, ...); owner holds all v0.1 permissions.
- `core.errors.PriceMissing` (`price_missing`, 422) and payment/customer error codes
  documented in `docs/API.md`.
- Migrations `customers/0001_initial` and `sales/0001_initial`.
- Tests: 78 new backend tests (177 total): pricing/discount arithmetic, 1 000-cart property
  test, customer CRUD/phone/debt, sales snapshots/idempotency/discounts/stock/audit,
  API flows (multi-payment, partial payment, reversal, receipt, filters, balance),
  cross-tenant `404` matrix and `TransactionTestCase` concurrency tests (last-unit
  oversell, duplicate `operation_id`, parallel overpayment, cross-shop independence).
- Verified: `ruff check`, `ruff format --check`, `mypy` (86 files), `makemigrations --check
  --dry-run`, `pytest` 177 passed.

### M4 — Sales, payments & customers (POS UI, 2026-12-17)
- Kassa (`PosPage`) is now a working POS sell flow: product search, tap-to-add cart with
  quantity, pricing mode (retail/wholesale/tier/custom) and per-line amount/percent discounts,
  live cart preview mirroring backend pricing rules (`src/lib/sale-math.ts`, integer BigInt
  money), sale-level discount, note, customer picker with inline customer creation, single or
  multi cash/card payments with auto-filled total and partial payment/debt validation.
- Every sale attempt generates a UUID v4 `operation_id` sent both in the body and as the
  `Idempotency-Key` header; retries of the same unsent snapshot reuse the same key, a changed
  snapshot gets a fresh one.
- Completed sale shows the printable internal receipt (`ReceiptView`), with shop, customer,
  cashier, line snapshots, discounts, totals and payment/reversal rows.
- Sotuvlar (`/sales`, `/sales/:saleId`): search/status filter, sale detail with items, totals
  and payments, add payment to outstanding balance (idempotent, fresh key per payment),
  payment reversal with required reason, toggleable receipt.
- Mijozlar (`/customers`, `/customers/:customerId`): customer search and create, archived
  toggle, derived balance card (sales count, totals, paid, refunded, outstanding), sales
  history linking to sale detail and payments history with reversal markers, archive/unarchive.
- Navigation keeps the existing five tabs and adds direct links to Sotuvlar and Mijozlar.
- Frontend tests: 22 new Vitest tests (45 total): cart math/pricing/discounts, POS checkout
  payload + idempotency key reuse on retry, customer-required partial payment, customer
  selection, receipt rendering, sales list/detail/payment/reversal, customer list/create/detail
  /balance/archive, and API client idempotency headers.
- Verified: `npm run typecheck`, `npm run lint`, `npm run test` (45 passed), `npm run build`.
- Live verification on the Compose snapshot: synced to HEAD, rebuilt `api`/`worker`, migrations
  `customers.0001_initial` and `sales.0001_initial` applied on Postgres, Vite serving the new
  routes. Live API run passed against the real stack: fresh onboarding, product + stock
  adjustment (500 → 498 → 473), customer phone normalisation, partial multi-payment sale with
  5% sale discount (`total=22800.00`, `paid=10000.00`, `outstanding=12800.00`), receipt,
  idempotent sale replay (`200 dedupe=true`, stock unchanged), debt payment `12800.00` and
  replay, payment reversal (`paid=20800.00`, `outstanding=2000.00`, repeat → `409
  payment_already_reversed`), customer balance/history and date lists (26 sales, 29 payments).
  Median live `POST /sales` round-trip: 35.9 ms (min 32.7, max 41.5) over 25 sales.

### Added
- `accounts` app: custom `User` (UUID pk, unique `telegram_id`, optional phone, unusable password),
  `Role` enum and `Membership` with unique `(shop, user)` and a DB `CHECK` on role.
- `shops` app: `Shop` (tenant root, owner `PROTECT`ed) and `Location` with unique
  `(shop, name)` and one default location per shop.
- `shops.services.create_shop_with_owner`: shop + default location + owner membership in one
  transaction, enforcing one shop per user in v0.1 (`shop_already_owned`).
- Django admin registrations for users, shops, locations and memberships.
- `telegram_auth` app: HMAC `initData` verification (signature, 5-minute freshness, replay cache),
  Telegram identity upsert, JWT pair issuance, rotating refresh with blacklist, logout that revokes
  every outstanding refresh token, and a 10/min/IP throttle on `/auth/telegram`.
- `/me` and `POST /shop` onboarding endpoints. A second onboarding call returns
  `409 shop_already_owned`.
- Frontend auth gate: refresh-on-boot, Telegram login, Uzbek onboarding form (RHF + Zod), session
  storage in Telegram SecureStorage with a localStorage fallback, account card and logout in
  Settings.
- 21 new backend tests (56 total): initData failure modes, login/me/onboarding, rotation, reuse,
  logout, throttle.
- 7 new frontend tests (14 total): API envelope handling, session storage, auth boot/refresh.
- ADR-013: custom user model keyed by Telegram ID.

### Changed
- `AUTH_USER_MODEL = "accounts.User"`; `accounts` and `shops` installed.
- `ValidationError` added to the domain error hierarchy (HTTP 422, `validation_error`).
- Local dev Postgres volume reset before the first custom-user migration (no production data).
- CI type check now covers `accounts`, `shops` and `telegram_auth`.
- `BLACKLIST_AFTER_ROTATION=True`; token blacklist app installed.
- Non-domain 401s now return `auth_required`, throttling returns `rate_limited` (contract codes).
- Frontend API client is generic (`apiRequest<T>`) and unwraps the `data` envelope once.

### Verified locally
- `docker compose up --build -d`: db/redis/api/worker healthy; `/health` 200 with
  `database.ok=true`, `cache.ok=true`; migrations applied; `migrate --check` exit 0;
  `makemigrations --check` no drift; admin login page 200; JSON 404 envelope intact.
- Live auth E2E against the API: login 200 → `/me` onboarding → `POST /shop` 201 → `/me` shop →
  refresh 200 → reused refresh 401 `auth_expired` → logout 200 → refresh 401.
- `pytest` 56 passed · `ruff check` and `ruff format --check` clean · `mypy` 60 files clean.
- `tsc -b` clean · `oxlint` 0 warnings · `vitest` 14 passed · `vite build` 131.51 kB gzip.

### Not verified yet (M2)
- A real Telegram `initData` payload and the app inside the Telegram WebView (no bot token yet).
- CI on GitHub (no remote yet).

### M3 — Catalog & Inventory (2026-12-16)
- `catalog` app: categories, units (seeded `dona/kg/litr/metr/quti` on onboarding), suppliers,
  products, wholesale price tiers and image upload; case-insensitive uniqueness per shop for
  category/unit/supplier names, partial unique SKU/barcode per shop, `pg_trgm` GIN indexes.
- `catalog` migration `0002_seed_default_units` backfills the five seeded units (`dona`, `kg`,
  `litr`, `metr`, `quti`) for shops created before onboarding seeded them.
- Product creation now creates a zero stock balance at the default location, and inventory
  migration `0002_backfill_zero_balances` covers existing products, so every product appears in
  Ombor before its first receipt.
- `inventory` app: stock balances per location, append-only `stock_movements` ledger with
  non-zero/type/reason constraints, purchases with gap-free `P-YYYY-NNNNNN` numbers, manual
  adjustments requiring `reason_code`, low-stock query; cost updates only when `update_cost` is
  explicitly confirmed.
- `core` support tables: append-only `audit_log` and gap-free `document_counters` with migrations.
- REST endpoints under `/api/v1`: categories, units, suppliers, products (+ archive/unarchive,
  tiers, image, `q/barcode/category_id/low_stock` filters), purchases, stock, stock movements,
  stock adjustments and `stock/low`. Every lookup is shop-scoped; foreign ids return `404`.
- Frontend: Uzbek Products, Inventory and Purchases pages; product/tier/image/category/supplier/unit
  forms (including custom units of measure), stock adjustment form with reason codes, purchase
  builder with explicit cost-update checkbox, low-stock and movement history views; Kassa now
  shows the live product catalog with prices and stock; navigation updated.
- Tests: 43 new backend tests (99 total) covering ledger reconciliation, purchases, adjustments,
  barcode/SKU uniqueness, filters, image upload, cursor pagination, trigram search <100 ms on
  5 000 products and cross-tenant `404` matrix; 9 new frontend tests (23 total).
- Verified: `ruff check`, `ruff format --check`, `mypy .`, `makemigrations --check --dry-run`,
  `pytest` 99 passed; `npm run typecheck`, `npm run lint`, `npm run test` 23 passed, `npm run build`.

### Not verified yet (M3)
- Frontend screens were not exercised against a live API inside the Telegram WebView.
- CI on GitHub (no remote yet); Docker stack was not rebuilt from the new repo commit during M3.

## [0.1.1] — M1 Foundation — 2026-12-13

### Added
- Mono-repo layout: `backend/`, `frontend/`, `deploy/`, `.github/`, `docs/`.
- Django project `config` with split settings (`base`, `dev`, `test`, `prod`).
- `core` app: request-id middleware and logging filter, single API error envelope with stable
  codes, health checks (database + cache), `TimeStampedModel`.
- Public `/health` and `/api/v1/health` returning 200/503 with per-dependency detail.
- OpenAPI schema at `/api/schema`, Swagger UI at `/api/docs`.
- React 19 + TS frontend shell: Tailwind 4, router, TanStack Query, Uzbek i18n dictionary,
  typed API client, Telegram WebApp bridge, presentational health card.
- Backend tests: health contract (4), error envelope (6), settings/ADR contract (6).
- Frontend tests: money formatting (3), health card states (4).
- `deploy/docker-compose.yml` (db, redis, api, worker), backend Dockerfile, CI workflow,
  Makefile, `.env.example`, `.gitignore`, `.gitattributes`.

### Verified locally
- `pytest` 16 passed · `ruff check` + `ruff format --check` clean · `mypy` 24 files clean.
- `tsc -b` clean · `oxlint` 0 errors · `vitest` 7 passed · `vite build` 93.55 kB gzip.
- `git log` contains the M0 documentation commit and this one.

### Not verified yet
- Docker Compose (Docker not installed), CI on GitHub (no remote yet), database-backed tests
  (no PostgreSQL yet).

### Decided
- Linting uses **oxlint** (Vite 8 template default) instead of ESLint; CI gate is unchanged.

## [0.1.0] — M0 Discovery — 2026-12-13

### Added
- Full documentation set: PRD, MVP scope, business rules, metrics dictionary, architecture,
  ADRs, database design, ERD, API conventions, security design, threat model, test plan,
  roadmap, task backlog, deployment notes.

### Decided (owner approval)
- Offline support: online-first MVP, offline-ready schema, full offline in v1.1 (ADR-005).
- Subscriptions: none in v1 (ADR-006).
- Fiscal receipts: internal now, OFD integration in v1.2 (ADR-007).
- Repository: mono-repo at `D:\Coding\SavdoOS`.
