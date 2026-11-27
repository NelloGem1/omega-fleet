# TREASURY & LEDGER SPECIFICATION — OMEGA Digital Bank (simulated)

## Schema (bank.db)
- `accounts(id,name,owner,role,kind,currency,balance,suspended,pw,note,created)`
  - kind ∈ asset | liability | equity | revenue | expense — equity is credit-normal (negative stored balance = expected)
  - balance in integer centavos; currency PHP; `note='SIMULATED-NON-REAL'`
- `journal(id,tx_id,debit,credit,amount,memo,ts,idem_key UNIQUE)` — debit = balance-increasing account
- `tx(id,kind,frm,to_acct,amount,currency,status,reason,idem_key UNIQUE,actor,auth,created,settled)`
  - every tx: unique ID, timestamp, source, destination, amount, currency, status, authorization record (`auth='sim-provider:v1'`), audit trail
- `audit(id,actor,action,detail,ts)` — append-only
- `budgets(actor,per_tx,daily,monthly,merchants,approvals,suspended)`
- `sessions(token,actor,role,expires)`

## Double-entry rules
- Transfer/payment: debit=recipient(+), credit=payer(−), same amount, same tx_id, atomic
- Opening grant: debit=new account, credit=`acct_equity` (NON-REAL source)
- Refund: debit=original payer(+), credit=original payee(−), original tx → REFUNDED, second refund → 409
- Invariant: Σ debits == Σ credits per tx; enforced by construction + `/api/reconcile` checks (negative assets, orphans, referential integrity)

## Transaction lifecycle
`PENDING` (reserved for real provider flow) → `SETTLED` → optionally `REFUNDED`. Failed ops never create journal rows. Simulated provider confirms inline (`sim-provider:v1`) — clearly labeled; a real provider would confirm via webhook only.

## Reconciliation
`GET /api/reconcile` (admin): negative asset balances, tx-without-journal, journal-without-tx. Verified clean after test suite (issues=[]).

## Seeded accounts (all SIMULATED)
acct_equity (NON-REAL source) · acct_treasury 1,000,000¢ · acct_devin 50,000¢ · acct_user_demo 5,000¢ · merchants: groceries/software/travel (₱0, accrue on payment)
