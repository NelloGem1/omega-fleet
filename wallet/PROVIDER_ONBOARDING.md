# OMEGA Wallet — Three-provider onboarding

CURRENT STATE: ALL REAL PAYMENT PROCESSING IS DISABLED.
No merchant account has been approved. This document is an implementation and
onboarding checklist, not evidence of an active payment integration.

## Provider strategy

| Provider | Intended role | Required onboarding |
|---|---|---|
| PayMongo | Primary PH checkout option; e-wallet/card methods only if approved | Verified merchant account, live secret key, webhook secret |
| Maya Checkout | Alternative hosted checkout | Approved Maya merchant account, API key, webhook verification public key(s) |
| Xendit | Alternative payment request API; channels depend on merchant activation | Approved business account, live secret key, callback verification token |

GCash should be treated as a payment method exposed by a licensed processor
where available, not as a fourth processor. Actual channel availability is
controlled by each provider's merchant account.

## Fail-closed activation policy

The provider_config.py module reports readiness metadata only. It does not
enable payment creation. All of these conditions must be met independently
for each provider before a future implementation may activate it:

1. Merchant onboarding and provider approval are completed.
2. Correct live credentials and webhook verification material are installed
   as server-side environment secrets.
3. OMEGA_PROVIDER_MERCHANT_APPROVED=true is set by the operator only after
   approval has been confirmed in the provider dashboard or in writing.
4. OMEGA_LIVE_PAYMENTS=true is deliberately enabled only after sandbox tests,
   security review, reconciliation tests, and deployment checks.
5. A later code change must explicitly connect the provider adapter and
   webhook verification to the wallet payment state machine.

Even if all variables are present, this branch intentionally returns
enabled=false. A readiness result is not proof of approval and is not
authorization to accept live money.

## Environment variable names

Never commit actual credentials. Use the deployment secret manager or protected
service environment. Do not paste API keys, webhook secrets, private keys, OTPs,
or payment credentials into chat, issues, logs, or source control.

### PayMongo

- OMEGA_PAYMONGO_SECRET_KEY
- OMEGA_PAYMONGO_WEBHOOK_SECRET
- OMEGA_PAYMONGO_MERCHANT_APPROVED=false

PayMongo webhook validation must use raw request bytes and the
Paymongo-Signature header. Select the test or live signature field according
to the configured environment and compare HMAC-SHA256 in constant time.
Enforce a timestamp freshness window and idempotent event processing.

### Maya Checkout

- OMEGA_MAYA_PUBLIC_KEY
- OMEGA_MAYA_WEBHOOK_KEY1
- OMEGA_MAYA_WEBHOOK_KEY2 (rotation overlap, if supplied by Maya)
- OMEGA_MAYA_MERCHANT_APPROVED=false

Maya Checkout uses Basic Authentication for API calls. Webhook validation must
follow Maya's current signature and timestamp scheme, with public-key signature
verification and replay protection. Do not trust a browser redirect as proof
of payment. Confirm the final transaction state server-to-server.

### Xendit

- OMEGA_XENDIT_SECRET_KEY
- OMEGA_XENDIT_CALLBACK_TOKEN
- OMEGA_XENDIT_MERCHANT_APPROVED=false

Validate x-callback-token against the configured secret using constant-time
comparison. Confirm provider-side payment state before fulfillment and process
payment/capture events idempotently.

## Wallet invariants required before live activation

- Amount and currency are computed on the server from a fixed, reviewed package
  table. Never accept a client-supplied amount or exchange rate.
- Persist an internal payment ID, provider ID, exact PHP amount in centavos,
  credits, currency, provider reference, and state before redirecting the user.
- A return URL only displays status; it never credits the wallet.
- Only a verified server-to-server provider event or server-side provider API
  confirmation can transition a payment to paid.
- A unique provider event ID and a unique payment-credit ledger idempotency key
  prevent duplicate crediting.
- Verify payment ownership on every user-facing status or checkout endpoint.
- Never store card numbers, CVV, PINs, MPINs, or OTPs.
- Refunds must be provider-confirmed and separately ledgered. Do not reuse the
  existing operation-hold release behavior for purchase refunds.
- Reconciliation must compare provider settlement/transaction reports with
  wallet payments and ledger entries.
- Webhook endpoints must be reachable over public HTTPS (not only a private
  Tailscale tailnet address), rate-limited, logged without secrets, and tested
  for retries, replay, duplicate delivery, invalid signatures, and out-of-order
  events.

## Sandbox-to-live release checklist

- [ ] Provider merchant account approved for the exact OMEGA business/use case
- [ ] Sandbox checkout and webhook flow passes for each provider
- [ ] Invalid signature and replay tests are rejected
- [ ] Duplicate and out-of-order webhook tests do not double-credit
- [ ] Browser return without verified payment does not credit
- [ ] Provider API status is checked server-to-server
- [ ] Refund and chargeback state handling is reviewed
- [ ] Reconciliation report matches provider records and wallet ledger
- [ ] Public HTTPS webhook URL and TLS are verified from outside the tailnet
- [ ] Limits, pricing, terms, privacy notice, and refund policy are approved
- [ ] Independent security review completed
- [ ] Operator explicitly enables that provider after approval

## Current limitations

This branch adds fail-closed configuration and onboarding documentation only.
It does not yet implement provider API calls, webhook routes, signature
verification, settlement reconciliation, or live payment activation. Existing
simulated checkout remains a separate test flow and must not be represented as
real payment processing.
