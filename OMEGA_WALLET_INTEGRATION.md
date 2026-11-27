# OMEGA Wallet ↔ Store Integration

## New wallet endpoints (added this session, all session-authed)
| Endpoint | Purpose | Verified |
|---|---|---|
| `POST /api/promo {amount≤max}` | daily grant, 1/24h/wallet, idem `idem-promo-{wid}-{day}` | ✅ 10 granted, 2nd→429 |
| `POST /api/charge {amount,reason,ref,idem_key}` | atomic consume; dup idem → `{duplicate:true}` no re-charge | ✅ |
| `POST /api/refund {ref,amount}` | refund consume by ref, once (`idem-ref-{ref}` + refund-exists check) | ✅ cancel→+2cr |

## CORS
Wallet `_send` now emits `Access-Control-Allow-Origin:*` + `Authorization,Content-Type` headers + `do_OPTIONS` 204 — required because store SPA (:8910) calls wallet (:8909) cross-origin. Bearer tokens, no cookies → no CSRF.

## Store → wallet calls (server-side, token forwarded)
- `GET /api/me` on every store request → identity + balance (store caches nothing).
- `POST /api/charge` inside checkout — `reason='store order {oid}'`, `ref=oid`, `idem_key='idem-{oid}'`.
- `POST /api/refund` on cancel — `ref=oid`, amount=order total.

## Data flow proof (Test A)
register→25cr · promo→+10=35 · checkout juice→`ord_d1be…` charge 2 → balance 33 · ledger rows: `promo 10`, `consume 2 (ref=ord_…)`.

## Preserved
wallet.db untouched schema-wise (only prior additive columns); store.db is NEW and separate — orders/events only, **no balances**.
