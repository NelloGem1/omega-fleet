# KNOWN LIMITATIONS — Module 10 (vworld.py)

1. **No semantic recognition.** Categories/kinds are construction metadata. Nothing infers "bird" from pixels. VLM integration (`vlm.py`) remains a separate, honest-status path.
2. **Axis-aligned bboxes.** Rotated objects inflate bboxes; `rot!=0` placement rotates about object-space origin then re-anchors — approximate for large rotations.
3. **Object-level granularity.** Intra-object relations live in vstruct; scene-level inference sees whole-object bboxes unless `a_comp`/`b_comp` hints are declared.
4. **`behind` is not a relation.** It is represented via `depth` + `occlusion()`. Emitting a `behind` relation would require view-dependent reasoning not implemented.
5. **Temporal model is kinematic only.** No dynamics, no re-identification, no occlusion-aware prediction. `moving_toward/away` = one-step constant-velocity distance delta.
6. **Occlusion is approximate.** Bbox coverage fraction × draw order; concave shapes over-count.
7. **Transition detection is heuristic.** Fixed displacement/set-change thresholds; no learned shot-boundary detection.
8. **HUMAN_REVIEW unused.** Status exists; no confidence threshold currently routes ambiguous cases to it.
9. **Rendering is depth-sort only.** No z-buffer/painter refinement; overlapping translucent shapes composite in draw order.
10. **API is spec-in/spec-out.** `/api/world` trusts caller-provided kinds/positions; it does not parse images into scenes (that would be a perception module — not built, honestly absent).

## Failed experiments / corrections during development (recorded per mission)
- `geo.line()` positional width arg → TypeError; fixed to `width=` kwarg (3 sites).
- `supported_by` inference was single-direction (insertion order) → cube-on-table missed; made bidirectional.
- Declared rels dropped `a_comp`/`b_comp` hints in `SceneGraph.add()` → component-aware geom_check silently degraded to whole-bbox; preserved keys.
- Bird-on-branch: whole-object `above` correctly does NOT fire (trunk rises higher than the perch) — test rewritten to assert the *absence* of a false relation; component-level `supported_by` on `limb` verifies with gap=2.0px.
- First temporal occlusion run had reversed depth semantics (pedestrian drawn in front); corrected depth assignment.
