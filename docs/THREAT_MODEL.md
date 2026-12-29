# Threat Model — v0.1

Method: STRIDE-lite per trust boundary. Each threat has a mitigation and a test.
Reviewed whenever a new external surface appears (sync, billing, fiscal, employees).

---

## 1. Trust boundaries

```
[ Telegram client / WebView ]  --untrusted-->  [ API ]
[ API ]                        --trusted-->    [ PostgreSQL ]
[ API ]                        --semi-->       [ Telegram Bot API ]
[ Celery worker ]              --trusted-->    [ PostgreSQL, Telegram API ]
[ Offline device queue (v1.1) ]--untrusted-->  [ Sync endpoint ]
```

Assumption: the client is hostile. Every value it sends is a hint, never a fact.

## 2. Threats

### T1 — Forged Telegram identity
**Attacker:** anyone with the bot's public link.
**Vector:** call `/auth/telegram` with a crafted `init_data` claiming another `telegram_id`.
**Impact:** full account takeover, access to that shop's financials.
**Mitigation:** HMAC verification with the bot token, `auth_date` freshness, constant-time compare,
replay cache, never trusting any user field outside the verified payload.
**Test:** invalid hash → 401; stale `auth_date` → 401; replayed payload → 401.

### T2 — initData replay after theft
**Vector:** replay a captured valid payload within the freshness window.
**Mitigation:** single-use cache keyed by `(telegram_id, auth_date, hash)`; short window; refresh
tokens are rotating and revocable.
**Test:** same payload twice → second is rejected.

### T3 — Broken object-level authorisation (IDOR)
**Vector:** `GET /sales/{uuid}` with another shop's UUID.
**Impact:** cross-tenant data exposure — the worst failure for a SaaS.
**Mitigation:** shop-scoped lookups everywhere; `404` on miss; automated cross-tenant suite covering
**every** endpoint; a PR template line that forces the question.
**Test:** parametrised suite: for each endpoint, shop B calling shop A's object → 404.

### T4 — Price and total tampering
**Vector:** client posts `unit_price`, `total_amount`, or a negative discount.
**Mitigation:** those fields are not accepted; totals recomputed; discounts clamped (BR-MON-04);
custom prices permission-gated and audited.
**Test:** posted bogus totals are ignored; response contains server values.

### T5 — Refund and return abuse
**Vector:** refund twice for one return; refund more than paid; return more than sold.
**Mitigation:** refundable amount derived from ledger (BR-RET-04), unique refund per return,
quantity checks under row lock, immutable records, audit trail.
**Test:** the 5 financial abuse cases in TEST_PLAN §3.

### T6 — Stock manipulation
**Vector:** negative quantity lines to increase stock; direct adjustment without reason; race to
oversell online.
**Mitigation:** quantities are whole packs (`pachka`) and must be whole positive numbers (`> 0`,
signed non-zero for adjustments), rejected with `invalid_quantity`; adjustments require
`reason_code` + permission + audit;
`SELECT FOR UPDATE` in `product_id` order; DB `CHECK` where expressible.
**Test:** concurrency test (2 parallel sales of the last unit → exactly one succeeds).

### T7 — Idempotency bypass
**Vector:** omit or randomise `operation_id` to double-charge or double-decrement.
**Mitigation:** `operation_id` required (422 if absent), unique `(shop_id, operation_id)`,
stored response returned on replay; DB unique constraint is the real guard.
**Test:** identical POST twice → one sale, one stock movement, second returns `dedupe: true`.

### T8 — JWT theft via XSS
**Vector:** stored XSS through a product name rendered in a receipt or list.
**Mitigation:** React escaping by default; no `dangerouslySetInnerHTML`; receipt rendered from
structured data, not concatenated HTML; short access-token lifetime; CSP.
**Test:** product named `<img src=x onerror=alert(1)>` renders as text everywhere.

### T9 — Enumeration and brute force
**Vector:** probing UUIDs, spamming login.
**Mitigation:** UUIDv4 (unguessable), rate limiting, `404` instead of `403`, no "user exists" leaks.
**Test:** rate-limit test returns `429` after N attempts.

### T10 — Malicious file upload
**Vector:** upload an oversized file or a polyglot pretending to be an image.
**Mitigation:** size cap, MIME sniff + re-encode with Pillow, generated filenames, served from a
separate path with no execution, no SVG acceptance.
**Test:** `.svg` and a renamed `.php` are rejected; oversized upload → 422.

### T11 — Notification abuse / spoofing
**Vector:** spam a customer, or impersonate the shop in messages.
**Mitigation:** customer messages only after link + consent (BR-NOT-04), dedupe keys, per-shop send
rate limit, messages sent only from the official bot.
**Test:** unlinked customer receives nothing; duplicate event → one message.

### T12 — Offline queue tampering (v1.1)
**Vector:** edit IndexedDB to inject sales, prices or quantities.
**Mitigation:** server revalidates every operation on sync, recomputes prices, flags drift, and
treats client totals as untrusted; device tokens are revocable and scoped to one user+shop.
**Test:** sync payload with a tampered price is flagged; tampered shop_id is rejected.

### T13 — Celery/task failure swallowing a business event
**Vector:** Redis down → notification never sent, silently.
**Mitigation:** outbox rows are written in the same transaction as the business event; tasks are
at-least-once; failed rows are visible and retried.
**Test:** kill Redis, complete a sale → sale succeeds, outbox row exists, notification sends after
Redis returns.

### T14 — Backup and restore failure
**Vector:** corrupted or untested backups discovered during an incident.
**Mitigation:** nightly dumps, offsite copy, restore drill at M6 as an exit criterion, retention
documented.
**Test:** documented restore run on a clean host within the RTO.

## 3. Out of scope for v0.1 (documented, not forgotten)

- Payment gateway fraud (no gateway in v0.1).
- Fiscal receipt forgery (internal receipts only, ADR-007).
- Insider threat from employees (single-owner accounts; revisited at v1.3).
- DDoS beyond basic Nginx + provider-level protection.
- Physical device compromise of the owner's phone.

## 4. Residual risks the owner must accept

1. **Cost accuracy** depends on the owner entering cost — profit can be wrong without being buggy.
2. **Telegram reliability** — if Telegram is down, the Mini App is unreachable (PWA mitigates).
3. **Single VPS** — provider outage takes the product offline (documented RTO/RPO).
4. **Non-fiscal receipts** during the pilot — a business/legal decision, not a code gap.
