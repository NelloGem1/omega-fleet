# OMEGA Store — End-to-End Test Report — 2026-11-27

Live tests via Python urllib against :8909/:8910. All PASS.

| Test | Scenario | Result |
|---|---|---|
| A | 25cr +10 promo=35 → buy juice 2cr → **33** | ✅ PASS |
| B | qty20 bread=40cr vs 25bal → **402 insufficient, charged:false, no order** | ✅ PASS |
| C | same idem_key twice → same `ord_*`, `duplicate:true`, single charge | ✅ PASS |
| D | `/api/promo` twice → 10cr then **429 daily already granted** | ✅ PASS |
| E | cancel order → refund 2cr exactly once, balance restored | ✅ PASS |
| F | user2 GET order/user1 → **404**; orders list → **[]** | ✅ PASS |
| G | killed :8910, restarted → **3 orders persisted** (CANCELLED/PREPARING/DELIVERED) | ✅ PASS |
| H | advance ×4 → READY→OUT→DELIVERED, `order_events` timestamps each | ✅ PASS |
| I | wallet/store/gateway/vision all up; **fleet 34/34 PASS** | ✅ PASS |

## Evidence samples
- Order: `ord_d1be201975d7e9ad` — charge ledger `consume 2 ref=ord_…`, events ORDER_CREATED→PAYMENT_CONFIRMED→PREPARING→…
- Cancel: `refund 2` ledger row, order CANCELLED, single refund (dup refund→`duplicate:true`).
- Promo: `promo 10 reason=daily-promo` once per 24h.

## Not tested / limitations
- No headless browser — SPA verified by code review + all API paths tested.
- Stock is a constant (advisory), not decremented in DB — demo scope.
- Real payments/delivery: SIMULATED by design.
