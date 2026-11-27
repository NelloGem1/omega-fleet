# OMEGA Academy Presentation — Audit Report
*Audit performed 2026-11-27 ~14:45 MPST (UTC+8). Scope: `presentation/index.html`, `PRESENTER_SCRIPT.md`, `TECHNICAL_APPENDIX.md`, `VERIFICATION_AND_DEMO.md`.*

## 1. Fleet inventory reconciliation — CORRECTED

| Metric | Before | Verified live 2026-11-27 | Source |
|---|---|---|---|
| Watchdog-guarded services | "11" | **13** (incl. orchestrator, wallet, store, juice, dvwa) | `watchdog.py` SERVICES list |
| Orchestrator health-checked | implied 11 | **11** — but includes WebGoat :18081 (unguarded) and EXCLUDES orchestrator/wallet/store | `GET :8905/api/health` |
| Distinct running services | "11" | **14** (13 watchdog + WebGoat) | union of both sources |

Fixes applied: slide 4 ecosystem table gained Wallet/Store/PRIVATE-labs rows + reconciliation footnote; slide 12 "11 services" → "13 watchdog-guarded"; slide 14 roadmap "11 services" → "13 services"; slide 16 links gained :8909/:8910. Appendix architecture section rewritten with the real topology including funnel-vs-tailnet-only distinction.

## 2. Timestamps — CORRECTED
- `TECHNICAL_APPENDIX.md` claimed "verified live, **2026-11-28**" — future-dated. Corrected to **2026-11-27 MPST (UTC+8)**, the actual verification time.
- All new verification claims carry 2026-11-27 timestamps. No backdating performed.

## 3. Lean claims — AUDITED, mostly accurate
- ✅ Lean 4.36.0 + Lake 5.0.0 confirmed via `--version` (2026-11-27).
- ✅ Mathlib unavailability CONFIRMED: `lean_lab/` has no lakefile/.lake — disclosed in appendix §C and slide 7.
- ✅ Slide 7 already labeled 20/20 + 27/27 as "developer test report … pending independent reproduction" — correct, kept.
- ➕ Added disclosure: OmegaStore.lean/OmegaFreeChoice.lean prove *abstract models*; Python mapping is separate (docs referenced). Added to slide 7 + appendix §C.

## 4. Cross-engine verification (Sieve) — CORRECTED (was overstated)
- **Was:** slide 5 + script claimed Intel Core "independently verified" the claim.
- **Evidence** (`cinema/audit_evidence/edu/edu_comparison.json`):
  - trial_division script — independent algorithm ✅ counted
  - lean4_kernel (Prime50.lean, 6 decide proofs) — independent ✅ counted
  - animation_code_audit — shares sieve algorithm → **excluded as non-independent**
  - intel_service — `verified` status but opaque semantics → **DISPUTED**
- **Now:** slide 5, script, appendix §C2, and claims ledger all state "two independent methods, consensus; intel disputed" — matching the recorded verdict.

## 5. Claim audit — see `VERIFICATION_AND_DEMO.md` claims ledger (21 rows)
Statuses assigned: VERIFIED (re-checked live today) / DEVELOPER-REPORTED / PROPOSED / NOT IMPLEMENTED. No developer-reported result was promoted to independently verified.

## 6. Public safety — AUDITED
- ✅ No credentials, marshal.key value, private IPs, or internal logs found in presentation files (grep-verified).
- ✅ DVWA/juice documented as PRIVATE/tailnet-only — matches `tailscale serve status` ((tailnet only) on :8443/:10000).
- ⚠️ Pre-existing accepted risk restated: gateway HTML embeds the marshal key publicly — flagged in appendix §G and presenter don'ts ("don't display KEY during demo").
- ⚠️ Orchestrator :9905 is funnel-public — noted as exposed surface; no unrestricted task execution demo recommended.

## 7. Files modified
- `presentation/index.html` — 6 edits (ecosystem rows+footnote, sieve card, Lean sub-note, service counts ×2, final links)
- `presentation/PRESENTER_SCRIPT.md` — 2 edits (slide 5 sieve narrative, slide 12 count)
- `presentation/TECHNICAL_APPENDIX.md` — architecture rewrite, §C Mathlib/scope, new §C2 sieve evidence, test-evidence rows, §G funnel/key verification
- `presentation/VERIFICATION_AND_DEMO.md` — claims ledger rewritten (21 rows, timestamps, statuses), demo sequence + do's/don'ts updated
- `presentation/PRESENTATION_AUDIT_REPORT.md` — this file (new)

## 8. Acceptance criteria status
- ✅ Service counts agree with live inventory (13 guarded / 11 orchestrator-checked / 14 distinct — all stated)
- ✅ Dates accurate (2026-11-27 MPST, future-date bug fixed)
- ✅ Every quantitative claim has an evidence status in the ledger
- ✅ Lean limitations disclosed (no Mathlib; model-vs-implementation scope)
- ✅ Cross-engine verification explained precisely (independence exclusions recorded)
- ✅ No sensitive internal info added; labs stay private
- ✅ 16 slides intact — all `<section class="slide">` count = 16, navigation/notes/print JS untouched
- ✅ Opens locally — pure static HTML, no build step, no internal-service dependency to *render* (live links are optional demos)

## Remaining limitations (honest)
- "130+ academy modules" and image-vault "784 assets" remain DEVELOPER-REPORTED (not re-counted this audit).
- Test-suite counts (34/34, 20/20, 27/27) not re-run this session — labeled developer-reported throughout.
- Browser rendering not screenshot-verified; HTML validity preserved by targeted edits only.
