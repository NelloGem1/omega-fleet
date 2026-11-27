# OMEGA Distribution Engine

## State machine (FSTATES)
```
SELECTION_PENDING → ORDER_SUBMITTED → RESOURCE_VALIDATION
   → RESOURCE_PENDING ──(funding≥cost)──► APPROVED → PREPARING
        │                                    │
        └──(funds later added)── re-queue    ▼
                              READY_FOR_DELIVERY → OUT_FOR_DELIVERY → DELIVERED
   CANCELLED / REJECTED reachable only from non-terminal states
```

## Transition rules (`ftrans`)
- Forward chain: each step must be exactly `rank+1` in the canonical order — no skipping (ORDER_SUBMITTED→RESOURCE_VALIDATION→RESOURCE_PENDING→APPROVED→PREPARING→READY_FOR_DELIVERY→OUT_FOR_DELIVERY→DELIVERED)
- `advance` endpoint: owner-only, blocked from RESOURCE_PENDING/APPROVED/terminals — simulated fulfillment stepping
- `cancel`: owner-only, blocked from DELIVERED/CANCELLED/REJECTED; free order → refund "none — free order"
- Admin funding injection does NOT auto-advance pending orders (documented: re-submit or manual transition needed — **limitation**)

## Audit
Every transition → `free_order_events(order_id,state,actor,note,created)` — actor ∈ {customer,system}. Order detail returns full trail (tested: 7 events on a live order).

## Delivery simulation honesty
States are labels — no courier, no GPS, no real goods. UI shows "FREE — SIMULATED" throughout.
