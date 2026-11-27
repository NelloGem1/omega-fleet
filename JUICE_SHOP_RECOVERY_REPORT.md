# Juice Shop Recovery Report — 2026-10-24

## Discovery
- **Install:** `C:\Users\neilh\omega_labs\juice-shop\juice-shop_20.4.0-SNAPSHOT` (watchdog entry, `watchdog.py:13,19`)
- **Launch:** `node build/app.js` — binds `0.0.0.0:3000`
- **Process:** `node.exe` PID **4536** — RUNNING (67MB RSS)
- **Port:** **3000** (actual). Old funnel port 10000 was a *proxy* port.

## Why it was "unavailable"
Same as DVWA — Funnel `:10000` disabled in the security audit. App itself never went down; watchdog kept it alive.

## State after recovery
| Check | Result |
|---|---|
| Local `http://127.0.0.1:3000/` | **200** (SPA shell) |
| Tailnet `https://nellogem.tailab4c04.ts.net:10000/` | **200** via `tailscale serve` (tailnet-only) |
| Public internet | **BLOCKED** — `tailnet only` confirmed in `tailscale funnel status` |
| Data/config | untouched |

## Access paths
- Local: `http://localhost:3000` (OWASP Juice Shop v20.4.0-SNAPSHOT)
- Tailnet devices only: `https://nellogem.tailab4c04.ts.net:10000`

## Note
Juice binds `0.0.0.0` — reachable on LAN interfaces directly (not just localhost). Consider rebinding to 127.0.0.1 if LAN exposure is unwanted; left as-is to preserve existing behavior.
