# OMEGA Store — User Guide

**URL:** https://nellogem.tailab4c04.ts.net:8910 (tailnet/local also works)

## Shop
1. **Sign in** with your OMEGA Wallet account (link on the page → wallet :8909 register/login). New accounts get 25 starter credits.
2. Browse products — OMEGA Juice / Candy / Bread, **2 credits each** (demonstration prices, not market prices).
3. Add to cart → checkout. Cart is client-side; **the server re-prices everything** — you cannot alter prices.
4. Order created only **after** wallet confirms the charge. Receipt = order ID (`ord_*`).

## Orders
- **My Orders** / order detail shows status pill + full audit trail (every state change timestamped).
- **Advance →** simulates fulfillment: PREPARING → READY_FOR_DELIVERY → OUT_FOR_DELIVERY → DELIVERED. Clearly labeled SIMULATED — nothing physical ships.
- **Cancel** before DELIVERED → credits refunded exactly once (ledger `refund` kind, dedup by order ref).

## Wallet link
- **Claim daily promo**: 10 credits once per 24h per account (429 on repeat — tested). Configurable amount/cap server-side.
- Full ledger/history lives in the Wallet app (:8909).

## Honest labels everywhere
SIMULATED delivery · SIMULATED subsidy · demo prices · 1cr=₱1 demo value · no real goods, money, or deliveries.
