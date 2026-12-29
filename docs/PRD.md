# PRD — SavdoOS

Version 0.1 (M0) · Owner: Product Analyst · Status: **draft for approval**

---

## 1. Problem

A typical shop in Uzbekistan sells both retail (walk-in) and wholesale (regular buyers, often on
credit). Existing tools fail in three ways:

1. **Pricing.** Wholesale is negotiated: quantity tiers, "give it at 11 000", "round it to
   500 000". Software that forces one price gets abandoned.
2. **Debt.** Wholesale buyers pay later, in parts. Notebooks are the current ledger. Software that
   only supports "paid in full" gets abandoned.
3. **Trust.** Owners who tried POS software don't trust its profit number because it ignores the
   cost they actually paid.

SavdoOS is built around those three realities, and around the fact that the owner's phone is the
computer.

## 2. Personas

| Persona | Context | Needs |
| --- | --- | --- |
| **Owner (primary)** | 25–50, runs the shop, uses Telegram all day, moderate tech skill | Sell in 15 seconds, see the day's money, know who owes what, stop stock leaks |
| **Cashier (v1.3)** | Family member or employee | Speed, no accidental destructive actions, no access to profit |
| **Wholesale customer (indirect)** | Buys weekly on credit, resells | Correct receipt, honest balance, reminder they can trust |
| **Shop accountant / tax (future)** | External | Fiscal receipts, period reports |

MVP serves the **Owner only**. Multi-user is designed for but not exposed.

## 3. Product principles

1. **Two taps to sell.** Search or scan → cart → cash/card → done.
2. **The backend is the accountant.** The UI never computes money that matters.
3. **Never lie about numbers.** If cost is unknown, profit says "unknown", not zero.
4. **No destructive edits.** Archive, reverse, adjust — never delete history.
5. **Uzbek first.** Every label, error and receipt in Uzbek. No English leakage.
6. **Works on a bad connection.** Online-first, but no data is lost on a dropped request.

## 4. Core user journeys

### J1 — First run (onboarding)
Open bot → "Do'kon yaratish" → shop name → currency/timezone prefilled (UZS, Asia/Tashkent) →
optional: add first product → land on POS. Target: **under 90 seconds**.

### J2 — Quick retail sale
POS → scan barcode or type 3 letters → tap product → set quantity → "Naqd" (cash) → receipt shown
and sent to owner. Stock decremented once. Target: **under 15 seconds**.

### J3 — Wholesale sale on credit
POS → select customer → items auto-priced by quantity tier or manual wholesale price → optional
line discount → "Qarzga" (on credit) → confirm outstanding balance after sale → owner notified.

### J4 — Partial payment
Customer screen → "To'lov qabul qilish" → amount → cash/card → balance recalculated → receipt.
Overpayment is rejected.

### J5 — Return and refund
Sale history → open sale → "Qaytarish" → choose lines and quantities → reason → stock restored →
if the sale was unpaid, debt is reduced first; only the actually-paid portion can be refunded in
cash/card.

### J6 — Owner's daily check
Dashboard → revenue, sales count, cash vs card, receivables, low stock, top products → tap a
number to see the underlying sales. Values reconcile with the sale list to the so'm.

## 5. Functional scope (v0.1)

Full in/out list: [MVP_SCOPE.md](MVP_SCOPE.md). Summary:

Shop & auth · products, categories, barcode, SKU, images, cost/retail/wholesale prices,
quantity tiers · stock balances, movements, purchases, adjustments, low stock · a three-step
pack-only Kassa (products, payment with line discounts, optional customer) · payments (cash,
card, multiple, partial) · customer debt · returns and refunds · internal receipts · dashboard ·
owner Telegram notifications.

Explicitly **not** in v0.1: subscriptions/billing, fiscal (OFD) receipts, offline queue, employees,
multi-location, supplier payables, expenses, store credit.

## 6. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Latency | POS sale commit p95 < 400 ms server time; catalog cached client-side |
| Availability | Single VPS target 99.5%; POS must not fail because Redis is down |
| Data safety | Nightly backup, 7-day retention, tested restore before pilot |
| Isolation | Zero cross-tenant reads/writes; proven by an automated suite on every PR |
| Correctness | Financial and stock invariants enforced in DB + service layer + tests; quantities are whole packs (`pachka`) |
| Time | Stored UTC, displayed Asia/Tashkent (UTC+5, no DST) |
| Currency | UZS, whole so'm in the UI, `NUMERIC(14,2)` in storage |
| Localisation | Uzbek (Latin) in v0.1; i18n keys from day 1, `uz-Cyrl`/`ru` later |
| Devices | Android Telegram, iPhone Telegram, Telegram Desktop; mobile-first from 360 px |
| Accessibility | 44 px touch targets, contrast ≥ 4.5:1, no colour-only status |
| Observability | Structured logs, request IDs, Sentry, `/health` endpoint |

## 7. Success criteria for the pilot

- 3 shops, 2 weeks, ≥ 100 real sales recorded.
- Zero financial reconciliations needed (owner's cash count matches the app).
- Median sale time under 30 s on a mid-range Android phone.
- Zero P0 security or data-integrity incidents.
- Owner keeps using it after week 2 without prompting (the only metric that matters).

## 8. Open product questions (owner input wanted)

1. Should a cashier be allowed to see profit? (default: no)
2. Should selling below cost be blocked, warned, or allowed with a log? (default: allow + log)
3. Should the owner be able to sell a product that is out of stock (stock goes negative)? (default:
   blocked online, allowed offline with a flag)
4. Which 5 products and 5 real sale scenarios should the pilot start with?

Pack-only selling is decided: every quantity is a whole number of packs (`pachka`), and there is no
unit-of-measure selection.
