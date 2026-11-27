# WORLD MODEL ARCHITECTURE — Module 10

```
                 ┌────────────────────────────────────────────┐
                 │              OMEGA FLEET                    │
                 │                                            │
 cinema.core ──► │ story() screenplay ─► figures/env/palette  │
 (real scenes)   │              │                             │
                 │              ▼                             │
 geo.py ────────►│ primitives (poly/circle/rect/arc/bezier)   │
                 │              │                             │
 objects.py ────►│ flat object lib (Module 3)                 │
                 │              │                             │
 vstruct.py ────►│ hierarchical objects: comps/poses/rels     │ (Phase 9)
                 │              │                             │
                 │   ┌──────────▼───────────┐                 │
                 │   │   vworld.py (M10)    │                 │
                 │   │ place → SceneGraph  │                 │
                 │   │ → relations/occcl   │                 │
                 │   │ → WorldModel (time) │                 │
                 │   └──────────┬───────────┘                 │
                 │              │                             │
 veval.py ──────►│ pixel-level eval (Module 4, unchanged)     │
 vscene.py ─────►│ layered compose/render (Module 5, unused   │
                 │   by vworld — vworld renders via flatten)  │
 server.py :8908 ┴── POST /api/world (marshal-key gated)      │
                 │                                            │
 mesh.py ───────►│ events.jsonl provenance stream             │
 orchestrator ──►│ :8905 health (integration check)           │
 foundry :8904 ─►│ experiment registry                        │
                 └────────────────────────────────────────────┘
```

## Data flow
1. **Construction** — `vworld.construct(kind)` from `VWORLD_LIB` (= `vstruct.LIB` + scene props: cube, table, branch, road, bicycle).
2. **Placement** — `place()` produces a world-anchored entry (bbox/centroid measured, not assumed).
3. **Scene graph** — `SceneGraph.add()` registers objects + declared rels; `relations()` merges declared (geom-checked) + inferred; `occlusion()` from depth order.
4. **Time** — `WorldModel.add_frame()` accumulates tracks/events/transitions.
5. **Verification** — `module10_demo.py` emits status-tagged checks; statuses: `EXECUTION_PASS / EVALUATION_PASS / EVALUATION_FAIL / HUMAN_REVIEW / UNAVAILABLE`.

## Provenance chain
Every object and relation records where it came from: `constructed` (library), `cinema_screenplay` (real `cine.story()` output), `api_spec` (HTTP caller), `declared_spec`, `inferred_bbox`, `temporal_track`. `mesh.emit('vision.world', ...)` writes the fleet event log.

## Integration points (tested)
- **Vision Engine**: same package, `POST /api/world` live on :8908 (marshal key required).
- **Cinema Engine**: `cine.story(...seed=11)` → real screenplay scene 'danger' → 2 figures placed as hierarchical humans + env buildings → `module10_out/i_cinema_world.png`.
- **Geometric Object Library**: all rendering via `geo`/`vstruct` — no parallel renderer.
- **Data Foundry**: `mesh.emit` event recorded.
- **Orchestrator**: health-checked at :8905 during demo.
