# WALLET API INTEGRATION — frontend ↔ backend map

All endpoints verified live this session. Base `/` on :8909.

| UI view | Endpoint(s) | Notes |
|---|---|---|
| Landing | `GET /` | serves index.html SPA |
| Register | `POST /api/register {username,email,password,consent}` | → `{token,user_id,wallet_id,freemium_credits,email_verified:false}` |
| Login | `POST /api/login {email,password}` | → `{token,...}` |
| Dashboard | `GET /api/me` + `GET /api/ledger?limit=8` | me now returns verified/username/category totals |
| Add credits | `POST /api/purchase {credits,provider}` → `POST /api/checkout/{pid} {approve}` | provider must be `enabled` — only `simulated` |
| Pricing | `GET /api/pricing` | live PRICING dict + freemium amount |
| History | `GET /api/ledger?kind=&limit=&offset=` | paginated, filterable |
| Authorize | `POST /api/authorize {service,op,params}` → `POST /api/op/finish {op_id,final_cost,success}` | estimate→confirm→charge/refund |
| Providers | `GET /api/providers` | enabled flags — UI renders disabled options |
| Verify email | `GET /api/verify-email?token=` | server-verified |
| Admin approve | `POST /api/admin/approve {op_id,key}` | marshal.key — never in frontend |

## Error contract (consumed by UI)
`400` validation · `401` auth · `402` insufficient credits · `403` marshal required · `404` unknown · `409` duplicate email.

## Preserved invariants
Single `wallet.db` — no second database. Frontend never writes balances; all mutations via endpoints. Idempotency keys on ledger writes. Atomic `_lock` + single-commit transactions.
