# DVWA Recovery Report — 2026-10-24

## Discovery
- **Install:** `C:\Users\neilh\omega_labs\dvwa` (watchdog entry, `watchdog.py:12,20`)
- **Launch:** `php -S 127.0.0.1:4280 -t <dvwa>` — **bound to localhost only**
- **Process:** `php.exe` PID **22216** — RUNNING
- **Port:** **4280** (actual). Old funnel ports 8443/10000 were *proxy* ports, not app ports.

## Why it was "unavailable"
Not a crash — **intentional**: Tailscale Funnel `:8443` was disabled during the public-deployment security audit (DVWA is an intentionally-vulnerable app; public exposure = critical risk). Service itself stayed up under watchdog the whole time.

## State after recovery
| Check | Result |
|---|---|
| Local `http://127.0.0.1:4280/` | **302** → login page (healthy) |
| Tailnet `https://nellogem.tailab4c04.ts.net:8443/` | **302** via `tailscale serve` (tailnet-only) |
| Public internet | **BLOCKED** — funnel off, `tailnet only` in serve status |
| Data/config | untouched — no reinstall, no DB changes |

## Access paths
- Local: `http://localhost:4280` (DVWA default creds admin/password)
- Tailnet devices only: `https://nellogem.tailab4c04.ts.net:8443`

## Recovery command (if needed)
```
cd C:\Users\neilh\fleet && python watchdog.py   # auto-respawns php -S 127.0.0.1:4280
```
