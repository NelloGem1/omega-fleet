# OMEGA FLEET — UNIFICATION AUDIT
**Date:** 2026-11-27 · **Auditor:** Devin (FORGE) · **Method:** source inspection + live endpoint testing
**Rule compliance:** audit-first, no rewrites performed. All findings verified against running services.

---

## 1. CURRENT ARCHITECTURE DIAGRAM

```
                        ┌─────────────────────────────┐
                        │   TAILSCALE FUNNEL (public) │
                        │  ts.net :443/:8443/:10000/  │
                        │  :9902/:9903/:9904          │
                        └──────────────┬──────────────┘
                                       │
┌──────────────────────────────────────▼──────────────────────────────────────┐
│                          GATEWAY  :8088  (gateway.py)                        │
│  launchpad UI · /go/<app> redirects · /file/<key> · /launch (marshal.key)    │
│  vitals (psutil) · fleet_version fingerprint · updater sweep 6h · sentry    │
└───┬──────────┬──────────┬──────────┬──────────┬──────────┬──────────────────┘
    │          │          │          │          │          │
    ▼          ▼          ▼          ▼          ▼          ▼
WHITEBOARD  PROOF     INTEL     FOUNDRY   JUICE     DVWA     WEBGOAT
:8901       :8902     :8903     :8904     :3000     :4280    :18081
(SSE bus)   (sqlite)  (sqlite)  (sqlite)  (node)    (php)    (java jar)
    │          │          │          │
    └──────────┴──────────┴──────────┘
                 ▲
        WATCHDOG :—  (watchdog.py, 60s loop, auto-restart)
                 ▲
   SIDE SYSTEMS (file/CLI, no ports):
   sentry.py · updater.py · corps.py · marshal_codec.py · uprint.py
   agents/ experience/ ainet/ world/ learning/ knowledge/ academy/
```

## 2. SERVICE DEPENDENCY GRAPH

```
gateway ──reads──► status.json, agents_status.json, sentry_stats.json,
                   updater status.json, vitals (psutil), fleet files
watchdog ──HTTP health──► gateway, whiteboard, juice, dvwa, proof, intel, foundry
whiteboard ──imports──► sentry (best-effort)
gateway   ──imports──► sentry, psutil (best-effort)
proof     ──reads──► marshal.key (appeal resolve only)
updater   ──reads──► manifest.json → writes status.json, updater.log
corps     ──writes──► agents/roster.json → agents_status.json, experience/*.md
```

**Cross-service data flow today: NONE.** Services are islands.
Proof never talks to Foundry. Intel never sees Foundry data. Gateway only *displays* status — it does not orchestrate.

## 3. API INVENTORY (verified live)

