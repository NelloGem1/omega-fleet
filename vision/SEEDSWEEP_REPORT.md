# Seed-Sweep & Visual Verification Engine — Report
Date: 2026-11-28 · Module: `fleet/vision/seedsweep.py` + server endpoints + `tests_sweep.py`

## IMPLEMENTED
- `run_sweep(prompt, spec, candidates, start_seed, w, h, max_seconds, backend_pref, cancel_event)`
- Structured requirements → per-metric eval `{metric,expected,actual,pass,confidence,method,limitations}`
- Conflict detection (contradictory same-object requirements → SPEC_CONFLICT, zero generations)
- Transparent weighted scoring (7 buckets, configurable) + ranking; critical failures stay visible
- Neural retry w/ 4s backoff (1 retry); provider request/failure counters
- Async job API + sqlite archive (`vision.db`: sweeps + sweep_candidates, SHA-256 per image)
- Backend classes: HOSTED_NEURAL_MODEL / PROCEDURAL_RENDERER / PROCEDURAL_FALLBACK — never blurred
- Endpoints: POST /api/seed-sweep · GET /api/seed-sweep/{id} · /results · /cancel · GET /api/vision/metrics (marshal key on POST)

## TESTED (tests_sweep.py → outputs/sweeps/)
- A red circle: neural candidate scored 35 (best); 3 fallbacks scored 0 — ranking worked
- B circle-above-square, C cube, D three-trees, E bird-branch: executed; mostly procedural-fallback
- F contradiction: SPEC_CONFLICT detected, 0 generations ✅
- G procedural backend: all candidates labeled PROCEDURAL_*, zero neural claims ✅
- API live-verified: POST→202→persisted→GET full record; /api/vision/metrics: 8 sweeps, 28 candidates, **1 neural / 27 procedural**

## FAILED / HONEST FINDINGS
- Pollinations rate-limit is severe: ~1/16 candidates got neural backend even with retry+backoff
- Procedural fallback `_proc` ignores prompt semantics → near-zero scores (correct behavior, useless images)
- Shape classification = bbox heuristic only; 'cube perspective' unverifiable; bird-branch position UNVERIFIED
- HF Inference second provider: NOT IMPLEMENTED (requires API token — none available; no purchase per rules)
- run_async job-id ≠ sweep-id bug found & fixed (in-memory map; restart loses job handle — sweeps persist in db)

## VERIFIED vs PARTIAL
- VERIFIED: conflict detection, backend labeling honesty, ranking, persistence, API, metrics
- PARTIALLY VERIFIED: neural-path evaluation quality (only 1 real neural candidate scored)
- UNVERIFIED: semantic object ID, perspective detection, VLM descriptions (402/400 — unavailable)

## RESOURCE USE
CPU-only; ~12s/4-candidate sweep when fallback-dominated; ~7s per neural image; storage ~30KB/img JPEG

## NEXT STAGE
1. Second free provider or pollinations tier/patient retry schedule
2. ONNX nano-detector (CPU) for real object presence instead of color heuristics
3. Dashboard panel for sweep results in vision index.html
