# OMEGA DIGITAL BANK — ARCHITECTURE & FEASIBILITY
*Audit date: 2026-11-27. Status: SIMULATION IMPLEMENTED; real providers NOT connected.*

## 1. Fleet audit — what existed
| Component | Reused for bank |
|---|---|
| `wallet/server.py` | PBKDF2 auth pattern, bearer sessions, ledger/audit idioms, idempotency keys |
| `mesh/mesh.py` | `check_key` for admin auth, `emit`/`record_experiment` hooks |
| `watchdog.py` | service guarding (bank added, port 8911) |
| `gateway.py` | public entry pattern (bank deliberately NOT funnel-exposed) |
| `store/server.py` | merchant/order patterns |

## 2. What was missing → built (`fleet/bank/server.py`, ~390 lines)
Double-entry journal · accounts with roles/kinds · budgets (per-tx/daily/monthly caps, merchant whitelists, approvals) · suspend/resume · refunds · reconcile · audit table · simulated provider confirm endpoint.

## 3. Financial architecture (Phase 2 mapping)
All 12 required modules: account mgmt ✓, double-entry ledger ✓, treasury (acct_treasury) ✓, payment processing ✓ (simulated), bank/e-wallet API integration ✗ STUB (provider research only), merchant mgmt ✓ (sim accounts), tx history ✓ (/api/ledger), budget allocation ✓, fraud detection ◐ (suspend + caps + audit; no ML scoring), reconciliation ✓ (/api/reconcile), reporting ◐ (ledger/audit JSON; no reports UI), emergency protection ✓ (suspend + devin kill-switch).

## 4. Provider research (Philippines) — see PAYMENT_PROVIDER_RESEARCH.md
Xendit (aggregator: GCash/Maya/GrabPay, disbursements, PHP, refunds, recurring), PayMongo (PH-focused aggregator), direct GCash/Maya merchant APIs, QR Ph (BSP NRPS interoperable standard). BSP regulates BSFIs; OMEGA must ride on a licensed provider — never become one.

## 5. Feasibility verdict
SIMULATION: fully feasible — built and tested (14/14). REAL MONEY: feasible ONLY via licensed aggregator with owner authorization, provider KYC, BSP-aligned AML/CFT, scoped API credentials in secret storage. NOT FEASIBLE today: no provider account, no licenses, no legal entity sign-off. Regulatory gate documented.
