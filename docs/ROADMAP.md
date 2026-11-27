# OMEGA FLEET — UNIFICATION ROADMAP

## Phase 1 — DONE (this build)
- [x] Full audit (docs/AUDIT.md) — architecture, deps, APIs, health, security, gaps
- [x] Mesh v1 — versioned events, task/correlation/idem IDs, experiment log
- [x] Orchestrator :8905 — unified task plane, idempotent submission, async exec
- [x] Foundry↔Intel pipeline (`pipeline.foundry_intel`, `pipeline.foundry_gap_solve`)
- [x] Proof↔pipeline (`pipeline.proof_gate`)
- [x] Aggregated health (`/api/health`), event stream (`/api/events`), experiments (`/api/experiments`)
- [x] Integration test suite (`tests/test_fleet.py`)
- [x] Watchdog + gateway + funnel wiring

## Phase 2 — NEXT (recommended order)
1. **Service-side emit hooks** — add `mesh.emit()` calls inside proof/intel/foundry on key events (session start, credential issue, record ingest). Orchestrator currently sees tasks it runs; direct UI usage is invisible. ~30 lines per service.
2. **Fix AUDIT F2** — gateway `/go/webgoat` → `/WebGoat` path.
3. **Fix AUDIT F3** — intel verify-task solver gap for compound problems.
4. **Fix AUDIT F5** — remove dead `wsl` items from updater manifest.
5. **Dataset versioning** — add `dataset_version` column to foundry records; bump on schema/annotator change.
6. **Auth hardening** — stop embedding marshal.key in public HTML; use session token or header auth for mutating routes.

## Phase 3 — RESEARCH/SPEC (not built, honestly classified)
- Multi-agent runtime (corps agents as executing workers via orchestrator)
- Distributed task queue (SQLite → Redis/NATS when tasks > ~100/day)
- Knowledge graph engine (Foundry §8 — entity resolution across datasets)
- Video/audio annotation engines (Foundry §4 — needs ffmpeg/whisper pipeline)
- LLM-based problem decomposition for Intel Core (currently deterministic only)
- Dataset export formats: COCO/YOLO/Parquet/HuggingFace (JSONL/CSV done)
- Cross-OMEGA data API for external consumers (auth + rate limits first)

## Rollback
- Orchestrator is additive — no existing service modified except gateway APPS/watchdog SERVICES lists (revert = remove 2 lines each).
- `events.jsonl`/`experiments.jsonl`/`orchestrator.db` are new files; delete to fully remove.
- Backup before Phase 2 edits: `fleet/docs/` + `git` if repo initialized.
