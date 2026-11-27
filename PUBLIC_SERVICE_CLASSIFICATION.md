# OMEGA — Public Service Classification

## A. PUBLIC (no auth, read-only, safe)
| Service | Endpoint | Content |
|---|---|---|
| Academy landing | `https://nellogem.tailab4c04.ts.net/academy` | Project intro, honest capability labels |
| System status | `/status` + `/api/public/status` | Names + up/down only |
| Lessons | `/learning/INDEX.html` | 130+ educational HTML modules |
| World sim | `/world` | Visualization |
| Health | `/healthz` | `{"ok":true}` |
| Whiteboard | `:443/whiteboard` | Realtime canvas (collab = its purpose) |

## B. AUTHENTICATED (public port, key-gated mutations)
| Service | Port | Public GETs | Protected |
|---|---|---|---|
| Proof Engine | 9902 | status/capabilities | verify requests → marshal.key |
| Intel Core | 9903 | read-only | solve/submit → marshal.key |
| Data Foundry | 9904 | read-only | ingest/delete → marshal.key |
| Orchestrator | 9905 | health/events | task submit → marshal.key |
| Lean Engine | 9906 | try-theorem UI | compile → rate-limited |
| Cinema | 9907 | watch/list | produce → marshal.key |
| Vision | 9908 | metrics/results | generate/sweep → marshal.key |
| Gateway admin | :443 | — | `/update`, `/launch/*` → marshal.key |

## C. PRIVATE / INTERNAL (never public)
| Asset | Reason | Enforcement |
|---|---|---|
| DVWA :4280 | intentionally vulnerable | funnel OFF ✅ |
| Juice Shop :3000 | intentionally vulnerable | funnel OFF ✅ |
| WebGoat :18081 | intentionally vulnerable | never exposed |
| KeePassXC, VeraCrypt, Cryptomator, Burp, ZAP | credential/security tools | local only |
| marshal.key, env vars, tokens | secrets | never served; `/ainet` embed = OPEN RISK |
| Internal IPs/ports/process info | infra disclosure | `/api/public/status` sanitized |
| `/sentry.json`, `/vitals.json`, `/realapps.json` | operational detail | left on :443 — **recommend gating** |
| Filesystem, DB creds, private research | data protection | no route exposes them |

## Rule
Security training apps stay isolated unless a separately-protected public training env is approved. None is.
