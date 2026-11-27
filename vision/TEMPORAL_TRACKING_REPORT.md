# TEMPORAL TRACKING REPORT — Module 10

Deterministic synthetic sequences via `WorldModel` (`vision/vworld.py`).

## Sequence A — vehicle approaches building (5 frames, dt=1.0)
- truck x: 200 → 290 → 380 → 470 → 560 (constant +90/step)
- Track: `frames_seen=5`, `velocity=[90.0, 0.0]`, `direction=[1.0, 0.0]`, speed 90
- `moving_toward building` emitted (confidence scaled by closing distance); `moving_away_from road` also emitted — road is a static surface the truck passes, geometrically consistent.
- Checks: identity tracked ✓, velocity ✓, unit direction ✓, temporal rels ✓, monotonic positions ✓, direction∥displacement ✓.

## Sequence B — bird flies away from branch (3 frames)
- bird x: 640 → 570 → 500, y: 268 → 238 → 208 (pose 'fly')
- `moving_away_from branch` emitted, provenance `temporal_track`.

## Sequence C — pedestrian occlusion (4 frames)
- pedestrian x: 430 → 500 → 600 → 720 crossing building (depth: ped=0 behind, building=1 front)
- Occlusion counts per frame: `[0, 0, 1, 0]` — detected only while bboxes overlap (frac 0.697 at peak), disappears after exit. Matches expectation.

## Transitions
`wm.transitions()` over the combined 12-frame model: 11 detected (>25px mean displacement between consecutive heterogeneous sequences — the sequence splices are real cuts). Within-sequence motion is continuous.

## Limitations (honest)
- Identity = caller-supplied stable `oid`; no re-identification after disappearance+reappearance under a new id.
- Constant-velocity model; no acceleration/occlusion-reasoning during tracking.
- `moving_toward` is geometric (distance decreasing), not intentionality.
- Transition threshold (25px mean displacement or set-change>1) is heuristic, tuned for these synthetic scenes.
