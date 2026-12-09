# AI security

Status: **Not yet implemented** (Phase 3). These rules are fixed now so that Phase 2 data models support them.

## Principles

1. The model never touches the database. It proposes typed tool calls; a tool gateway validates them and calls normal services.
2. The tool allow-list is fixed by channel and role **before** the model runs. Nothing the model reads (customer messages, files, web pages) can change it.
3. Prices, stock, totals, tax, payment and order status in replies come only from tool results. A validator blocks replies stating money or stock not present in tool output.
4. High-impact tools (refunds, paid-order cancellation, payout changes, out-of-policy discounts, bulk messages, deletions) create an approval request; they never execute directly.
5. Retrieval and embeddings live in PostgreSQL (pgvector) under the same Row-Level Security as all tenant data.
6. Every run is logged: model, tokens, cost, tools called, inputs, outputs, latency, approvals. Per-tenant budgets and rate limits.
7. Provider access goes through an `LLMProvider` interface. OpenAI via the Responses API first; prompts are versioned in our database. API keys never reach the frontend.
8. Customer data is not used for model training without a documented legal basis and consent.

## Planned tests

- Evaluation set of at least 200 cases: zero invented prices, stock or payment status.
- Prompt-injection set of at least 100 attacks: zero unauthorised tool executions and zero cross-tenant retrievals.