| Service | Port | Auth | Endpoints (verified) |
|---|---|---|---|
| gateway | 8088 | marshal.key on /launch,/update,/ainet/review | GET / /status.json /healthz /vitals.json /sentry.json /updater.json /agents.json /version.json /world /ainet /learning/* /file/* /go/* · POST /update /ainet/propose /ainet/review |
| whiteboard | 8901 | marshal.key on POST /api/draw | GET / /events(SSE) /health · POST /api/draw |
| proof | 8902 | key on /api/appeal/resolve | GET / /health /api/taxonomy /api/profile /api/frontier /api/capabilities /api/credentials /api/verify /api/evidence /api/appeals /api/consistency /api/audit · POST /api/assess/start /api/assess/answer /api/evidence/submit /api/appeal /api/appeal/resolve |
| intel | 8903 | none | GET / /health /api/architecture /api/lessons /api/metrics /api/problems /api/audit · POST /api/solve /api/benchmark |
| foundry | 8904 | none | GET / /health /api/stats /api/gaps /api/records /api/export/jsonl /api/export/csv /api/integration /api/audit · POST /api/ingest /api/ingest/path /api/review |
| juice | 3000 | app-native | REST + socket.io (third-party) |
| dvwa | 4280 | app-native | PHP app (lab) |
| webgoat | 18081 | app-native | /WebGoat path prefix |
| watchdog | — | — | file-based, no HTTP |
| sentry | — | — | library import + detections.jsonl |
| corps | — | — | CLI only |
| updater | — | — | CLI + status.json |

**Schema versioning: NONE anywhere.** No `v1` prefixes, no schema IDs.
**Correlation/trace IDs: NONE.** No task IDs, no idempotency keys.
**Structured logging: PARTIAL.** sentry detections.jsonl + updater.log + watchdog.log are plain text; service DBs have audit tables (proof/intel/foundry) but no shared event format.

## 4. HEALTH-CHECK REPORT (live-tested 2026-11-27)

| Service | Port | /health or / | Result |
|---|---|---|---|
| gateway | 8088 | /healthz | ✅ 200 `{"ok":true}` |
| whiteboard | 8901 | /health | ✅ 200 + live client count |
| proof | 8902 | /health | ✅ 200 `omegaproof` |
| intel | 8903 | /health | ✅ 200 `omegaintel` |
| foundry | 8904 | /health | ✅ 200 `foundry` |
| juice | 3000 | / | ✅ 200 |
| dvwa | 4280 | / | ✅ 302 → login (normal) |
| webgoat | 18081 | /WebGoat | ✅ 302 (ALIVE — see F2) |
| funnel :443/:8443/:10000/:9902/:9903/:9904 | remote | / | ✅ all proxy live |

**Functional spot-checks:** intel `/api/solve` 6*7 → verified 42 ✅ · foundry stats 5 records/5 modalities ✅ · proof taxonomy 10 domains ✅ · sentry 21 alerts logged ✅ · updater 13 manifest items tracked ✅ · corps 7 agents ✅

## 5. SECURITY ASSESSMENT

**GOOD:**
- marshal.key gates destructive endpoints (/launch, /update, /ainet/review, whiteboard draw, proof appeals)
- Sentry grid fingerprints 9 attack rule classes; 21 real detections logged
- proof/intel/foundry bind 127.0.0.1 only; funnel is the sole public edge
- Secrets redaction in Foundry; keys never served over API
- DVWA/Juice/WebGoat are intentionally-vulnerable labs — isolated on own ports, not in APPS write-paths

**FINDINGS:**
- **F1 (MED):** gateway `Access-Control-Allow-Origin: *` on all responses incl. authenticated POSTs — any website can call /update if it knows the key; key is embedded in INDEX HTML (`__KEY__`) so it is **publicly visible** to anyone who loads the dashboard. Remote funnel makes this reachable from internet. Mitigation needed: key-in-URL is bearer-token model; acceptable for personal fleet but must be documented as such.
- **F2 (LOW):** gateway `/go/webgoat` → `localhost:18081/` returns 404; real app at `/WebGoat`. Status shows "up" correctly but launch link is broken.
- **F3 (LOW):** intel `/api/solve` verification subtask returns `no solver` — a verify-task is created that no solver can execute; status still reports "verified" because the *solve* task self-verified. Verify path is partially decorative for compound problems.
- **F4 (LOW):** `status.json` marks file-apps (encyclopedias) as `false` — cosmetic only, UI overrides.
- **F5 (INFO):** updater manifest still contains `wsl` items — WSL is deleted; those checks will always report DRIFT. Dead config.
- **F6 (INFO):** proof server binds 127.0.0.1 but funnel exposes it publicly — `/api/profile?id=` is enumerable (learner IDs are guessable strings). No rate limiting.

## 6. DUPLICATE / MISSING FUNCTIONALITY

**Duplicates:** none harmful. `is_up()` in gateway vs watchdog `up()` — two health checkers, fine.

**MISSING (the real gap):**
- No orchestrator — nothing can say "ingest this → annotate → solve → verify → credential" as one pipeline
- No shared event bus / structured event log across services
- No experiment tracking (intel has metrics, foundry has records, proof has sessions — unlinked)
- No unified auth — marshal.key in 4 places, re-implemented per service
- No API versioning anywhere
- No integration tests — services were verified by hand
- No resource limits on task execution (intel workers param unbounded-ish)
- Dataset versioning: foundry records have ts but no dataset version field
- Knowledge graph: specified in Foundry §8, not built

## 7. GAP → IMPLEMENTATION MAP (this build)

| Gap | Fix | Where |
|---|---|---|
| Orchestration | `orchestrator.py` :8905 — task IDs, idempotency, correlation IDs, retries | fleet/orchestrator.py |
| Event bus | `mesh.py` — versioned JSONL event schema, `events.jsonl` | fleet/mesh/mesh.py |
| Health aggregation | orchestrator `/api/health` polls all services | orchestrator |
| Foundry↔Intel | `pipeline.annotate_solve` task: foundry record → intel solve → annotation back | orchestrator |
| Proof↔pipeline | `proof.assess` task + credential events into event log | orchestrator |
| Experiment tracking | `experiments/experiments.jsonl` — every orchestrated run recorded | mesh |
| Auth unification | mesh `auth.py` — single marshal.key verifier for orchestrator routes | mesh |
| Tests | `tests/test_fleet.py` — live integration suite | fleet/tests/ |
| Docs | this file + COMM_SPEC.md + ROADMAP.md | fleet/docs/ |

**Deliberately NOT built (honest scope):** multi-agent runtime, distributed task queue, dataset versioning UI, knowledge graph engine, LLM-based decomposition — classified SPEC/RESEARCH in ROADMAP.md.
