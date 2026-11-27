# Claims Requiring Independent Verification + Demo Sequence
*Audited 2026-11-27 ~14:45 MPST (UTC+8). Statuses: VERIFIED (re-checked live now) / DEVELOPER-REPORTED / EXPERIMENTAL / PROPOSED / NOT IMPLEMENTED.*

## Claims ledger — status honesty

| # | Claim (as presented) | Status | Evidence / how to verify |
|---|---|---|---|
| 1 | 13 services watchdog-guarded; orchestrator health-checks 11 (+WebGoat unguarded); 14 distinct running | ✅ VERIFIED 2026-11-27 | `watchdog.py` SERVICES list + `http://127.0.0.1:8905/api/health` |
| 2 | Fleet tests 34/34 | 🟡 DEVELOPER-REPORTED | Run `fleet/tests/test_fleet.py` |
| 3 | Lean milestones 20/20 | 🟡 DEVELOPER-REPORTED | Run `fleet/tests/test_lean.py` |
| 4 | 27/27 archived proofs re-verified | 🟡 DEVELOPER-REPORTED | lean `/api/regression` |
| 5 | "2+2=5 → REJECTED" | ✅ reproducible | Submit claim via `:9906` UI |
| 6 | 60s film "The Last Broadcast" exists | ✅ verifiable | `:9907/file/prod-last-broadcast/movie_graded.mp4` |
| 7 | Red-circle POC passed eval | ✅ reproducible | `fleet/vision/.../red-circle-poc.eval.json` |
| 8 | Scene-forge vault = 784 images | 🟡 DEVELOPER-REPORTED | `fleet/vision/image_dataset` count |
| 9 | AI-to-AI peer collaboration | ❌ NOT IMPLEMENTED | Slide says PARTIAL — do not oversell |
| 10 | Image model training | ❌ NOT IMPLEMENTED | Requires GPU; slide says PLANNED |
| 11 | Global knowledge archive | 🟡 PROPOSED seed | Foundry = prototype, not "global" |
| 12 | Sustainable-city sim | ❌ PROPOSED only | Explicitly labeled |
| 13 | Mathlib-based proofs (primes etc.) | ❌ NOT possible yet | No lakefile/Mathlib in `lean_lab/`; honest-refusal demo |
| 14 | Sieve claim "15 primes in [2,50]" | ✅ VERIFIED by 2 independent methods | `cinema/audit_evidence/edu/edu_comparison.json` — trial_division + lean4_kernel agree; intel_service DISPUTED; code_audit excluded (non-independent) |
| 15 | Lean 4.36.0 + Lake 5.0.0 | ✅ VERIFIED 2026-11-27 | `lean.exe --version`, `lake.exe --version` |
| 16 | OmegaStore/OmegaFreeChoice proofs (0 errors, std axioms) | ✅ VERIFIED 2026-11-27 | `lean.exe OmegaStore.lean / OmegaFreeChoice.lean` + `#print axioms` |
| 17 | Store tests A–I, free-choice T1–T4 | 🟡 DEVELOPER-REPORTED | `OMEGA_END_TO_END_TEST_REPORT.md`, `OMEGA_FREE_CHOICE_TEST_REPORT.md` |
| 18 | Wallet+store live on funnel :8909/:8910 | ✅ VERIFIED 2026-11-27 | `tailscale funnel status`; `/health` returns ok |
| 19 | DVWA/Juice Shop tailnet-only (not public) | ✅ VERIFIED 2026-11-27 | `tailscale serve status` — `(tailnet only)` on :8443/:10000 |
| 20 | marshal.key embedded in gateway HTML | ✅ VERIFIED 2026-11-27 | `curl :8088/` contains `KEY='<key>'` — accepted risk, do not demo publicly |
| 21 | "130+ academy modules in omega-deck" | 🟡 DEVELOPER-REPORTED | Count `fleet`-adjacent omega-deck repo locally before presenting |

## Suggested public demo sequence (12 min)
1. **Gateway** (`ts.net`, 443) — dashboard, health cards (2 min)
2. **Lean Engine** (`:9906`) — type `2 + 2 = 5` → watch rejection; then `17 is prime` → watch honest refusal (3 min)
3. **Cinema** (`:9907`) — open a production, play the film (3 min)
4. **Vision** (`:9908`) — generate an image live, show backend label + pixel analysis (2 min)
5. **Wallet/Store** (`:8909`/`:8910`) — free-choice flow: pick 2 of 3, ₱0.00, RESOURCE_PENDING honesty (2 min)
6. **Close** — final slide, links, invitation (1 min)

## Presenter do's / don'ts
- ✅ Say "developer test report, pending independent reproduction" for test counts
- ✅ Demo the honest refusal — it's the strongest credibility moment
- ✅ Label every capability LIVE / EXPERIMENTAL / PROPOSED / PRIVATE
- ✅ For the sieve story, say "two independent methods" — never "Intel Core verified it" (its report was disputed)
- ❌ Don't call pollinations "our model" — it's a hosted third-party model
- ❌ Don't imply Lean verifies real-world claims — it verifies abstract models; Python mapping is tested separately
- ❌ Don't claim the archive is global — it's a working seed
- ❌ Don't demo destructive/security endpoints publicly; DVWA/Juice Shop are tailnet-only — do not re-expose
- ❌ Don't display the gateway page's embedded KEY during a public demo
