# STRUCTURAL INTELLIGENCE — Phase 9 Capabilities & Honest Boundaries

## What exists (IMPLEMENTED + TESTED, `vision/vstruct.py`)

| Capability | Mechanism | Evidence |
|---|---|---|
| Object hierarchy | parent/child component tree, local transforms composed up the chain | `world_tf`, `flatten` |
| Explicit relationships | 10 relationship types stored as data per object | `rels` lists; bird=12, human=10, vehicle=8 |
| Transformations | move/rotate/scale/hide/replace-component/pose bundles | `xform`, `set_pose`, `replace_component` |
| Structural validation | 12 error classes + 3 warning classes | `validate()` — 24/24 demo checks PASS |
| Pose demos | bird stand/fly/land, human stand/walk/sit, vehicle parked/moving, gear idle/spin, building day/night | 15 pose renders in `phase9_out/` |
| Negative tests | invalid parent, missing component, bad scale, symmetry violation — all DETECTED | report.json tests |
| Cinema integration | real `cinema.core.story()` screenplay → scene → hierarchical human figures rendered | `cine_fig_*.png`, report.cinema |

## What this is NOT (honest boundaries)

- **Geometric structure** ✅ — real: transforms, bboxes, containment math.
- **Rule-based relationships** ✅ — real but *declared*: a human wrote the rels; the system does not infer "beak is part of head" from pixels or names.
- **Semantic understanding** ⚠️ PARTIAL — components carry no meaning beyond cid/pos/shape; "wing" vs "tail" is a label, not knowledge. No affordance, function, or material reasoning.
- **Neural understanding** ❌ NOT IMPLEMENTED — no learned perception; validation is symbolic, not visual. A rendered wing-flap is not *seen* as a wing-flap by any model.
- **Physical simulation** ❌ NOT IMPLEMENTED — poses are keyframe transforms, not dynamics. `supports`/`rotates_around` are labels + validation hooks, not physics.
- **Overlap/symmetry checks** are heuristics — bbox-based, warn-level, not proof of visual correctness.

## Cinema integration detail
Input was NOT hand-invented: `cinema.core.story('a courier races to deliver a message through the neon city', seed=7)` generated a real 3-scene screenplay; scene 1 ('drift', env=violet) supplied 2 figures with positions/scale/pose, mapped into hierarchical `human` objects and rendered to `cine_fig_0/1.png`. The screenplay→vscene mapping path (`vscene.cinema_to_vscene`) remains the flat-object route; vstruct adds the structural route on top.

## Reproduce
```
cd fleet/vision && python phase9_demo.py
# -> phase9_out/: 18 PNGs + report.json (24/24 PASS, ~1ms/pose render)
```
