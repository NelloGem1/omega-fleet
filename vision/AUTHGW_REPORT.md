# AUTHORIZATION & OPERATION GATEWAY — Report

## Phase 1 audit — root cause of `{"error":"marshal key required"}`

The dashboard's Generate/Improve buttons POST `key` from a **manual password
field** (`#key` in index.html). If the field is empty or wrong, every
marshal-gated endpoint returns 403. There is **no stored credential, no
agent-vs-human distinction** — the key must be pasted per page load. That is
the entire cause; it is NOT a permission-scope problem (marshal.key is
all-or-nothing fleet-wide).

## What was built

- `vision/authz.py` — request/decide/execute engine, sqlite `auth_requests`
  table in vision.db (survives restart), params_sha256 binding, TTLs,
  single-use enforcement, whitelisted ops (`generate`, `github_sync`).
- `vision/ghsync.py` — evidence bundle builder (allowlisted fields only,
  secret-pattern scan, 2MB cap, SHA-256) + optional least-privilege upload via
  GitHub contents API when `GITHUB_TOKEN`+`GITHUB_REPO` env are set.
  Otherwise returns `UNAVAILABLE` — never falls back to marshal.key.
- `vision/server.py` — routes: `POST /api/auth/request|decide|execute`,
  `GET|POST /api/auth/pending|status/<id>`.
- `vision/index.html` — fixed top-right AUTHORIZATION GATEWAY panel:
  pending/approved requests, agent, op, permission, provider, est. cost
  (labeled "external charge, NOT an authorization payment"), expiry,
  AUTHORIZE/REJECT/CANCEL, live result display. Polls every 5s.

## Security properties (tested)

- Request requires marshal.key; bad/missing → 403 + audit event.
- Non-whitelisted operations rejected at request time.
- Execute before approval → 409. After reject/cancel → 409.
- Decisions are final (no re-decide).
- Approval bound to params_sha256 — modified params → 409, approval NOT consumed.
- Single-use: status flips to `used` BEFORE dispatch; reuse → 409.
- Two TTLs: request expiry (default 15min) + exec deadline (5min post-approval).
- All state in sqlite — restart-safe (tested).
- GitHub path requires its own approval AND separate least-privilege creds.

## Test results

- `tests/test_authz.py` → **21/21 PASS**
- Live end-to-end on :8908 → full lifecycle verified (request→pending→
  authorize→wrong-params 409→execute→UNAVAILABLE-no-creds→reuse 409→status used)

## Honest limitations

- marshal.key remains the ONLY credential — the "human" decision uses the
  same key as agents. The enforced security property is binding + expiry +
  single-use, not a second factor. A separate approver credential would be
  a real improvement (documented, not implemented).
- `generate` op executes immediately on approval-consume; provider cost is
  informational only — pollinations is currently free-tier.
- GitHub upload path is UNTESTED against real GitHub (no creds configured —
  correctly reported UNAVAILABLE).
- Panel is served on the same origin; anyone with marshal.key can approve.
  Acceptable for single-operator fleet; not multi-tenant safe.
