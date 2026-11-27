# IMPLEMENTATION ROADMAP — OMEGA Digital Bank

## Done (simulation phase, 2026-11-27)
- [x] Double-entry ledger + journal + audit (bank.db)
- [x] Accounts/roles/kinds, suspend/resume
- [x] Transfers, payments, refunds — idempotent, atomic
- [x] Devin budget engine (caps, merchants, approvals, kill-switch)
- [x] Reconciliation + registration audit
- [x] Auth (PBKDF2 + bearer sessions, roles)
- [x] 14/14 simulation tests PASS
- [x] Watchdog-guarded on :8911, localhost-only (NOT funnel — deliberate)

## Next (pre-real gates)
- [ ] PENDING_APPROVAL queue + admin approve/reject endpoints (human-approval workflow completion)
- [ ] MFA (TOTP) for admin/devin roles
- [ ] Rate limiting on auth + payment endpoints
- [ ] Encryption at rest for PII; secrets manager for any future API keys
- [ ] Financial reports endpoint (CSV/PDF summaries, budget vs actual)
- [ ] Fraud heuristics (velocity checks, amount anomaly vs history)
- [ ] Per-scene… er, per-account budget views in a minimal UI

## Phase 7 — real provider integration (ALL gates required)
1. Select provider (Xendit recommended; PayMongo alternate)
2. Owner authorizes + completes provider KYC
3. Scoped API credentials → secrets store (never source/config/logs)
4. Legal/regulatory review (BSP posture, AML/CFT, data privacy)
5. Implement provider adapter behind existing `do_transfer` interface — payment stays PENDING until provider webhook confirms
6. Security test pass + transaction limits + approval policies
7. **Explicit human approval** before activation
8. Pilot with tiny limits → gradual ramp

## Explicit non-goals
- OMEGA will not become a licensed bank or e-money issuer
- No real-money movement in any current phase
- No customer funds custody
