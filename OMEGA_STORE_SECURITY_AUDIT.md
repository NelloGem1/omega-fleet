# OMEGA Store — Security Audit & DVWA-Derived Test Plan

## Implemented controls (verified)
| Threat | Control | Evidence |
|---|---|---|
| Client-side price tampering | server-side repricing from PRODUCTS | qty/price never trusted |
| Double spending | wallet atomic consume + idem_key UNIQUE | Test C: dup→same order, no 2nd charge |
| Duplicate orders | orders.idem_key UNIQUE + charge-first | Test C ✅ |
| Insufficient funds | wallet 402 before order insert | Test B: `charged:false`, no order |
| Order manipulation | `WHERE user_id=?` on all order routes | Test F: other user→404 |
| Unauthorized refund | `/api/refund` scoped to own wallet + consume-ref match + once-only | cancel→refund once |
| Unauthorized admin | marshal.key only on wallet admin routes; store has none | n/a store |
| Session theft | bearer token, no cookies → no CSRF; HTTPS via funnel | CORS * but auth header required |
| Secret exposure | marshal.key never in store/frontend | grep clean |
| Inventory manipulation | qty≤99 + stock check server-side | qty99→400 |
| Audit | order_events timestamps every transition; wallet ledger every credit | Test H ✅ |

## Residual risks (honest)
- CORS `*` on wallet — any website could call wallet API **with a stolen token**; tokens are bearer secrets, standard tradeoff. Consider origin allowlist later.
- No rate limit on `/api/checkout` — spam orders possible (each still costs real credits).
- `whoami` calls wallet `/api/me` per request — wallet down ⇒ store down (fail-closed, correct).
- Store trusts wallet's user_id string — fine while wallet is sole IdP.
- Password/session: inherits wallet limits (no reset flow, no IP rate limit).

## DVWA-informed test plan (labs stay tailnet-only; store NOT weakened)
Map DVWA exercise categories → store tests, run against store in controlled way:
1. **Auth**: no-token→401 ✅ · forged token→401 (wallet rejects) · session expiry→401
2. **Authorization**: cross-user order/wallet access→404 ✅ · admin routes→403
3. **SQLi**: order id `ord_x' OR 1=1--` → parameterized queries → 404 not data ✅(sqlite params)
4. **XSS**: product names/notes rendered via `esc()` — `<script>` in reason fields escaped ✅(code-verified)
5. **CSRF**: no cookies → not applicable; bearer can't be forged cross-site
6. **Input validation**: negative qty→400, qty>99→400, bad sku→400, non-JSON→{}→400 ✅
7. **Payment ownership**: charge ref=order_id bound to session wallet — can't charge others ✅
8. **Duplicate tx**: idem keys ✅ · **double spend**: atomic balance check ✅
9. **Order manipulation**: status transitions server-side only; user can't set arbitrary status ✅
10. **Refund abuse**: once-per-ref, owner-only, only against real consume ✅
11. **Inventory**: stock ceiling enforced ✅ (though stock is advisory const, not DB — demo)
