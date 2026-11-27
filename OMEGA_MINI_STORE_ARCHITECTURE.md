# OMEGA Mini Store — Architecture

```
Browser SPA (:8910)                Wallet (:8909)
┌─────────────────┐   bearer token  ┌──────────────────┐
│ store/index.html│ ──────────────► │ users/wallets/   │
│ cart (client)   │   forwarded     │ ledger (atomic)  │
└────────┬────────┘                 └────────▲─────────┘
         │ POST /api/checkout                │ /api/charge /api/refund /api/promo
         ▼                                  │ server-to-server
┌─────────────────┐                          │
│ store/server.py │ ─────────────────────────┘
│ store.db orders │  repriced server-side; order created ONLY after wallet 200
└─────────────────┘
```

## Invariants
- **Single ledger**: store has no balance logic — all money via wallet `/api/charge` (atomic consume) and `/api/refund` (once per ref).
- **Server-side repricing**: client sends `{sku,qty}` only; prices read from `PRODUCTS` dict.
- **Charge-before-order**: wallet charge happens inside checkout; order row written only on HTTP 200. 402 → no order, `charged:false`.
- **Idempotency**: `idem_key` UNIQUE on orders; wallet `idem-{order_id}` on ledger. Duplicate checkout returns same order, no second charge.
- **Ownership**: every order query scoped `WHERE user_id=?` from wallet `/api/me` (token forwarded — store never sees passwords).
- **States**: ORDER_CREATED→PAYMENT_CONFIRMED→PREPARING→READY_FOR_DELIVERY→OUT_FOR_DELIVERY→DELIVERED (+CANCELLED). Every transition logged in `order_events` with timestamp.
- **Delivery economics** recorded per order: product_total, delivery_cost=0, subsidy=SIMULATED, merchant_payable, total.

## Files
`fleet/store/server.py` (175 lines) · `fleet/store/index.html` SPA · `fleet/store/store.db` · wallet additions `/api/promo /api/charge /api/refund` + CORS.
