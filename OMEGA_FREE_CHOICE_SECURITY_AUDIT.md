# OMEGA Free Choice — Security Audit

## Controls (verified in tests)
| Threat | Control | Evidence |
|---|---|---|
| Price/payment tampering | no payment path exists — ₱0.00 hardcoded, wallet never called | balance unchanged test |
| >2 selection / dup / bad sku | server-side validation → 400 | 5 rejection cases tested |
| Negative qty | qty field not accepted — implicit 1 each | schema |
| Duplicate order | `idem_key` UNIQUE → same order returned | code + unique constraint |
| Fair-allocation bypass | 1/user/period → 429 | tested |
| Cross-user access | all queries `WHERE user_id=?` from wallet /api/me | isolation pattern (same as paid orders, tested earlier) |
| Unauthorized funding change | `/api/admin/resources` requires marshal.key → 403 without | tested |
| State manipulation | `ftrans` rank+1 chain; owner advance blocked from pending/terminal | tested advance READY_FOR_DELIVERY |
| Cancel abuse | blocked from DELIVERED/CANCELLED/REJECTED; free→no refund needed | code |
| PII exposure | delivery info owner-scoped only; not in public endpoints | code review |
| Secret exposure | marshal.key server-side only; store SPA has no key | grep clean |

## Residual risks (honest)
- **Funding race**: threshold check without reservation — concurrent orders could collectively exceed funding (single `_lock` serializes but doesn't decrement). Mitigation: none yet — documented.
- Delivery PII stored plaintext in store.db — acceptable for simulation; encrypt before real use.
- `selections LIKE '%"sku"%'` inventory count is substring-match — could false-positive on crafted order ids (demo scope).
- Allocation period is per-user-id, not per-person — multi-account users could claim multiple allocations (same limitation as freemium; promo_count-style controls could extend).
- No rate limit on `/api/free/order` beyond allocation period.
