# OMEGA–CHATGPT COLLABORATIVE INTELLIGENCE PROTOCOL — Final Report

## Phase 2 — Architecture inspection (what already existed)

| Existing | Reused for |
|---|---|
| `knowledge/kg.py` + kb.db (FTS5, verification statuses, provenance) | Agent A evidence source + verifier lookups |
| `mesh/mesh.py` (marshal.key auth, event audit) | All write endpoints gated; audit events |
| `vision/vlm.py` pattern (pollinations OpenAI-style API) | Agent B LLM proxy path |
| `vision/authz.py` gateway | Pattern for approval-gated privileged ops (not needed here — research ops are low-risk) |
| `watchdog.py` service registry | collab :8914 registered |

**Missing (built):** research doc schema, versioned immutable archive,
cross-examination engine, independent verifier, joint report generator,
collaboration dashboard.

**ChatGPT integration reality:** OMEGA has NO direct ChatGPT API access.
Two honest paths implemented:
1. **Exchange workflow** — external agent submits schema-validated JSON via
   `POST /api/research/<id>/external_doc`. This is how real ChatGPT
   participates: user pastes question+doc or uses API. Documented, tested.
2. **LLM proxy** — `POST .../external_llm` calls pollinations text API.
   Output labeled `external_llm:pollinations (NOT ChatGPT)`. Real model,
   real output, honest identity.

## Components (all new, `fleet/collab/`)

- `core.py` — sqlite research.db (researches/documents/challenges/
  verifications/reports/audit), strict 12-section schema validation,
  evidence-class enum, secret redaction before storage, immutable
  sha256-named archive files, versioned docs (never overwritten).
- `agent_omega.py` — Agent A: FTS5 kb search + fleet-doc scan → findings
  doc, all claims OBSERVATION with `local_kb:`/`local_file:` provenance.
- `agent_ext.py` — Agent B: exchange import + pollinations LLM proxy.
- `cross.py` — deterministic rule-based cross-examiner (unsupported
  elevation, weak-class/certainty-language tension, missing methodology).
  Records agree/disagree/partial with reasons; idempotent.
- `verify.py` — independent checks: real kb.db lookups, file existence +
  sha256, honest UNAVAILABLE for unfetchable URLs. Never repeats conclusions.
- `report.py` — joint report: agreements, preserved disagreements,
  verification summary, conservative verdict enum.
- `server.py` :8914 + `index.html` dashboard.

## Live integration test (real, not mock)

Research `res-df11da70a710da1c` — "Is benchmark F1=0.925 semantic recognition?"
- OMEGA findings: 13 claims, all local-provenance OBSERVATION
- External LLM (pollinations, 22s): 3 claims, schema-valid, honestly labeled
- Cross-examination both directions ran; verifier: 16 checks →
  13 SUPPORTED (local files exist+hashed), 3 UNVERIFIED
- Joint report v1: **SUPPORTED BUT INCOMPLETE**

## Test results — `tests/test_collab.py` → 29/29 PASS

Schema rejection, provenance retention, version preservation, disagreement
preservation, idempotent challenges, honest UNAVAILABLE verification, no
fabricated VERIFIED, report versioning, secret redaction in archive,
failed-status recording, audit trail, archive integrity.
Server endpoints exercised live (create/findings/llm/cross/verify/report).

## Security

- All mutations require marshal.key; bad key → 403 + audit event.
- Agent identity self-declared (documented limitation — no crypto binding).
- Secrets redacted before doc storage; marshal.key never in exports.
- Documents immutable-versioned; reports versioned; audit log append-only.

## Known limitations (honest)

- **NOT ChatGPT**: external_llm is pollinations-hosted model. Real ChatGPT
  participation = exchange workflow (user-mediated paste/API). No OpenAI
  credentials configured — dependency reported, not faked.
- Cross-examiner is rule-based, not an LLM reasoner — catches structural
  unsupported claims, not subtle logical errors.
- Verifier v1 cannot fetch URLs → external web claims stay UNAVAILABLE.
- Agent A has no web access; its findings are local-archive only.
- UI buttons for "external cross-examine" use same rule engine — real
  ChatGPT critique arrives as an imported challenge/findings doc.

## Reproduction

```
python fleet/collab/server.py   # :8914
python tests/test_collab.py     # 29 tests
# dashboard: http://127.0.0.1:8914 (preview open in Devin)
```
