# OMEGA Visual Intelligence Engine — Phase Report
Date: 2026-11-28 · Lives in `fleet/vision/` alongside the existing service. Cinema untouched.

## Phase 1 — Renderer audit (documented)
- `cinema/render.py` (165 lines): PIL frame construction — palettes, parallax skyline layers, `figure()`, camera drift/zoom, letterbox. Deterministic per seed.
- `cinema/core.py` (339 lines): story → storyboard(frames) → TTS audio → scene clips → concat → ffmpeg grade → objective QA → Foundry archive.
- **Limitations:** figures are single-primitive silhouettes; no object library; no shadows/lighting model beyond gradients; no geometric knowledge representation.

## Phase 2 — Geometric knowledge engine: `vision/geo.py`
Primitives as structured data: `point/line/poly/circle/ellipse/rect/arc` + transform `T(tx,ty,s,r)` (translate/scale/rotate). Every shape = `{type, params, transform, style}` — serializable, reusable, deterministic.

## Phase 3 — Object construction: `vision/objects.py`
8 composite objects built from geo primitives, each returning shapes + component list + bbox:
`tree, bird (perch/fly), building (N floors + windows), vehicle, chair, human (stand/walk), cube_iso, gear`.
Registry: `objects.construct(kind, ...)`, `objects.place(obj, transform)`.

## Phase 4 — Scene intelligence: `vision/vscene.py`
`compose(scene)` — sky gradient, ground plane, depth-sorted object layers (0=bg…2=fg with scale falloff), drop shadows, radial+ambient lighting, camera pan/zoom. `cinema_to_vscene()` bridges screenplay scenes → construction specs (Phase 7).

## Phase 5 — Neural model integration
Already live: pollinations.ai hosted pretrained backend via `core.generate()` (proven: red-circle POC). Kept strictly separate from procedural path — every generation record carries `backend` label. Local training: impossible (no GPU/torch) — documented, not faked. Model comparison in GITHUB_AUDIT_REPORT.md §6–7.

## Phase 6 — Visual evaluation: `vision/veval.py`
Objective pixel checks: not_blank, per-object color-match-in-region, composition. Semantic identity explicitly listed under `unverifiable` — never claimed.

## Phase 7 — Cinema integration
`vscene.cinema_to_vscene()` converts a screenplay scene (palette/env/camera/figures) into a layered construction spec — demonstrated: noir city scene with 2 figures → `outputs/acceptance/t8_cinema_bridge.png` (7 objects placed). Cinema pipeline itself unchanged; the bridge is additive — future productions can swap the frame renderer for construction-based rendering per-scene.

## Phase 8 — Acceptance results (`outputs/acceptance/acceptance_results.json`)
| # | Test | Result | Time | Backend |
|---|---|---|---|---|
| 1 | red circle | PASS (eval: color+region) | 79ms | procedural-geo |
| 2 | blue cube (iso) | PASS | 57ms | procedural-geo |
| 3 | bird from components | PASS (wing/body/beak/eye) | 68ms | procedural-geo |
| 4 | human figure (walk) | PASS | 57ms | procedural-geo |
| 5 | detailed city (9 objects, 3 depths, lights, shadows) | PASS | 1.3s | scene composer |
| 6 | consistent character × 3 scenes | PASS (crop diff < tol) | 0.5s | scene composer |
| 7 | animated sequence | PASS — t7_flight.mp4 960×540, 36f@12fps | 6.6s | +ffmpeg |

API: `GET /api/objects` · `POST /api/construct {kind|scene}` · `POST /api/eval_construct {file,spec}` (marshal key required for writes). Files servable via `/file/outputs/...`.

## Honest boundaries
- "Bird/human" = geometric composites, recognizable but primitive — not figurative art
- Consistency test = deterministic spec reuse + lighting tolerance, not learned character model
- Neural path remains hosted-API only; no local weights, no training
- Shadows are flat offset silhouettes, not ray-traced
