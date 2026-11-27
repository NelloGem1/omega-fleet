# SIMULATION TEST REPORT — OMEGA Digital Bank
*Run 2026-11-27 against live `http://127.0.0.1:8911`. Suite: `bank/sim_tests.py` → `sim_results.json`. ALL funds SIMULATED-NON-REAL.*

## Results: 14/14 PASS

| # | Required case | Result | Evidence |
|---|---|---|---|
| 1 | Deposit simulation | ✅ | treasury→demo +10,000¢: 5,000→15,000 |
| 2 | Withdrawal simulation | ✅ | demo→treasury 2,500¢: →12,500 |
| 3 | Purchase simulation | ✅ | devin→groceries 4,000¢ SETTLED; balances moved correctly |
| 4 | Failed payment | ✅ | unknown account → 400; insufficient funds → 400, no journal written |
| 5 | Duplicate payment | ✅ | same idem_key → SAME tx id returned; charged exactly once (devin 46,000→41,000 for one 5,000¢ charge) |
| 6 | Insufficient funds | ✅ | 999,999¢ request → `insufficient funds (SIMULATED)`, balance untouched |
| 7 | Unauthorized payment | ✅ | suspended account → 400 `source account suspended`; no token → 401 |
| 8 | Refund | ✅ | refund settles reverse journal; balances restored; 2nd refund → 409 |
| 9 | Account suspension | ✅ | account suspend blocks transfers; devin budget suspend → 403 `devin budget suspended` |
| 10 | Ledger reconciliation | ✅ | `/api/reconcile` → `ok:true, issues:[]` after full suite |

## Additional verified controls
- T8b devin per-tx cap → 403 · T8c unapproved payee → 403 `requires_human_approval`
- T9 emergency suspend → 403 · audit trail: 15 audit rows + 9 journal rows recorded
- Double-entry direction verified: debit=recipient(+), credit=payer(−); equity account negative = expected credit-normal

## Bugs found & fixed during testing
1. Journal direction initially inverted (payer credited instead of debited) — caught by balance assertions, fixed
2. Reconcile flagged equity negative — fixed to check only `kind='asset'` (equity is credit-normal)
3. Self-transfer allowed — now rejected
4. Auth stub dead code — replaced with real PBKDF2 register/login + token issuance

## Not tested (honest)
- Concurrent load beyond `_lock` serialization (single-process design)
- Real provider webhook flow (PENDING→confirm path exists but only admin-forced)
- MFA, rate limiting, encryption at rest — not implemented
