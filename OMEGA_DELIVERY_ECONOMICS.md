# OMEGA Delivery Economics — Simulation Model

## Per-order cost breakdown (recorded in every order row)
| Field | Demo value | Meaning |
|---|---|---|
| product_total | e.g. 2cr | what customer paid |
| delivery_cost | 0cr | charged to customer = FREE |
| subsidy | `SIMULATED` | who absorbs delivery — **not a real funded payment** |
| merchant_payable | =product_total | sim settlement to merchant |
| omegas_cost | 0 | OMEGA ops overhead (unmodeled) |
| total | product_total | customer total |

## The honest point
Free delivery ≠ free fulfillment. In simulation the subsidy is a label, not money. For real operation each order would need: merchant settlement + courier cost + platform fee + subsidy source.

## Future funding sources (designed, all NOT FUNDED)
- **Merchant-sponsored**: merchant pays delivery from margin
- **Community sponsorship**: donors fund a delivery pool
- **OMEGA-funded**: platform absorbs cost (needs revenue)
- **Partner logistics**: courier partner subsidizes for volume
- **Sponsored assistance credits**: donor-funded credit grants (ledger `promo`/`sponsored` kinds ready)

## What the system already does right
- Records subsidy source per order (`SIMULATED`) — auditable
- Separates product price from delivery cost — pricing flexibility preserved
- Refund returns full customer total on cancel — no hidden delivery fee surprises

## NOT IMPLEMENTED
Real courier integration · merchant payout rails · donation intake · dynamic delivery pricing · zone-based fees.
