# PAYMENT & VERIFICATION SECURITY

## The five separated concepts (all enforced server-side)
1. **Authentication** — PBKDF2(120k)-hashed password → bearer session, 7-day expiry, logout deletes token.
2. **Account verification** — `verify_token` (24-byte random) → `GET /api/verify-email?token=` → `verified=1`. One-time use (token nulled). ⚠ Delivery not configured — tokens currently retrievable only via DB.
3. **Payment verification** — credits post ONLY in `SimulatedProvider.verify_payment()` (server-side), never on browser redirect or user claim. Idempotency key `idem-pay-{pid}` prevents double-credit.
4. **Wallet accounting** — atomic ledger under `_lock`; `pending` holds reserve funds; `release`+`consume` on success; full `release` refund on failure. `INSUFFICIENT` → HTTP 402.
5. **Operation authorization** — `/api/authorize` estimates+holds; human-gated ops need `/api/admin/approve` with marshal.key (403 without — tested).

## Credential hygiene
- `marshal.key` used ONLY in `/api/admin/approve` server-side. Never in HTML/JS/API responses (grep-verified: index.html contains no key).
- No card numbers, CVVs, MPINs, OTPs, bank passwords collected or stored — provider adapters are stubs.
- Sessions: `Authorization: Bearer` header, not cookies → no CSRF surface on API. HTTPS via Tailscale Funnel.

## Rate limiting / abuse
- Freemium: 1 grant/account + 50/day global cap.
- Duplicate email → 409. Bad login → 401 (no user enumeration beyond that).
- Password: min 8 chars, hashed — no plaintext anywhere.

## GAPS (honest)
- No per-IP register rate limit.
- No password reset / email delivery.
- Webhook signature verification stubbed (no live provider).
- Session tokens not rotated on privilege change.
- `/api/checkout/{pid}` lacks ownership check — any authenticated user can verify any payment_id (simulated only; must fix before real providers).
