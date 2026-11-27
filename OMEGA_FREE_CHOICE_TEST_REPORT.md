# OMEGA Free Choice — End-to-End Test Report — 2026-11-27

Live API tests (urllib) against :8910/:8909 + `node --check` on SPA + Lean compile. No headless browser — DOM paths code-verified only.

## Results — ALL PASS
| Test | Result |
|---|---|
| Policy endpoint (public) | ✅ "choose exactly 2 of 3 free products", period 168h |
| T1 funding=0 order | ✅ `RESOURCE_PENDING`, payment ₱0.00, credits 0, **balance unchanged** |
| Admin set funding=100 | ✅ marshal.key works; **no-key → 403** |
| T2 2nd order same user | ✅ **429 allocation period not elapsed** |
| Rejections | ✅ []→"exactly 2" · [bread]→"exactly 2" · all-3→"exactly 2" · [bread,bread]→"duplicate" · [bread,xyz]→"invalid sku" |
| T4 valid order (funding=100) | ✅ `PREPARING`, balance still 25 (freemium untouched) |
| Advance | ✅ PREPARING→READY_FOR_DELIVERY; order detail shows **7 timestamped events** |
| JS syntax | ✅ `node --check` clean on store/index.html |
| Lean | ✅ OmegaFreeChoice.lean — 0 errors, std axioms only |
| Fleet regression | ✅ 34/34 (run after store changes earlier; store restart verified orders persist) |

## Order evidence
`ford_79516273a205913d` — selections [bread,jump], cost_estimate 20, funding_source SIMULATED-CREDIT, events: SELECTION_PENDING→ORDER_SUBMITTED→RESOURCE_VALIDATION→RESOURCE_PENDING→APPROVED→PREPARING (+advance→READY_FOR_DELIVERY).

## NOT verified
- Real browser rendering (no headless browser) — SPA logic reviewed, all API paths tested
- RESOURCE_PENDING→APPROVED re-queue after funding added (no auto-advance — documented limitation)
- Multi-user concurrent funding exhaustion
