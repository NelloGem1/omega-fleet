# FINANCIAL SECURITY POLICY — OMEGA Digital Bank

## Authentication & authorization
- PBKDF2-HMAC-SHA256 (200k iter) password hashing + 24-byte bearer session tokens (30-day expiry)
- Roles: `admin` (marshal.key-gated token issuance, reconcile, suspend), `devin` (scoped budget), `user`, `merchant`, `system`
- Admin bootstrap: `admin_token.txt`/`devin_token.txt` — LOCAL FILES ONLY, never committed, never in HTML/JS, never over funnel

## Transaction integrity
- **Double-entry**: every tx posts balanced journal (debit=recipient/balance+, credit=payer/balance−) inside `BEGIN IMMEDIATE` + `_lock` — concurrent requests serialized
- **Idempotency**: `idem_key UNIQUE` on tx+journal — duplicate requests return the SAME tx, never double-charge (T5 verified)
- **Atomicity**: insufficient funds / suspended / unknown account → error BEFORE journal post; failed payment never touches balances (T4/T4b verified)
- **Refund exactly once**: original tx marked REFUNDED; second refund → 409 (T7 verified)

## Devin spending authority (see DEVIN_SPENDING_AUTHORITY.md)
per_tx=5000 · daily=20000 · monthly=300000 (centavo units) · merchant whitelist + approval list · transfers/withdrawals/new payees → human approval · emergency suspend kill-switch (T8b/T8c/T9 verified)

## Data protection
- No bank passwords, PINs, OTPs, or recovery codes anywhere — only scoped API tokens would ever be used, in a secrets store, never source/logs/config
- Audit table: every sensitive action (register/login/transfer/payment/refund/suspend/token/budget) with actor+detail+timestamp — append-only
- Reconcile endpoint detects: negative asset balances, tx-without-journal, journal-without-tx

## Known gaps (honest)
- TLS terminates at Tailscale Funnel; bank itself binds 127.0.0.1 only — **not publicly exposed** (deliberate)
- No MFA yet (simulation scope); rate limiting absent on auth endpoints
- `admin_token.txt` on disk = local root-equivalent — acceptable for sim, MUST move to OS keychain/secrets manager before any real integration
- Fraud detection is rule-based (caps/suspension), not behavioral ML
