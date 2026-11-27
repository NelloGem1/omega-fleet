# OMEGA Credit Policy Analysis — Sustainability Simulation

⚠ All figures are **simulated scenarios**, not commitments. 1cr = ₱1 demo value. No funding source verified — everything below is NOT FUNDED unless stated.

## Credit categories (kept distinct in ledger)
`promo` (daily grant) · `purchase` (paid) · `consume` (spent) · `pending`/`release` (holds) · `refund` (reversals). Earned/sponsored/assistance categories are **designed but NOT IMPLEMENTED**.

## Obligation math (gross credits issued → eventual cost if 100% redeemed)

| Policy | Credits/user/mo | 100 users | 1k | 10k | 100k | 1M |
|---|---:|---:|---:|---:|---:|---:|
| 10/day | 300 | 30k | 300k | 3M | 30M | 300M |
| 100/week | ~434 | 43k | 434k | 4.3M | 43M | 434M |
| 1,000/mo | 1,000 | 100k | 1M | 10M | 100M | 1B |

At ₱1/cr demo parity, 10/day for 1M users ≈ ₱300M/month gross — clearly **NOT FUNDED** and not intended as survival assistance.

## Cost model per redeemed credit (simulation)
- Product cost: assume 50–80% of credit value (demo goods)
- Delivery: customer pays 0; subsidy recorded SIMULATED. Real delivery would add ₱40–150/order in PH context (**NOT FUNDED**)
- Unused-credit rate: typical promo breakage 30–60% (assumed, unverified)
- Effective cost ≈ redeemed% × (product+delivery+ops)

## Recommendation (honest)
1. **Start with 10/day for pilot cohorts only** (current implementation, configurable).
2. Do NOT run all three allowances simultaneously — pick per-program.
3. Essential-needs assistance requires **verified funding** (sponsors/donations/partners) before scale — none exists yet.
4. Never describe promo credits as sufficient for survival — they are a demonstration mechanism.

## Funding options (all NOT FUNDED / NOT IMPLEMENTED)
Merchant-sponsored delivery · community sponsorship · donations · OMEGA-funded programs · partner logistics. Ledger has `subsidy` field ready to record source when real.
