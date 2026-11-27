# OMEGA Academy — Technical Appendix
*Evidence behind the presentation. All figures from live systems, developer test reports, or labeled estimates.*

## A. Fleet Architecture (live-verified 2026-11-27 ~14:43 MPST, UTC+8)

```
Internet ── Tailscale Funnel (443 + :9902–9908, :8909, :8910) ──> Gateway :8088 (0.0.0.0)
   Tailnet-only (serve, NOT funnel): :8443 DVWA, :10000 Juice Shop
                                          │ proxies / serves cards
   ┌─────────────── 127.0.0.1 services (watchdog-guarded, 13 total) ──────┐
   │ gateway:8088 whiteboard:8901 proof:8902 intel:8903 foundry:8904     │
   │ orchestrator:8905 lean:8906 cinema:8907 vision:8908                │
   │ wallet:8909 store:8910                                              │
   │ unguarded extra: webgoat:18081 (orchestrator-registered only)       │
   │ training labs: juice:3000 dvwa:4280 (watchdog-guarded, tailnet-only)│
   └────────────────────────────────────────────────────────────────────┘
   Shared mesh: events.jsonl + experiments.jsonl (fleet/mesh/mesh.py)
   Auth: marshal.key bearer token on sensitive endpoints
```

**Count reconciliation (queried live):** watchdog `SERVICES` = 13 entries (incl. orchestrator itself). Orchestrator `/api/health` registers 11 services — it includes WebGoat but excludes orchestrator, wallet, and store. Union of running services = 14. Wallet/store were added after the original "11 services" claim; the presentation previously conflated these numbers.

Orchestrator routes: `foundry_intel`, `proof_gate`, `foundry_gap_solve`, `lean.verify`, `cinema.produce`, `vision.generate`. Task IDs + idempotency keys + correlation IDs on every job.

## B. Test Evidence (developer's own reports — pending independent reproduction)

| Suite | Result | Location |
|---|---|---|
| Fleet integration | 34/34 PASS | `fleet/tests/test_fleet.py` |
| Lean milestones | 20/20 PASS | `fleet/tests/test_lean.py` |
| Lean regression | 27 archived proofs re-verified, 0 regressions | lean sqlite archive (56 verifications total) |
| Store/wallet suite | Tests A–I PASS (purchase, idempotency, refunds, isolation, restart) | `OMEGA_END_TO_END_TEST_REPORT.md` |
| Free-choice suite | T1–T4 PASS (₱0 orders, RESOURCE_PENDING, allocation 429, state machine) | `OMEGA_FREE_CHOICE_TEST_REPORT.md` |
| Lean model proofs | OmegaStore + OmegaFreeChoice compile 0 errors, std axioms only | `lean_lab/*.lean` + `#print axioms` |
| Cinema QA | Real rendered film, objective ffprobe metrics | `fleet/cinema/renders/` |
| Vision POC | Red-circle gen + pixel eval | `fleet/vision/image_dataset/generated/red-circle-poc.eval.json` |

## C. Lean Engine internals
- Toolchain: **Lean 4.36.0 + Lake 5.0.0** (elan, `~/.elan`), verified by `--version` on 2026-11-27; direct binary spawn ~1.2s/compile
- **Mathlib is unavailable**: `fleet/lean_lab/` contains standalone `.lean` files only — no `lakefile`, no `.lake/` packages. Anything needing `Mathlib` (Nat.Prime, List.insertionSort, Even, calculus, analysis) → FORMALIZATION_REQUIRED honest refusal
- Proofs added since: `OmegaStore.lean` (wallet charge/refund invariants) and `OmegaFreeChoice.lean` (free-allocation rules) — both compile with 0 errors; `#print axioms` shows only propext/Classical.choice/Quot.sound
- Isolation: tempdir cwd, scrubbed env, 60s timeout
- Axioms: `native_decide` excluded (trusts compiler); kernel checking only
- Archive: sqlite — verifications, attempts, corrections, lessons
- Important scope note: Lean proofs verify the *abstract models* (OmegaStore.lean, OmegaFreeChoice.lean, Prime50.lean). They do NOT prove the Python services implement those models — the mapping is documented and tested separately (`OMEGA_STORE_IMPLEMENTATION_MAPPING.md`, `OMEGA_FREE_CHOICE_TEST_REPORT.md`).

## C2. Sieve-of-Eratosthenes cross-check (precise)
- **Claim:** the animation teaches that there are 15 primes in [2,50]
- **Artifact:** `cinema/education/sieve_of_eratosthenes.mp4` (854×480, 18.6s) + source `cinema/scenes/sieve.py`
- **Verification bundle:** `cinema/audit_evidence/edu/reproducibility_bundle.json` + `edu_comparison.json`
- **Methods & independence:**
  - `animation_code_audit` — re-implementation of sieve.py logic → **NOT independent** (shares the algorithm); excluded from the independence claim
  - `trial_division` — different algorithm entirely (n prime iff no divisor ≤ √n) → **independent**, recomputed the full list
  - `lean4_kernel` — `fleet/lean_lab/Prime50.lean`, 6 kernel-checked `decide` proofs → **independent** bounded encoding
  - `intel_service` — returned `verified` but result semantics opaque → **DISPUTED**, not counted as verification
  - `video_spotcheck` — approximate blob count on final frame
- **Result:** 3 independent methods agree on `[2,3,5,7,11,13,17,19,23,29,31,37,41,43,47]`, count=15, 34 composites eliminated. Verdict in `edu_comparison.json`: "CONSENSUS on prime set; intel semantics disputed."

## D. Visual pipeline — mechanism classification (audited source)
| Repo/code | Mechanism |
|---|---|
| scene-forge `image_vault.py` | Retrieval store: ahash dedup → WebP → JSONL index |
| `video_dna.py` | Forensic analysis: shots/palette/pacing → lesson docs |
| `gen_scene.py` | Procedural PIL rendering + ffmpeg compositing |
| science_lab/vit | torch/timm image *classifiers* (discriminative) |
| fleet/vision `core.py` | Hosted neural gen (pollinations) + procedural fallback |

## E. GitHub knowledge index
`fleet/knowledge/github_index.json` — 6 repos, ~40 indexed knowledge areas; ingested to Foundry record `78519a158f9d235a` (dataset `research`). Report: `fleet/knowledge/GITHUB_AUDIT_REPORT.md`.

## F. Hardware & cost
- Host: Windows, Intel UHD iGPU, no CUDA, no torch/diffusers
- Generative images: hosted API (pollinations) — $0, ~5–7s/image, rate-limited
- Fine-tuning: requires GPU — not possible on current hardware
- Total fleet operating cost: $0 (self-hosted + free tiers)

## G. Security posture
- Sensitive endpoints require marshal.key (403 verified)
- Services bind 127.0.0.1; only gateway/whiteboard bind 0.0.0.0
- Public funnel surface: gateway :443, :9902–9908, :8909 (wallet), :8910 (store). DVWA (:8443) and Juice Shop (:10000) are **tailnet-only `serve`, never funnel** — verified via `tailscale funnel status` 2026-11-27
- **Accepted risk (re-verified 2026-11-27):** gateway HTML embeds `KEY='<marshal.key>'` — the key is publicly retrievable from the dashboard page. Documented; personal-fleet scope. Orchestrator task endpoints also sit behind funnel — treat as exposed surface.
- No formal external pentest performed
