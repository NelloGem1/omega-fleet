# Security Lab Network Map — 2026-10-24

```
                        ┌─────────────────────────────────────┐
   PUBLIC INTERNET ────►│ Tailscale Funnel (TLS, :443/:9902-9)│
                        │  gateway :8088 · whiteboard :8901   │
                        │  proof 9902 · intel 9903 · foundry  │
                        │  orch 9905 · lean 9906 · cinema     │
                        │  vision 9908 · wallet 8909          │
                        └─────────────────────────────────────┘
                                        │
   TAILNET ONLY (serve, WireGuard auth) │
                        ┌───────────────▼─────────────────────┐
                        │ :8443 → DVWA      127.0.0.1:4280    │
                        │ :10000 → Juice    127.0.0.1:3000    │
                        └─────────────────────────────────────┘
                                        │
   LOCALHOST ONLY                      │
                        ┌───────────────▼─────────────────────┐
                        │ WebGoat :18081 (never proxied)      │
                        │ KeePassXC · VeraCrypt · Cryptomator │
                        │ Burp Suite · OWASP ZAP (local tools) │
                        └─────────────────────────────────────┘
```

## Verified isolation (tailscale funnel status, this session)
- `:8443` → **(tailnet only)** proxy 127.0.0.1:4280
- `:10000` → **(tailnet only)** proxy 127.0.0.1:3000
- No Funnel entry exposes either app to the public internet.

## Rules
- Security labs: localhost or tailnet-only. Never Funnel.
- Public demo of a security lab requires a separate disposable isolated environment with explicit access controls — not proposed/implemented.
- DVWA binds 127.0.0.1 (localhost-only app); Juice binds 0.0.0.0 (LAN-reachable — noted).
