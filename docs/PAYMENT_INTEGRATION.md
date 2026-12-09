# Payment integration

Status: **Not yet implemented.** Payments are out of the first release (decision D3). Paystack is the first provider afterwards (Phase 5).

## Before Paystack: staff-recorded payments (Phase 2)

- Staff with a finance permission record cash, bank transfer or mobile-money receipts against an invoice.
- Labelled "recorded by staff", audited, and kept separate from verified provider payments.
- Never created by the AI or from a customer message or screenshot.

## Paystack design rules (Phase 5)

1. Merchants connect their own Paystack accounts; the platform never holds or routes funds.
2. Merchant secret keys and webhook signing secrets are encrypted with a KMS key and decrypted only in the payment worker.
3. Webhooks: verify the `Paystack-Signature` header (HMAC-SHA512 over timestamp + raw body, `whsec_` secret, reject beyond 300 s); keep accepting the deprecated `X-Paystack-Signature` until each merchant has migrated.
4. Every webhook is only a trigger: re-verify the transaction with Paystack's API and match amount, currency, reference and connected account before marking anything paid.
5. Idempotent processing keyed on provider event ID and reference; one transaction for payment, ledger entries and invoice status.
6. Scheduled reconciliation against Paystack's records.
7. Paystack availability is per country; confirm the current list with Paystack before enabling each market.

Risks F1–F12 and their tests are listed in the Phase 0 report.
