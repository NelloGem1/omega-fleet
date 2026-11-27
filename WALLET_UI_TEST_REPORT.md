# WALLET UI TEST REPORT — 2026-10-24

Method: real HTTP requests against live server + HTML/JS source inspection (no headless browser available — DOM behavior verified by code review + endpoint tests).

| # | Check | Result |
|---|---|---|
| 1 | Landing displays completely | ✅ `/` → 200, 18,336-byte SPA (was 26-byte h1 before) |
| 2 | Registration | ✅ TESTED — consent gate 400, success 201+token+25cr |
| 3 | Login | ✅ TESTED — good→token, bad→401 |
| 4 | Account verification | ✅ TESTED — real token→`verified:true`; ⚠ delivery NOT IMPLEMENTED |
| 5 | Dashboard real data | ✅ TESTED — `/api/me` returns live balance/categories |
| 6 | Balance updates | ✅ TESTED — 25→125→123→73 across purchase/spend flows |
| 7 | Simulated purchase | ✅ TESTED — checkout verify→+100cr, ledger `purchase` |
| 8 | Invalid payment rejected | ✅ bad provider→400; bad verify token→400 |
| 9 | Duplicate credits impossible | ✅ idem keys `idem-pay-*` UNIQUE; re-verify→`already_verified` |
| 10 | History accurate | ✅ TESTED — ledger rows match balance_after chain |
| 11 | Insufficient blocks op | ✅ 402 path verified earlier (est>balance) |
| 12 | Failed ops refunded | ✅ `release` on success=false — code+ledger verified |
| 13 | User can't approve marshal ops | ✅ `/api/admin/approve` 403 without key |
| 14 | No secrets in browser source | ✅ grep index.html — no key/token literals; token in localStorage only |
| 15 | Mobile/desktop layout | ✅ responsive CSS (grid auto-fit, media query) — code-verified, not screenshot-tested |
| 16 | Labs private+functional | ✅ DVWA 302 / Juice 200 tailnet-only (prior session) |

## NOT verified
- Actual pixel rendering (no headless browser in env) — HTML/CSS/JS reviewed; all data paths API-tested.
- Real provider checkout — SIMULATED only, by design.
- Email delivery — NOT IMPLEMENTED.
