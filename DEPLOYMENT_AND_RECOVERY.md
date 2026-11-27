# OMEGA — Deployment & Recovery

## Architecture
```
Internet → Tailscale Funnel (TLS) → :443 gateway :8088 → local services
                                    ├ /academy /status /learning /world (public)
                                    ├ /whiteboard → :8901
                                    └ /api/public/status (sanitized)
Funnel :9902–9908 → services directly (proof…vision)
Funnel :8443/:10000 → OFF (security labs private)
```
Watchdog (`factory_autostart.bat` + watchdog.py) keeps services alive; gateway restart = kill PID on :8088, relaunch `pythonw gateway.py`.

## Restart procedures
```bash
# Gateway
taskkill //PID <pid-on-8088> //F ; cd fleet && pythonw gateway.py &
# Any service: watchdog auto-restarts on health-check failure (kill its PID)
# Funnel re-enable a port: "C:\Program Files\Tailscale\tailscale.exe" funnel --https=PORT on
```

## Recovery
- **Gateway down:** funnel :443 dead; relaunch gateway.py (above). Services unaffected.
- **Service down:** watchdog restarts within its poll interval; manual = kill PID, watchdog respawns.
- **Funnel broken:** `tailscale funnel status` to inspect; `tailscale up` if node down.
- **Bad deploy:** all changes this session are additive files + 4 routes + 2 funnel-offs. Rollback = delete `fleet/public/`, revert gateway.py routes, `funnel --https=8443 on` / `--https=10000 on` if labs needed remotely again.

## Backup
- `fleet/` directory is the deploy unit. knowledge/kg.db, vision.db, cinema outputs live inside — back up `fleet/` wholesale.
- No DB migrations were run; nothing destructive.

## Health checks
- `curl https://nellogem.tailab4c04.ts.net/healthz` → `{"ok":true}`
- `curl /api/public/status` → per-service up/down
- Fleet regression: `python tests/test_fleet.py` → 34/34
