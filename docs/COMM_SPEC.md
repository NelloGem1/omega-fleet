# OMEGA MESH — UNIFIED COMMUNICATION SPECIFICATION (v1)

## Principles
1. **Services never call each other directly.** All cross-service work goes through the Orchestrator (:8905). Coupling is one-directional: service ← orchestrator.
2. **Every task is traceable.** `task_id` + `correlation_id` + optional `idem_key` on every call.
3. **Idempotent by contract.** Same `idem_key` → same `task_id`, no duplicate execution.
4. **Events are append-only.** `fleet/events.jsonl` — versioned, never mutated.
5. **Experiments are data.** Every orchestrated run → `fleet/experiments/experiments.jsonl`.

## Task envelope (POST /api/task)
```json
{
  "key": "<marshal.key — required>",
  "service": "intel|foundry|proof|whiteboard|...",
  "action": "solve|ingest|evidence|pipeline.*",
  "payload": { "...": "action-specific" },
  "idem_key": "optional-client-key",
  "correlation_id": "optional-parent-corr"
}
```
Response: `{"task_id":"task-…","correlation_id":"corr-…","status":"running"}`
Poll: `GET /api/task/<task_id>` → `{status: running|done|failed, result, error, ms}`

## Event schema v1 (`events.jsonl`)
```json
{"v":1,"id":"evt-…","ts":1730000000.0,"type":"task.start|task.done|task.failed|pipeline.step|audit|svc.health",
 "service":"intel","task_id":"task-…","correlation_id":"corr-…","idem_key":"…","data":{}}
```

## Experiment record (`experiments.jsonl`)
```json
{"v":1,"exp_id":"exp-…","ts":…,"task_id":"task-…","service":"…","action":"…",
 "params_hash":"sha256[:16]","result":"…","latency_ms":123,"verified":true}
```

## Auth model
- **marshal.key** (fleet/marshal.key): required for ALL orchestrator task submission and all mutating endpoints fleet-wide. Read-only health/events/experiments are public (they leak no secrets).
- Known limitation (AUDIT F1): key is visible in gateway HTML — bearer-token model, personal-fleet acceptable, rotate via `marshal.key` file if compromised.

## Route table (orchestrator → service)
| Task key | Route |
|---|---|
| intel.solve | POST :8903 /api/solve |
| intel.benchmark | POST :8903 /api/benchmark |
| foundry.ingest | POST :8904 /api/ingest |
| foundry.ingest_path | POST :8904 /api/ingest/path |
| foundry.stats | GET :8904 /api/stats |
| proof.assess_start | POST :8902 /api/assess/start |
| proof.evidence | POST :8902 /api/evidence/submit |
| proof.verify | GET :8902 /api/verify?token= |
| proof.profile | GET :8902 /api/profile?id= |
| whiteboard.draw | POST :8901 /api/draw (key passthrough required in payload) |

## Pipelines (multi-step, each step emits events)
- `pipeline.foundry_intel` — text → Intel solve → verified result ingested into Foundry (`dataset=intel-results`). **Foundry↔Intel integration.**
- `pipeline.proof_gate` — evidence → Proof examiner panel → status + events. **Proof↔pipeline integration.**
- `pipeline.foundry_gap_solve` — Foundry gap analysis + record scan → Intel solve attempts on math-like records.

## Health contract
Every service MUST expose `GET /health` → `{"ok":true,"service":"<name>"}` within 3s. Orchestrator `/api/health` aggregates all 8 services. Watchdog independently restarts dead services every 60s.

## Versioning
- Mesh events: `v` field (currently 1). Consumers must ignore unknown `v`.
- Service APIs: unversioned today (AUDIT gap). New orchestrator routes are the v1 contract; direct service calls are legacy/internal.
