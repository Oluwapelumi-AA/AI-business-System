# Product requirements

The full Product Requirements Document is in the Phase 0 engineering report (claude.ai doc "Phase 0 Engineering Report — AI Business Operating System"). This file summarises scope and records decisions.

## Vision

One intelligent platform for businesses of every type and size: retail, services, restaurants, agencies, manufacturers and more. Industry-agnostic and country-agnostic by design.

## Launch decisions (8 Dec 2026)

| ID | Decision |
| --- | --- |
| D1 | Fresh build; no code reused from earlier projects |
| D2 | Africa-wide launch: sign-up in every African country; provider- and law-dependent features switch on per country. Rwanda closed until in-country hosting or authorisation |
| D3 | No payment provider in the first release; staff record payments manually; Paystack next |
| D6 | AWS in Europe |

## First release scope

Accounts and businesses; business records (catalogue, customers, quotes, orders, invoices, receipts, stock); AI assistant; WhatsApp and web chat inbox; basic dashboard. English and French.

## Out of scope for the first release

Provider payments, statutory accounting, payroll, holding funds, social publishing, logistics integrations, native mobile apps, regulated health data.

## Phase 1 user stories (done, backend)

1. A person signs up, verifies their email and signs in, optionally with two-factor authentication.
2. They create a business with its country, currency, time zone and language.
3. They invite teammates with a role; the invitee accepts with the same email address.
4. Owners and admins manage members and roles; nobody can give out more access than they hold.
5. A person who belongs to several businesses switches between them.
6. Owners see an audit trail of sensitive actions.
