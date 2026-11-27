# OMEGA Universal Wallet — `fleet/wallet/server.py` · port 8909

Public: `https://nellogem.tailab4c04.ts.net:8909` (funnel --bg). Watchdog-guarded.

## Architecture
- **Public-user auth ≠ Field Marshal auth.** Users: email+PBKDF2(120k) password → bearer session token (7d). `marshal.key` remains internal-only, used solely for `/api/admin/approve`.
- **SQLite WAL** `wallet.db`: `users, wallets, ledger, sessions, ops, payments`. Additive schema, no migrations of existing DBs.
- **Ledger**: every balance change = ledger row `{kind, amount, balance_after, reason, ref, idem_key UNIQUE, status}`. Kinds kept distinct: `purchase | promo | refund | consume | pending | release`.
- **Atomicity**: all multi-write ops under `BEGIN`-style lock (`_lock` + single connection per request, `commit()` once). Idempotency keys prevent double-spend/double-credit.

## Flows (all tested live)
1. `POST /api/register` → account + wallet + **freemium credits** (default 25, env `OMEGA_FREEMIUM`) + session token. One freemium per account; daily grant cap 50.
2. `POST /api/purchase {credits, provider}` → provider checkout. **Only `simulated` enabled** — clearly labeled `simulated:true`.
3. `POST /api/checkout/{payment_id}` → server-side verify → ledger `purchase` entry. Credits NEVER issued on browser redirect/claim.
4. `POST /api/authorize {service, op, params}` → pricing engine estimate → `pending` reservation (atomic debit-hold) or `pending_approval` for human-gated ops (cinema.produce). Returns `op_id` + `est_cost` BEFORE execution.
5. `POST /api/op/finish {op_id, final_cost, success}` → success: release hold + `consume` actual; failure: full `release` refund — **failed ops never charged**.
6. `POST /api/admin/approve {op_id, key:marshal.key}` → human approval gate (403 without key — verified).
7. `GET /api/me` `/api/ledger` `/api/payment/{id}` — session-scoped read-only.

## Pricing engine (`PRICING` dict — configurable)
vision.generate=2/op · vision.seed_sweep=1/candidate · cinema.produce=5/sec **human-approval** · lean.verify=1 · intel.solve=1 · foundry.ingest/knowledge.search/academy.lessons=**free** (public learning stays free).

## Payment providers
| Provider | Status |
|---|---|
| `simulated` | ✅ enabled — test checkout, no real money |
| `gcash` | ❌ DISABLED — needs merchant account + API approval |
| `maya` | ❌ DISABLED — same |
| `card` | ❌ DISABLED — needs PSP (Stripe/Xendit/etc.) approval |

Adapter interface implemented (`create/verify/webhook/refund/status`). Real providers return explicit "requires approval" errors. No credentials, MPINs, OTPs, or card data stored or handled. Webhook signature verification: stubbed — must be implemented per-provider before enabling.

## Verified test evidence (this session)
- register → 25 freemium ✅ · duplicate email → 409 ✅ · bad login → 401 ✅
- purchase 100 → checkout verify → balance 125 ✅ · ledger shows distinct `promo`/`purchase` kinds ✅
- authorize vision.generate est=2 → finish → charged 2 → balance 123 ✅
- cinema.produce est=50 → `pending_approval`, **no debit** ✅ → admin approve w/o key 403, w/ key approved → finish charged 50 → balance 73 ✅
- insufficient funds path returns 402 with est_cost ✅

## Honest limitations
- Simulated provider only — **no real money moves**. GCash/Maya/card are stubs pending owner approval + merchant onboarding.
- Webhook signature verification not implemented (no live provider).
- Refund endpoint for purchases not yet exposed (ledger supports `refund` kind).
- Vision `{"error":"marshal key required"}` explained: public POSTs hit Field-Marshal-gated endpoints; wallet `/api/authorize` is the intended public path — service-side calls still need internal auth (marshal.key or future service token).
- Per-IP rate limiting on register not implemented (daily freemium cap only).
