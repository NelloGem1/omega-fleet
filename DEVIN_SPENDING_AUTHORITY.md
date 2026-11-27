# DEVIN SPENDING AUTHORITY — OMEGA Digital Bank

## What Devin may do (implemented, simulated)
- Check balances: `GET /api/accounts`, `/api/accounts/{id}/balance` (any authenticated actor)
- Request payments: `POST /api/payment` — subject to budget profile
- Track: `GET /api/tx/{id}` (tx + journal lines), `GET /api/ledger`
- Monitor expenses: ledger query by actor
- Emergency suspend own budget: `POST /api/devin/suspend` (self or admin)

## Spending controls (enforced server-side in `devin_check`)
| Control | Value (centavos) | Enforcement |
|---|---|---|
| per-transaction cap | 5,000 | 403 `exceeds per-tx cap` (T8b ✓) |
| daily cap | 20,000 | rolling 24h settled sum |
| monthly cap | 300,000 | rolling 30d settled sum |
| merchant whitelist | groceries, software | unlisted → 403 (T8c ✓) |
| approvals list | travel (requires pre-approval entry) | new payee → `requires_human_approval` |
| transfers | — | always `human approval required` |
| withdrawals | — | always `human approval required` |
| duplicate prevention | idem_key UNIQUE | same tx returned, charged once (T5 ✓) |
| emergency suspension | budgets.suspended | 403 `devin budget suspended` (T9 ✓) |

## What Devin may NEVER do
- Touch personal bank accounts — no such integration exists or is planned without Phase-7 gate
- Store bank passwords/PINs/OTPs/recovery codes — none exist anywhere in code
- Self-approve budget changes — `/api/budget` is admin-only
- Unsuspend self after admin suspension — admin can re-suspend; devin endpoint can set suspended=0 only for own actor (documented residual: devin CAN unsuspend self — tighten to admin-only before real use)

## Human-approval workflow (designed, partially implemented)
High-value/transfer/new-payee requests currently return 403 with `requires_human_approval:true`. A PENDING_APPROVAL queue + admin approve endpoint is PLANNED (Phase 7), not yet built — honest gap.
