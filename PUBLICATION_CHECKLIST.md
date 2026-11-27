# OMEGA — Publication Checklist

- [x] HTTPS via Tailscale Funnel (valid cert, TLS terminated)
- [x] Single public entry point :443 + documented service ports
- [x] Public landing page `/academy` with honest capability labels
- [x] Public status page — sanitized (no ports/IPs/keys)
- [x] Service classification PUBLIC/AUTHENTICATED/PRIVATE documented
- [x] Security labs (DVWA, Juice, WebGoat) removed from public exposure
- [x] marshal.key verified required on all mutating endpoints
- [x] Path traversal tested (`/edu/`, `/learning/`) — rejected
- [x] No credentials/env/DB/private data on public routes
- [x] Sentry AUTH-01/AUTH-04 investigated → auth working, not vulns
- [x] Rate limits: Lean compile limited; generation key-gated
- [x] No fabricated uptime — status reads live health checks
- [x] Docs: audit, classification, API, deployment, checklist, report
- [ ] `/ainet` marshal.key embed — **OPEN, fix before calling "secure"**
- [ ] `/` dashboard key exposure — OPEN (acceptable for local-first, note publicly)
- [ ] `/sentry.json`, `/vitals.json`, `/realapps.json` on :443 — recommend gating
- [ ] Independent external reproduction of verified claims — pending
- [ ] Consolidate 9902–9908 behind gateway rate limiting — future
