# OMEGA — Public Deployment Report

**Public URL:** `https://nellogem.tailab4c04.ts.net` (Tailscale Funnel, HTTPS)
**Date:** 2026-10-24

## Published (PUBLIC)
- `/academy` + `/public` — OMEGA Academy landing (new `public/index.html`)
- `/status` + `/api/public/status` — sanitized read-only status (new `public/status.html`)
- `/learning/` — 130+ lessons · `/world` — sim · `/healthz` · whiteboard :443

## Published (AUTHENTICATED — GETs open, writes key-gated)
proof :9902 · intel :9903 · foundry :9904 · orchestrator :9905 · lean :9906 · cinema :9907 · vision :9908

## Kept PRIVATE
DVWA :8443 **funnel disabled** · Juice Shop :10000 **funnel disabled** · WebGoat :18081 (never exposed) · all credential/security tools · marshal.key-gated admin routes.

## Deployment changes made
1. `fleet/public/index.html` — new cinematic landing, honest LIVE/EXPERIMENTAL/PROPOSED badges, live status table fed by `/status.json`.
2. `fleet/public/status.html` — new sanitized status page.
3. `gateway.py` — added routes: `/academy`, `/public`, `/status`, `/api/public/status` (names+up/down only, no ports/IPs/keys).
4. Tailscale Funnel — `funnel --https=8443 off`, `--https=10000 off` (security labs → private). **Documented change; reversible via `funnel --https=PORT on`.**

## Not changed
Gateway `/` dashboard, all services, watchdog, autostart, existing funnel ports 9902–9908, DNS/domain.

## Performance envelope (i7-11700, 16GB, UHD750, no CUDA)
- Static pages: instant. Status JSON: <50ms.
- Lean compile: ~1–3s. Vision generation: rate-limited by provider (~6% neural success observed). Cinema: minutes-scale — **not exposed as public generation**, watch-only.
- **No unlimited public compute promised.** Mutating endpoints already key-gated.

## Remaining limitations
- `/ainet` embeds marshal.key in served HTML — HIGH, open.
- `/` dashboard HTML contains marshal.key — MED, open (local-first design).
- 9902–9908 bypass gateway-level rate limiting — MED, open.
- `/status.json`, `/sentry.json`, `/vitals.json` expose operational detail on :443 — LOW-MED.
- Single host, single point of failure; watchdog restarts services but not the PC.
