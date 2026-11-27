# OMEGA Free Choice — Lean 4 Verification

**Toolchain:** Lean 4.36.0 (`C:\Users\neilh\.elan\bin\lean.exe`), file `fleet/lean_lab/OmegaFreeChoice.lean` — **compiles with 0 errors**.

## `#print axioms` output (real)
```
not_all_three            → [propext]
orbit_facts              → [propext]
delivered_implies_approved_path → [propext]
alloc_exact              → [propext]
submit_idempotent        → [propext, Classical.choice, Quot.sound]
```
Standard Lean axioms only — **no sorryAx, no admit**.

## Theorems ↔ spec items
| Spec | Theorem(s) | Proof |
|---|---|---|
| 1. exactly 2 | `valid_length`, `shape` ([x,y],x≠y) | structural |
| 2. ∈ catalog | `valid_in_catalog` | def |
| 3. not all 3 | `not_all_three` — 3 distinct can't fit in 2-nodup | rcases+simp_all |
| 3b. ≠ catalog | `selection_ne_catalog` | length 2≠3 |
| 4. pay ₱0 | `payment_zero` (mkOrder default) | rfl |
| 5. deduct 0 | `deduction_zero` | rfl |
| 6. DELIVERED path | `orbit_facts` + `delivered_implies_approved_path` | `decide` (kernel) |
| 7. inventory ≥0 | `alloc_nonneg/exact/no_overdraw/unchanged` | Nat lemmas |
| 8. no dup submit | `submit_idempotent`, `submit_records` | if_pos/if_neg |

## Item-6 honest scope
Model uses deterministic `advance`/`approve` orbit; `decide` kernel-evaluates the orbit — DELIVERED from APPROVED takes exactly 4 steps and APPROVED only via the approve edge from RESOURCE_PENDING. This proves the *model's* path property, NOT that Python's ftrans implements it — see implementation mapping (test report).

## Limitations
- `not_all_three` proves no 2-nodup list contains all 3 — relies on `simp_all`+`reduceCtorEq` (kernel-checked, fine)
- RESOURCE_PENDING→APPROVED funding edge modeled as total `approve` fn; real funding check is Python-side
- Orbit is bounded compute (`decide`), not an infinite-path theorem
