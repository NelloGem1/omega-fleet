# OMEGA Wallet — User Guide

**URL:** https://nellogem.tailab4c04.ts.net:8909 (or http://localhost:8909)

## Accounts
- **Register** — username, email, password (8+), required consent checkbox. Free starter credits granted immediately (currently 25, configurable).
- **Sign in** — email + password → 7-day session token stored in browser.
- **Email verification** — mechanism works (token → verified flag), but **email delivery is NOT configured** — no SMTP. Status honestly shows UNVERIFIED until a mailer is added.

## Dashboard
Shows wallet ID, verification status, **available / pending** credits, lifetime purchased vs promotional totals, and recent ledger entries. Every number comes from the ledger — nothing decorative.

## Adding credits
- Pick a package (50/100/500/1000) → simulated checkout → "Simulate successful payment" → credits post **only after server-side verification**. Payment ref + ledger ID shown as receipt.
- GCash/Maya/card options are visible but **disabled** — real providers await approval.

## Pricing page
Live table from the pricing engine: vision.generate 2cr · seed_sweep 1cr/candidate · cinema.produce 5cr/sec (human approval) · lean/intel 1cr · foundry/knowledge/academy **FREE**.

## Authorize an operation
Pick service+op → JSON params → **estimate shown before anything runs** → Confirm executes finish (charges actual, refunds on failure). Cinema ops return `pending_approval` — an admin must approve via marshal.key; users cannot self-approve.

## History
Filter by type (purchase/promo/consume/pending/release/refund), paginate 20/page. Columns: ID, date, type, amount, balance-after, status, reference.

## Honest limits
Simulated payments only · no real money · email delivery not configured · no password-reset flow yet · ledger is spendable only via `/api/authorize` — services don't yet debit wallet automatically (next integration phase).
