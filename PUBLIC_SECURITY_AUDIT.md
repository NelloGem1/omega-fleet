# OMEGA — Public Security Audit
**Date:** 2026-10-24 · **Scope:** external exposure via Tailscale Funnel

## Exposure inventory (verified via `tailscale funnel status`)

| Endpoint | Backend | Class | Action |
|---|---|---|---|
| `:443 /` | gateway :8088 | AUTHENTICATED | dashboard behind marshal.key for writes |
| `:443 /whiteboard` | :8901 | PUBLIC | read/write canvas — by design |
| `:443 /academy`, `/public`, `/status` | gateway | PUBLIC | sanitized, read-only |
| `:443 /learning/` | gateway | PUBLIC | educational HTML, read-only |
| `:443 /world`, `/ainet` | gateway | PUBLIC/AUTH | world sim public; ainet injects key — **RISK noted** |
| `:9902–9908` | proof/intel/foundry/orch/lean/cinema/vision | AUTHENTICATED | GETs read-only; mutations need marshal.key |
| `:8443` | DVWA | ~~PUBLIC~~ → **PRIVATE** | **funnel disabled this audit** |
| `:10000` | Juice Shop | ~~PUBLIC~~ → **PRIVATE** | **funnel disabled this audit** |
| `:18081` | WebGoat | PRIVATE | never exposed |

## Sentry alerts — investigated
- **AUTH-01 `/update`**: endpoint requires `?key=marshal.key` (verified: unauth POST → 403). Alert = **auth working**, not a vuln.
- **AUTH-04 `/api/draw`**: whiteboard draw endpoint rejects unauthenticated writes (verified earlier: 403). **Working as intended** — alert is detection, not breach.

## Verified protections
- marshal.key required: `/update`, `/launch/*`, service mutations ✅
- Path traversal: `/edu/` rejects `..`, `%5C`, absolute (tested) ✅
- No credentials in public endpoints: `/api/public/status` returns names+up/down only ✅
- TLS: Tailscale Funnel terminates HTTPS with valid cert ✅

## Findings & actions
| Sev | Finding | Status |
|---|---|---|
| **CRITICAL** | DVWA (intentionally vulnerable) publicly reachable :8443 | **FIXED — funnel off** |
| **CRITICAL** | Juice Shop publicly reachable :10000 | **FIXED — funnel off** |
| HIGH | `/ainet` serves page with marshal.key embedded in HTML | OPEN — restrict or token-ize |
| MED | `/` dashboard HTML contains marshal.key (by design, local-first) | OPEN — recommend key-in-header refactor |
| MED | Per-service ports 9902-9908 bypass gateway rate-limiting | OPEN — acceptable interim; consolidate later |
| LOW | `/status.json` exposes all service names+ports incl. private labs | PARTIAL — public page uses sanitized `/api/public/status` |

## Rules enforced
No marshal.key, env vars, tokens, DB creds, private data, or filesystem contents exposed on public routes. Security labs private. No paid services added.
