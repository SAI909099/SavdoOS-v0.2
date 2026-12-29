# Security Design

Threats and their mitigations live in [THREAT_MODEL.md](THREAT_MODEL.md). This file is the control
inventory and the review checklist.

---

## 1. Authentication

| Control | Implementation |
| --- | --- |
| Telegram identity | `initData` verified server-side: `HMAC-SHA256(secret = HMAC_SHA256("WebAppData", bot_token), data_check_string)` compared with `hash`, constant-time |
| Freshness | `auth_date` older than 5 minutes is rejected at login |
| Replay | `(telegram_id, auth_date, hash)` cached in Redis for 10 min; repeats rejected |
| Session | Access JWT 15 min, refresh JWT 14 days, rotation on refresh with reuse detection → revoke family |
| Storage (client) | Access token in memory; refresh token in the platform's secure storage, never in `localStorage` where avoidable |
| Device token (v1.1) | Long-lived, device-bound, revocable list per user; issued only after a valid online `initData` check |
| Bot token | Backend env only. Never in the frontend bundle, never in logs |
| Rate limits | `/auth/telegram` 10/min/IP (M2); per-`telegram_id` 30/hour tracked for M6 |
| Local dev login | `/auth/dev` is passwordless and available only when `DEV_LOGIN_ENABLED=true` in local development; production settings force it off. `/auth/methods` reports the flag so the UI hides the shortcut when disabled. |

## 2. Authorisation

- Every request resolves `user → membership → shop` before any query runs.
- `ShopScopedManager` is the default manager; `.unscoped()` requires a review justification.
- Permission checks live in the service, not only in the view.
- Object lookups are always filtered by `shop_id`; a miss returns `404` (BR-TEN-03).
- Permission names: `sale.custom_price`, `sale.discount_any`, `stock.adjust`, `payment.reverse`,
  `refund.create`, `product.manage`, `shop.settings`. v0.1 grants all to `owner`.

## 3. Input validation

- DRF serializers validate type/shape; services validate business rules.
- Quantities must be `> 0` and `<= 1_000_000`; money `>= 0` and `<= 1e13`.
- Strings trimmed, length-capped, HTML-escaped on render. Product names may contain `'` and `"`.
- Phone normalised to `+998XXXXXXXXX`; invalid numbers rejected, not silently stored.
- Uploaded images: max 5 MB, MIME sniffed (not trusted from the header), re-encoded server-side,
  stored under a generated name outside the web root, served with `Content-Disposition: inline`
  and no execution.
- All list endpoints cap `limit` (default 50, max 200).

## 4. Data protection

| Item | Control |
| --- | --- |
| PII (phone, names) | Only exposed to the owning shop; never in logs; export gated by permission |
| Financial records | Immutable (ADR-010); reversals audited |
| Backups | Encrypted at rest, offsite copy, access limited to the owner |
| Secrets | Env vars, `.env` git-ignored, `.env.example` contains names only |
| Logs | Structured, no tokens, no `initData`, no card data (none collected), request IDs only |
| Debug | `DEBUG=False` in production; no stack traces in API responses |

## 5. Transport and headers

- HTTPS only; HSTS 1 year; HTTP → HTTPS redirect.
- `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`,
  `X-Frame-Options: DENY` for the app (TMA runs in Telegram's WebView, not an iframe we control).
- CORS: explicit allow-list of the app origins; no `*` with credentials.
- CSRF: not applicable to the JWT API (no cookie auth); Django admin keeps its CSRF protection.

## 6. Rate limiting and abuse

| Surface | Limit |
| --- | --- |
| Login | 10/min/IP |
| Sale creation | 60/min/shop (a busy shop does ~2/min) |
| Receipt/download | 30/min/shop |
| Export | 2/hour/shop |
| Image upload | 20/hour/shop |

Implemented with Redis counters; degrade gracefully to allow-with-log if Redis is down
(availability beats strictness for a POS).

## 7. Dependencies and supply chain

- `pip-audit` and `npm audit` in CI, weekly.
- Lockfiles committed; no floating versions in production builds.
- Docker images pinned by digest for Postgres/Redis; base images rebuilt monthly.
- No dependency added without a stated need and a review of its maintenance status.

## 8. Review checklist (every PR touching money, stock, auth or tenancy)

- [ ] Can this endpoint be called with another shop's ID? Test written?
- [ ] Is every total recomputed server-side?
- [ ] Is the write idempotent if the client retries?
- [ ] Does the failure path leave partial data? (transaction boundary)
- [ ] Is the actor recorded in `audit_log`?
- [ ] Are errors leaking internal detail?
- [ ] Are new queries covered by an index?
- [ ] Does the change preserve snapshot immutability?
- [ ] Is `permission_denied` vs `not_found` used consistently?
- [ ] Do logs stay free of PII and tokens?

## 9. Incident readiness

- Sentry alerting on 5xx rate and unhandled task failures.
- A documented "stop the bleeding" playbook: disable writes, snapshot the DB, notify the owner.
- Any confirmed cross-tenant leak or financial corruption is a **P0**: fix forward, write a
  regression test, notify affected shops, record a post-mortem in `docs/incidents/`.
