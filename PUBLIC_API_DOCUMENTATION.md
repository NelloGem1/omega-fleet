# OMEGA — Public API Documentation

All public endpoints are GET/read-only unless noted. Base: `https://nellogem.tailab4c04.ts.net`

## Gateway (:443)
| Endpoint | Auth | Returns |
|---|---|---|
| `GET /academy` `/public` | none | OMEGA Academy landing HTML |
| `GET /status` | none | Public status page |
| `GET /api/public/status` | none | `{services:{name:bool}, up, total, ts}` — sanitized |
| `GET /healthz` | none | `{"ok":true}` |
| `GET /learning/*` | none | Educational HTML files (traversal-safe) |
| `GET /status.json` | none | ⚠ all services incl. private names — internal use |
| `GET /update?key=` | **marshal.key** | fleet update trigger |
| `GET /launch/{app}?key=` | **marshal.key** | launch local app |

## Service ports (funnel 9902–9908)
Each service exposes read-only GETs; all mutations require `marshal.key` (header or `?key=`).
- **9902 proof** — `GET /` status UI; `POST /api/verify?key=`
- **9903 intel** — `GET /` UI; `POST /api/solve?key=`
- **9904 foundry** — `GET /` archive UI; `POST /api/ingest?key=` `{content,name,source,dataset}`
- **9905 orchestrator** — `GET /api/health`, `/api/events`; `POST /api/task?key=`
- **9906 lean** — `GET /` try-theorem UI (rate-limited)
- **9907 cinema** — `GET /` productions; `POST /api/produce?key=`
- **9908 vision** — `GET /api/vision/metrics`, `/api/seed-sweep/{id}`; `POST /api/seed-sweep?key=`

## Request schemas (examples)
```json
POST /api/seed-sweep?key=…
{"prompt":"…","candidates":5,"starting_seed":1000,
 "requirements":{"objects":[{"type":"circle","color":"red","count":1}]}}
```
Response: `202 {"sweep_id":"…"}` → poll `GET /api/seed-sweep/{id}`.

## Error contract
`403` = missing/invalid marshal.key · `404` = unknown route · `429` = rate limited · `503` = service down.

## Not public
`/update`, `/launch/*`, service mutations, `/sentry.json`, `/vitals.json`, `/realapps.json` (operational — see audit).
