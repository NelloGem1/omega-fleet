# OMEGA Resource Accounting — Engine

## Tables (store.db, additive)
- `resources(id=1)`: `funding INT`, `currency='SIMULATED-CREDIT'`, `note='declared simulation funding — not real money'`, `updated`
- `free_orders`: `cost_estimate`, `funding_source` (snapshot of currency at order time)
- `free_order_events`: every transition w/ actor+timestamp

## Cost model (per order)
`cost_estimate = selections.count × PRODUCT_COST(10)` = 20 for the standard 2-product order.
Recorded components conceptually: procurement + packaging + transport + delivery + storage — collapsed into one declared constant for the simulation; breakdown NOT IMPLEMENTED (documented limitation).

## Accounting rules
- `resource_check(funding, cost)`: `funding ≥ cost` → APPROVED path; else RESOURCE_PENDING
- Funding changes only via `POST /api/admin/resources {funding, key:marshal.key}` — 403 without key (tested)
- `GET /api/free/resources` exposes funding + pending count + explicit honesty note
- Orders in RESOURCE_PENDING do NOT consume funding (no decrement implemented — funding is a threshold check, not a ledger; **limitation: concurrent orders could collectively exceed funding** — single-threaded _lock serializes checks but no reservation; documented)

## What is NOT claimed
No real procurement, sponsors, logistics, or money. `SIMULATED-CREDIT` ≠ pesos. Product stock is a demo constant, not warehouse inventory.
