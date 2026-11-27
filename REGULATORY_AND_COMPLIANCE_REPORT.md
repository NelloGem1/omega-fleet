# REGULATORY & COMPLIANCE REPORT — OMEGA Digital Bank

*Not legal advice — engineering assessment for review. Date: 2026-11-27.*

## What OMEGA is NOT
- Not a bank, not an e-money issuer, not a BSFI — no BSP license held or claimed
- Does not hold real funds — every balance is tagged SIMULATED-NON-REAL
- Does not execute real transactions — provider layer is stubbed/disabled

## BSP context (researched)
- BSP regulates BSFIs under NRPS framework + AML/CFT rules
- Retail payments in PHP via licensed institutions/aggregators
- Becoming a payment facilitator at scale would require BSP engagement — out of scope

## Compliance posture for simulation phase
- ✅ No real money movement — zero regulatory trigger
- ✅ No customer funds held — internal ledger only
- ✅ No PII beyond email+password hash (simulation accounts)
- ✅ Audit trail on all financial operations
- ✅ Secrets: none held; tokens are local sim credentials

## Gates before ANY real integration (Phase 7 checklist — all currently UNMET)
1. Licensed provider selected (Xendit/PayMongo candidate) ☐
2. Account owner authorization ☐
3. Provider API permissions reviewed ☐
4. Legal/regulatory assessment by qualified counsel ☐
5. Security testing passed ☐
6. Transaction limits + approval policies configured ☐
7. Explicit human activation approval ☐

## Data protection notes
- PHP is the target currency; amounts in integer centavos (no float money)
- Before real use: encrypt-at-rest for PII, secrets manager for API keys, MFA, rate limiting, formal pentest — all NOT IMPLEMENTED
