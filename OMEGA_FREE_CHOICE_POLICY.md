# OMEGA Free Choice — Policy (auditable config)

| Rule | Value | Where |
|---|---|---|
| Products | bread, candy, juice — all FREE | `PRODUCTS` in store/server.py |
| Selection | exactly 2 distinct | `/api/free/order` validation |
| Price / credits | ₱0.00 / 0 deduction | by construction — wallet never called |
| Allocation period | `FREECHOICE_PERIOD_HOURS` env, **default 168h (weekly)** — NOT assumed silently; exposed at `GET /api/free/policy` | store/server.py |
| Cost estimate | `PRODUCT_COST=10` per unit ×2 = 20 SIMULATED-CREDIT | constant, adjustable |
| Funding | `resources.funding` default **0** — declared simulation funding, NOT real money | `/api/admin/resources` (marshal.key only) |
| Inventory | demo `stock` per product, decremented check via order history LIKE-match | advisory |

## Honest funding statement
Funding is a **declared simulation pool** set by Field Marshal via marshal.key. No real sponsors, merchants, or money exist. Orders exceeding funding → `RESOURCE_PENDING` with explicit "customer NOT charged" audit note. The system cannot fake delivery: DELIVERED requires the full APPROVED→PREPARING→READY→OUT→DELIVERED chain.

## Allocation-period note
Default 168h chosen as configurable placeholder — change `FREECHOICE_PERIOD_HOURS` env + restart to alter. Policy endpoint publishes the active value; nothing is hardcoded invisibly.
