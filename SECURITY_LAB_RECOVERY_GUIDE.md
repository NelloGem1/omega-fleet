# Security Lab Recovery Guide

## If DVWA is down
```bash
# Check
netstat -ano | findstr :4280
# Auto-recovery: watchdog respawns it. Manual:
cd C:\Users\neilh\omega_labs\dvwa
php -S 127.0.0.1:4280 -t .
# Verify
curl http://127.0.0.1:4280/        # expect 302 → login
```

## If Juice Shop is down
```bash
cd C:\Users\neilh\omega_labs\juice-shop\juice-shop_20.4.0-SNAPSHOT
node build/app.js                  # serves :3000
curl http://127.0.0.1:3000/        # expect 200
```

## Tailnet access (private network)
Both are exposed tailnet-only via `tailscale serve`:
- DVWA → `https://nellogem.tailab4c04.ts.net:8443`
- Juice → `https://nellogem.tailab4c04.ts.net:10000`

Re-create if lost:
```bash
tailscale serve --bg --https=8443 http://127.0.0.1:4280
tailscale serve --bg --https=10000 http://127.0.0.1:3000
```

## NEVER do
- `tailscale funnel` on 8443/10000 or any security-lab port
- Bind DVWA/Juice to public interfaces without auth
- Add lab ports to gateway APPS public routes

## If public demo is ever wanted
Stand up a separate disposable instance (fresh container/VM, no shared data, explicit access control, time-limited). Requires explicit approval. Not implemented.
