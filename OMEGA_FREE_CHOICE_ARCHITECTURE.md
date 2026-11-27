# OMEGA Free Choice — Architecture

Extends `fleet/store/` (no new app). Three catalog products (bread/candy/juice) are FREE; customer picks exactly 2.

```
Store SPA (#/free) ── bearer token (wallet handoff) ──► store/server.py :8910
                                                          │ whoami → wallet /api/me
                                                          ├─ /api/free/order  → free_orders + events (store.db)
                                                          ├─ /api/free/orders[/{id}[/advance|/cancel]]
                                                          ├─ /api/free/policy (public)
                                                          ├─ /api/free/resources (authed)
                                                          └─ /api/admin/resources (marshal.key)
Wallet :8909 — NEVER called for free orders. Balance untouched by design.
```

## Invariants enforced server-side
- Exactly 2 selections, distinct, all in catalog — rejected otherwise (tested: 0/1/3/dup/bad-sku → 400)
- Delivery fields required: name, phone, address, city (+optional instructions)
- Fair allocation: 1 order/user/`FREECHOICE_PERIOD_HOURS` (env, default 168h) → 429
- Idempotency: `idem_key` UNIQUE → duplicate returns same order, no double record
- Resource gate: `resources.funding` (default **0**, declared SIMULATED-CREDIT) vs `cost=2×PRODUCT_COST(10)` → insufficient ⇒ `RESOURCE_PENDING`, customer never charged
- State machine `ftrans`: forward-only along FSTATES chain; CANCELLED/REJECTED blocked from terminal states; every transition → `free_order_events` row (state, actor, note, timestamp)
- Personal data: stored in free_orders.delivery (owner-scoped reads only); never in public endpoints
