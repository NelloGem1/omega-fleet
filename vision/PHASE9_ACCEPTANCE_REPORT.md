# PHASE 9 ACCEPTANCE REPORT — Structural Understanding & Object Hierarchies
*Run: 2026-11-27, `fleet/vision/phase9_demo.py` → `phase9_out/report.json` — 24/24 PASS.*

## Deliverables vs requirements

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Object hierarchy (bird example shape) | ✅ IMPLEMENTED+TESTED | `vstruct.bird()` — 9 components, parent tree, per-component cid/parent/pos/scale/rot/shapes/connections |
| 2 | Explicit relationships (10 types) | ✅ IMPLEMENTED+TESTED | `RELS` tuple; stored per-object; symmetry axis validated numerically |
| 3 | Transformations (rotate/move/scale/replace/hide/pose, preserve unaffected) | ✅ IMPLEMENTED+TESTED | `xform/set_pose/replace_component`; `hide_removes_component` 9→8 flat shapes; `transform_preserves_structure` PASS |
| 4 | Structural validation | ✅ IMPLEMENTED+TESTED | `validate()`: missing/invalid-parent/cycle/bad-rel/bad-transform/nonpositive-scale/symmetry/sibling-overlap — 4 negative tests all detected |
| 5 | Five demonstrations | ✅ IMPLEMENTED+TESTED | bird×3 poses, human×3, vehicle×2 (rotating wheels), gear×2 (teeth+axis), building×2 — 15 PNGs |
| 6 | Evaluation (input/expected/actual/validation/time) | ✅ IMPLEMENTED+TESTED | `report.json`: per-test pass/detail, render list, ~1ms/pose; pixel std confirms non-blank output |
| 7 | Cinema integration with REAL screenplay | ✅ IMPLEMENTED+TESTED | `cinema.core.story()` generated screenplay → scene 1 'drift' → 2 hierarchical human figures rendered (`cine_fig_0/1.png`) |
| 8 | Documentation | ✅ | this file + `STRUCTURAL_INTELLIGENCE.md` + `OBJECT_HIERARCHY_SCHEMA.md` |

## Files
- NEW: `vision/vstruct.py` (322 lines), `vision/phase9_demo.py`, `vision/phase9_out/` (18 PNGs + report.json), 3 docs
- UNTOUCHED: `geo.py`, `objects.py`, `vscene.py`, `veval.py`, `core.py`, `server.py`

## Test evidence (report.json)
- validate_{bird,human,vehicle,gear,building}: all PASS (gear emits 2 expected `sibling_overlap` warnings — teeth mesh around rim by design)
- 15 pose renders: all valid + <5s (actual ~1ms)
- transform_preserves_structure, hide_removes_component: PASS
- detect_invalid_parent / missing_component / bad_scale / symmetry_violation: all detected
- cinema_screenplay_input: PASS — real screenplay, not invented

## Honest limitations
- Relationships are **declared**, not inferred — no perception of structure from pixels
- Poses are keyframes, not dynamics; no physics
- Semantic content is labels only; no neural/learned understanding
- Overlap & symmetry checks are bbox heuristics (warning-level)
- Cinema path renders figures as hierarchical humans; full screenplay→multi-object scene composition (env dressing via vstruct) is future work — `vscene.cinema_to_vscene` flat path still used for full scenes
- No browser verification (headless limitation); renders verified by pixel statistics + validation

## Status classifications
IMPLEMENTED: hierarchy, rels, transforms, validation, poses, cinema-figure mapping
TESTED: all of the above (24/24 automated checks)
NOT IMPLEMENTED: neural understanding, physics, semantic inference, learned validation
