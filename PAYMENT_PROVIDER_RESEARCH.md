# PAYMENT PROVIDER RESEARCH — Philippines (researched 2026-11-27)

## Aggregators (recommended path — they hold the licenses)

### Xendit
- Covers GCash, Maya, GrabPay via ONE API; PHP; min ₱1 / max ₱100,000 (Maya channel)
- **Disbursements API** = send money OUT (payouts) — matches treasury needs
- Refunds (full+partial), recurring/subscriptions, payment links, split payments
- KYC/business docs required to go live; test mode available immediately
- Fit: marketplace/multi-party flows; heavier feature set

### PayMongo
- PH-focused; GCash/Maya/cards/bank transfers; strong local docs
- Payments + payout APIs; popular for PH SMEs
- Fit: simpler merchant checkout; payouts exist but less mature than Xendit for disbursement-heavy use

## Direct wallet APIs
- GCash / Maya merchant APIs: wallet-native checkout, loyalty hooks — but slower onboarding, heavier compliance per provider. Only worth it for wallet-specific features.

## QR Ph
- BSP-mandated interoperable QR standard (NRPS) — any compliant code works across GCash/Maya/banks. Aggregators generate compliant codes automatically. Relevant for future in-person/community payments.

## Regulatory reality (BSP)
- BSP regulates **BSFIs** (banks, e-money issuers, OTCs). OMEGA is NOT and must NOT become one.
- Correct posture: OMEGA = technology layer on top of a licensed provider (aggregator holds the e-money license, handles AML/CFT/KYC obligations).
- NRPS framework governs retail payments; AML/CFT applies to payment activities.
- Persona/non-persona rules: accepting funds from the public at scale triggers BSP scrutiny — keep OMEGA bank internal/simulation until legal review.

## Recommendation
Phase-7 candidate: **Xendit** (disbursement + refund + recurring coverage) with PayMongo as alternate. Requirements before activation: provider account + KYC, scoped API keys in secrets store, human approval, transaction limits configured, security test pass. NONE of this exists yet — Phase 7 remains gated.
