# Five-day implementation proposal

| Phase | Dependency | Acceptance gate |
|---|---|---|
| Day 1 · Verify contracts | Client and TMS documentation, authorized test credentials for later integration | Confirm endpoint semantics, evaluator silence/error behavior and baseline definitions. Prepare local synthetic fixtures and contract tests. |
| Day 2 · Durable integration | Confirmed contract, PostgreSQL migrations | Paginated poll and webhook converge on one event. HTTPX shares a key budget. Recovery tests demonstrate at most one booking. |
| Day 3 · Conversation and evaluator | Action ledger, typed validation and masked intent adapter | Both evaluator routes support all nine gold outcomes and four languages. Success follows verified write-back. |
| Day 4 · Operations | Durable ownership, timers and outbound dispatch | Desk lists conversations, allows takeover and reply, and shows verified rescues and costs. STOP and reminder race tests pass. |
| Day 5 · Acceptance | Representative fixtures and authorized sandbox integration | Run Pytest, Playwright and all gold conversations. Review misses by language, exercise dependency outages, demonstrate end to end and document residual risks. |

Prioritize evaluator compatibility, safe writes and desk intervention before visual polish. Begin the four-week measurement period only after consent, delivery outcome reporting and cost attribution are agreed.

Use the lightweight Python FSM and validated Pydantic IntentExtractor for day 3. Day 1 separates documented TMS request fields from outstanding response and reconciliation semantics. Build synthetic transport fixtures first. Day 2 requires one application process with one ASGI worker, a restart-safe rolling limiter and episode-scoped action claims. Day 3 requires in-request evaluator writes, local multilingual extraction and the pending/error policy. Day 4 verifies authenticated tenant boundaries, unclaimed late replies and cross-AWB STOP. Day 5 uses the audit regression gates in EVALUATION.md. Verify live contracts only with separate authorization before enabling transactional integration.
