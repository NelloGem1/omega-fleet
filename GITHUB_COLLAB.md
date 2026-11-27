# OMEGA × GitHub × ChatGPT — Controlled Collaboration Protocol

## Architecture decision

The fleet is a single interdependent system (shared `mesh` contracts,
marshal.key auth, sqlite per service). A **monorepo snapshot** is correct —
splitting into per-service repos would duplicate shared modules and create
version skew. One PRIVATE repo: `NelloGem1/omega-fleet`.

## Classification

| Class | Contents | Repo |
|---|---|---|
| PRIVATE (default) | All source + internal docs in this snapshot | omega-fleet |
| RESTRICTED — never publish | marshal.key, *.key, *.db, sessions, credentials, payment secrets | excluded by `ghpub/publish.py` denylist |
| PUBLIC (future, needs approval) | Sanitize-and-publish subset: architecture docs, PUBLIC_*.md reports | separate repo, human approval required |

## Publish pipeline

```
python fleet/github_audit.py fleet/           # audit live fleet (no values printed)
python fleet/ghpub/publish.py                # curated export -> ghpub/export/
cd ghpub/export && git init && git add -A && git commit
```

Export rules: allowlist extensions (py/md/html/js/css/json/yaml/txt/sql/lean…);
denylist secrets, *.db*, *.key, *.pem, media, logs, *.jsonl, caches,
node_modules, movie/, cinema/, simscale-recon/, ghpub/ itself.
Audit gate: any CRITICAL finding aborts before git init.

## ChatGPT connection (human steps — owner only)

1. ChatGPT → Settings → Connectors → **GitHub** → authenticate as NelloGem1.
2. Grant access to **only** `NelloGem1/omega-fleet` (private). Do NOT grant
   org-wide or public-repo access unless intended.
3. Verify: ask ChatGPT to summarize `vision/vworld.py` — if it answers from
   real file content, access works. Until then, treat access as UNVERIFIED.
4. Never paste marshal.key, tokens, or credentials into chat — the repo
   contains none by design, and ChatGPT should never need them.

## Collaboration workflow

1. OMEGA documents implementation + local test results (this repo + reports).
2. ChatGPT analyzes accessible code/docs independently.
3. ChatGPT files weaknesses/bugs/risks (issues or PR comments).
4. OMEGA evaluates proposals against local evidence.
5. Disagreements preserved (see `collab/` protocol for the research-exchange
   format with claim IDs + evidence classes).
6. Human owner approves important decisions.
7. Approved changes → feature branch → PR → tests → merge. Never push to
   main without approval.

## Change control

- Feature branches only; PRs for all changes; clear commit messages.
- Human approval required for: repo visibility changes, file/repo deletion,
  releases, auth/payment modifications, external deployments.
- Rollback: snapshot is regenerable — `ghpub/publish.py` rebuilds from live
  fleet; git history preserves prior snapshots.

## Known limitations

- Snapshot ≠ live system; services evolve between publishes.
- MEDIUM audit hits = the *string* `marshal.key` in docs/code (filename
  references), not secret values — verified by audit (no value patterns).
- `simba.js`, `foundry/raw/*.py`, `learning/*.html` api_key hits are
  false positives (minified lib internals / `[REDACTED-SECRET]` placeholder /
  intentional Flask-security teaching examples).
- ChatGPT access is NOT live until the owner completes connector setup.
