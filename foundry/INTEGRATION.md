# OMEGA DATA FOUNDRY — Repository Audit & Integration Map

Audited: actual repo trees via GitHub API + local `scene-forge` clone. Not assumed from docs.

## 1. Repo-by-repo findings

### prime-visual-proof (2 files)
- `index.html`, `verify.html` — self-contained prime-number visual proofs.
- **Data value:** generated mathematical datasets (prime tables, modulo patterns).
- **Reuse:** proof-generation scripts → math dataset source. No backend; static.

### omega-ai-network (large)
- `ai_network/` — `agents/agents.py`, `bus.py`, `protocol.py`, `proofledger` — **agent message bus + protocol + proof ledger**. Directly reusable as the annotation-agent coordination layer.
- `autonomous_purchasing/` — full economic engine: `core/{alloc,discovery,evaluate,improve,ledger,needs,negotiation,pay,portfolio,risk,secrets,subscriptions}.py` + `providers/{aws,brave_search,namecheap,tavily,vercel,wikipedia}.py` + `data/{capabilities,objectives}.json`. **This is the economic-intelligence engine the Intel spec listed as SPEC — it already exists.**
- `DATA_SOURCES.md`, `DESIGN.md`, `MASTER_SYSTEM.md` — design docs.
- **Reuse:** agent bus/protocol for UDAA multi-annotator; purchasing core for future data-acquisition economics; proofledger pattern for annotation verification.

### scene-forge (local clone)
- `scene_forge.py` — render-farm HTTP server (ThreadingHTTPServer), job queue, PIL-based frame rendering.
- `image_vault.py` + `vault/*.webp` — deduplicated image vault (hash-named files).
- `video_dna.py` + `dna/*.json` — **video-DNA style extraction**: exactly the "understand what data represents" pattern Foundry needs.
- `fetch_stock.py`, `fetch_footage.py` — stock/footage acquisition connectors (authorization-aware).
- `vault_reel.py`, `SCENE_CRAFT.md`.
- **Reuse:** acquisition connectors, vault dedup pattern, DNA-extraction approach → multimodal annotation.

### omega-deck (= local `fleet/`)
- `academy/*.html` — 63 learning modules (already served).
- `learning/`, `agents/`, `corps.py`, `sentry.py`, `whiteboard/`, `world/`, `ainet/` — live fleet services.
- **Reuse:** knowledge corpus for language annotation; sentry detection patterns → anomaly annotation; already-integrated.

### simscale-bug-bounty-recon (3 files)
- `simscale_openapi.json` — **API spec dataset** (annotation source: endpoint inventory).
- `SIMSCALE_RECON.md`, `dash.js`.
- **Reuse:** API-spec connector + structured security dataset.

### movie-moments-studio (assets-heavy)
- `assets/_io2_whisper/`, `_w_*` — whisper transcripts (audio→text annotations exist).
- `analyze_short.py`, `analyze_short2.py`, `avatar_scene.py`, `EMOTIONAL_ANALYSIS.md` — emotion/arousal annotation pipeline.
- `_io2_rms.npy`, `_io2_clips.json` — acoustic features.
- **Reuse:** audio annotation exemplars, emotion-label schema, whisper-integration pattern.

## 2. Integration verdict

| Foundry need | Existing component | Action |
|---|---|---|
| Agent coordination | omega-ai-network `bus.py`+`protocol.py` | ADOPT pattern (reimplement lightweight; repo is research-grade) |
| Dedup/vault | scene-forge `image_vault.py` hash-naming | REUSE hash-dedup scheme |
| Content understanding | scene-forge `video_dna.py` | EXTEND → modality annotators |
| Audio→text | movie-moments whisper assets | REUSE schema; whisper not installed locally |
| API-spec data | simscale_openapi.json | INGEST as dataset |
| Math data | prime-visual-proof generators | INGEST pattern |
| Knowledge corpus | omega-deck academy/learning HTML | INDEX as language-annotated docs |
| Economic layer | autonomous_purchasing core | LINK (future: fund data acquisition) |

**Nothing destroyed, nothing overwritten.** Foundry reads repos as data sources; writes only to `fleet/foundry/`.

## 3. Common data schema (v0.1)

```json
Record = {
  "id": "sha256(content)[:16]",
  "modality": "text|code|math|json|image|audio|video|api-spec|mixed",
  "source": {"repo": "...", "path": "...", "url": "...", "license": "...", "fetched": ts},
  "content_ref": "raw stored separately (foundry/raw/)",
  "content_hash": "...",
  "size_bytes": n,
  "annotations": [{"label": "...", "confidence": 0-1, "annotator": "system|human|model",
                   "status": "ai-generated|human-reviewed|expert-verified|reproduced",
                   "evidence": "...", "ts": ...}],
  "quality": {"dedup": true, "consistency": "...", "uncertainty": 0-1, "flags": []},
  "provenance": {"transforms": [...], "versions": {...}},
  "dataset": "name@version"
}
```

Raw content preserved separately from annotations — per spec §9.

## 4. Phased plan

- **P0 (this build):** schema + sqlite store + modality detection + heuristic
  annotators (text/code/math/json/api-spec) + dedup + quality flags +
  JSONL/CSV export + HTTP API/UI. One working vertical slice.
- **P1:** repo connectors (clone→ingest scene-forge vault sample, simscale
  openapi, academy HTML index), human-review queue UI.
- **P2:** adopt ai_network bus for parallel annotator agents; whisper/audio
  annotator if whisper available; image annotator via PIL metadata.
- **P3:** active-learning gap detection (reuse intel.core lessons pattern),
  synthetic-data lineage tracking, HF-format export.
- **P4:** knowledge graph links across foundry↔proof↔intel↔academy.

## 5. Technical limitations (honest)

- No ML models locally (no torch/whisper guaranteed) → annotators are
  heuristic/rule-based v0.1; LLM annotator is a pluggable slot.
- "Understand unseen modalities" — not claimed; unknown modality →
  `unclassified` label + human-review flag (per spec, no invented classes).
- Video/audio content annotation requires transcoders/models — deferred to P2.
