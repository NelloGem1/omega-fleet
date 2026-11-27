# MODULE 10 — VISUAL WORLD MODEL & SCENE GRAPH INTELLIGENCE

**Status: IMPLEMENTED + TESTED** — `vision/vworld.py` (~430 lines), `vision/module10_demo.py`, live endpoint `POST /api/world` on :8908.
**Verification: 30/30 checks PASS** (`module10_out/ACCEPTANCE_RESULTS.json`). Modules 1–9 untouched.

## What Module 10 adds

Modules 1–9 gave OMEGA geometric primitives, parametric objects, scene composition, pixel evaluation, structural hierarchies (Phase 9), and QA. Module 10 adds the missing layer: **a structured representation of what is in a scene and how it relates** — the substrate for reasoning, animation, and simulation.

### Scene graph (`SceneGraph`)
- Unique object IDs (`oid`), category, kind, depth, pose, provenance, visibility.
- Per object: world-space **bounding box**, **centroid**, orientation, component count, hierarchy validity (`vstruct.validate`).
- **14 relationship types**: `above below left_of right_of inside contains overlaps near supported_by attached_to connected_to moving_toward moving_away_from`.
- Every relationship carries `confidence` + `provenance`:
  - `declared_spec` / `api_spec` / `cinema_screenplay` / `constructed` — authoritative, confidence 1.0, and **geometrically checked** when a predicate exists (`geom_check.consistent` + metric).
  - `inferred_bbox` — derived from measured bboxes only, confidence-scored.
  - `temporal_track` — derived from WorldModel velocity.
- **Unknown stays unknown**: relationships with no geometric evidence or declaration are simply absent. `behind` is intentionally NOT a relation type (it is a depth/occlusion fact, reported via `occlusion()`).

### Component-aware consistency
Declared relations may name components (`a_comp`/`b_comp`), e.g. bird `supported_by` branch.`limb`. `_rel_geom_check` then measures that component's world bbox (`comp_bbox`) — this is what lets "bird on a limb" verify even though the whole-tree bbox would misleadingly suggest the bird is embedded in the trunk.

### Temporal world model (`WorldModel`)
Sequence of SceneGraphs → per-oid tracks: positions, **velocity**, **direction**, speed, frames seen; events (appearance/disappearance/frame deltas); **occlusion** per frame (depth-ordered bbox coverage); **transition detection** (mean displacement / object-set change → `cut`/`whip`).

## Honest boundaries
- Geometric consistency ≠ semantic recognition. "bird"/"human" labels come from **construction metadata**, not perception. No neural net, no pixel→label inference.
- Bbox relations are 2D-axis-aligned approximations; rotated objects degrade gracefully (bbox grows).
- `moving_toward/away` uses constant-velocity prediction over one step — no acceleration model.
- Occlusion is bbox-overlap × draw order, not pixel-accurate.
- Tracking assumes stable oids (deterministic synthetic scenes); there is no data-association/re-identification across arbitrary video.
- `HUMAN_REVIEW` status exists but was not triggered — ambiguous cases should route there in future per-object confidence thresholds.

## Evidence
- `module10_out/report.json` — full scene dicts, relations with provenance/geom_check, temporal report.
- `module10_out/ACCEPTANCE_RESULTS.json` — 30 checks, status-tagged.
- `module10_out/*.png` — 7 renders incl. real cinema-screenplay scene.
- Live API proof: `POST /api/world` returned graph + `world-*.png` (verified 2026-11-27).
