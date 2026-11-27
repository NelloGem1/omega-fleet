# PHASE 11 — INDEPENDENT GROUND-TRUTH BENCHMARK REPORT

**Date:** 2026-11-27 · **Benchmark ID:** `bench_archive/summary.json` · **Scenes:** 10 (one per difficulty group) · **Tests:** 15/15 PASS (`tests/test_vision_bench.py`)

## Headline numbers (measured, not claimed)

| Metric | Value | Meaning |
|---|---|---|
| Detection F1 (benchmark predictor) | **0.925** | color-mask CCL, tol=50 |
| Precision / Recall | 0.893 / 1.000 | recall perfect; FP-driven precision loss |
| Count accuracy | 0.833 | per color-group blob counts |
| Bbox IoU (matched) | ~0.96 mean | benchmark-side predictor, NOT veval |
| GT independent verification | **10/10 scenes** | analytic point-in-shape re-derivation |
| veval.eval_spatial status | FAIL on 7/10 scenes | see findings — mostly TRUE evaluator errors |

## Phase 1 — seed & job provenance: FIXED + TESTED

**Bugs found in `seedsweep.py`:**
1. Async job IDs lived only in `JOBS{}` (memory) → **restart orphaned every running/completed job**; `/api/seed-sweep/{job}/results` 404'd after restart.
2. Sweep + candidate rows were written **only at completion** → a crash mid-sweep destroyed all evidence.
3. No `interrupted` state — dead sweeps were indistinguishable from finished ones.
4. Retry attempt seed (`seed+attempt`) was passed to the provider but only the loop seed was guaranteed recorded; provider request ID was never recorded.

**Fixes (all in `seedsweep.py`, server.py):**
- New `sweep_jobs` table (job_id→exp_id→status, persistent) + guarded `ALTER`s for `seed_requested`, `attempts`, `provider_request_id`.
- `run_sweep` writes `status='running'` row + job link **before** generating; each candidate INSERTed incrementally; final UPDATE to `done`.
- `recover_interrupted()` runs at server start → stale `running`→`interrupted`.
- `get_sweep` resolves job→exp via DB first (memory fallback kept).
- Every candidate now records `seed` (actual), `seed_requested`, `attempts`, `provider_request_id` (null + note: pollinations returns image bytes only — **UNAVAILABLE**, honestly recorded).

**Verified:** unit-level (a1–a7) + live API: `POST /api/seed-sweep` (procedural) → `sweepjob-ac794a4010` → job row `done`, exp `sweep-7d8fc35927`, candidates with sha256/eval persisted.

## Phase 2–3 — ground truth + independent evaluation

- `benchmark.py`: analytic shape model (`_verts`/`point_in`/`analytic_bbox`), PIL renderer, 10 spec'd difficulty groups, GT JSON separate from PNGs, occlusion computed geometrically.
- `bench_verify.py`: **second implementation** — re-derives every object's mask by analytic point-in-shape pixel tests (no PIL, no veval) → validates GT bbox/centroid before scoring. Shared assumption disclosed: same `_verts` geometry contract; verifies rasterization fidelity, not semantics.
- `benchrun.py`: predicts via independent color-mask CCL (4-conn flood fill — different from veval's stride-3 `_components`), computes P/R/F1, count accuracy, bbox IoU, color accuracy, FPR/FNR; runs `veval.eval_spatial` as evaluator-under-test; archives per-scene `record.json` with SHA-256 of PNG+GT+code versions; append-only `index.jsonl`.

## Phase 4 — difficulty group results (honest failures recorded)

| Group | Det F1 | Count acc | veval status | Finding |
|---|---|---|---|---|
| separate | 1.00 | 1.00 | FAIL* | *see bug #2 below |
| overlap | 1.00 | 1.00 | FAIL* | color-tolerance merge |
| similar_colors | **0.50** | **0.00** | FAIL | evaluator cannot separate #d42a2a/#c23a3a/#e03a3a — REAL limitation, recorded |
| shadows | 1.00 | 1.00 | FAIL* | *shadow color parsed wrong |
| partial_occlusion | 1.00 | 1.00 | FAIL* | *tol merge |
| sizes | 1.00 | 1.00 | PASS | — |
| boundary | 1.00 | 1.00 | FAIL* | clipped objects + tol |
| same_type_multi | 1.00 | 1.00 | PASS | — |
| ambiguous_shapes | 0.75 | 0.33 | FAIL | brown↔gray within tol → FP blob |
| contradictory | 1.00 | 1.00 | FAIL ✓ | **correctly rejected** the wrong spec (3 circles vs claimed 2) |

## Evaluator bugs the benchmark EXPOSED (the point of the exercise)

1. **Named colors are silently broken in `veval.eval_spatial`**: `geo.hx('red')` → default grey `(200,200,200)` → mask matches the light background → vacuous PASS. Benchmark now feeds hex colors; documented in `benchrun.py`.
2. **`tol=70` per-channel-sum merges distinct colors**: blue `(42,95,212)` vs green `(42,157,74)` differ by 200 < 210 → identical masks → count=2 for single objects. This caused most veval FAILs — they are TRUE evaluator errors, not benchmark artifacts.
3. **3-digit hex `#555` unsupported** by `geo.hx` → normalized to `#555555` in GT.
4. **`eval_spatial` ignores `count` key** (uses `min_count`/`max_count`) — spec-author trap, documented.
5. **GT centroid bug (fixed during dev)**: bbox-center ≠ triangle centroid; and off-frame objects needed clipped bboxes + visible-region centroids. Recorded in KNOWN_LIMITATIONS-style honesty.

## Status labels (Phase 8 requirement)

- **IMPLEMENTED:** benchmark generator, independent GT verifier, predictor, scorer, archive, provenance fixes, acceptance tests.
- **TESTED:** 15/15 acceptance checks; live API sweep; 10/10 GT re-verified.
- **VERIFIED:** seed/job persistence across simulated restart (`recover_interrupted` + DB resolution).
- **PARTIALLY VERIFIED:** bbox IoU uses benchmark predictor (not veval — veval emits no bboxes); relation accuracy is self-referential (no GT relations declared in specs yet).
- **UNVERIFIED:** semantic detection (evaluator has none — reported as such, not scored); provider seed determinism (pollinations gives no guarantee/request-id).
- **NOT IMPLEMENTED:** neural/learned evaluation, VLM-based scoring, semantic object identification.

## Honest bottom line

Geometric benchmark accuracy (F1 0.925) measures **color-mask blob detection**, NOT visual intelligence. The benchmark's real win: it caught that `veval`'s color tolerance merges distinct hues and that named-color specs silently pass against background — OMEGA's evaluator was grading leniently and the benchmark proved it.

## Files
- NEW `vision/benchmark.py`, `vision/bench_verify.py`, `vision/benchrun.py`
- MOD `vision/seedsweep.py` (provenance/persistence), `vision/server.py` (startup recovery)
- NEW `tests/test_vision_bench.py`
- DATA `vision/bench_out/` (PNGs+GT), `vision/bench_archive/` (append-only records+summary+index)
- Rollback: `git checkout` the two modified files; benchmark files are additive-only.
