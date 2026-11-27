# SECURITY LAB ACCESS REPORT — 2026-10-24

## State (verified this session)
| Lab | Local | Tailnet | Public |
|---|---|---|---|
| DVWA :4280 (proxy :8443) | ✅ 302 login | ✅ 302 via serve | BLOCKED — `tailnet only` |
| Juice Shop :3000 (proxy :10000) | ✅ 200 | ✅ 200 via serve | BLOCKED — `tailnet only` |
| WebGoat :18081 | localhost only | not proxied | BLOCKED |

`tailscale funnel status` confirms :8443/:10000 are **serve (tailnet-only)**, not Funnel.

## New: `/labs` landing page
`https://nellogem.tailab4c04.ts.net/labs` — public gateway route serving `fleet/public/labs.html`: describes each lab, warns they're intentionally vulnerable, lists tailnet-only URLs + local URLs + default creds note. Links only to tailnet addresses. Does NOT proxy or weaken the apps.

## Preserved
No changes to DVWA/Juice/WebGoat binaries, configs, or data. Exercises intact. No public funnel added. `marshal.key` untouched.
