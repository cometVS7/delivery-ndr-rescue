# MVP decisions

| Decision | Rationale and trade-off | Alternative considered |
|---|---|---|
| Use a deterministic Python conversation FSM with a provider-independent IntentExtractor and validated Pydantic outputs | The desk can trace every transition and replay consent decisions. Adding a language needs local rules and reviewed templates. | LangGraph adds orchestration dependencies for a small, bounded set of actions. |
| Run a modular FastAPI monolith with one ASGI worker | Polling, reminders, HTTP handlers and reconciliation share dispatch controls. Persist state and due work in PostgreSQL so restarts recover safely. Throughput is bounded by one process. | Independent services or multiple replicas require distributed coordination. |
| Await evaluator writes inside the request | The response can reflect committed TMS success. Slow writes consume request budget and may return a proposed 503. | Queue-only dispatch can acknowledge a resolution before TMS accepts it. |
| Persist an immutable action and stable key per logical change, with episode-level booking uniqueness | Handles repeated consent, overlapping workers during recovery and ambiguous timeouts while allowing a later failed attempt on the same AWB. Human review may delay recovery. | Deduplicating by text loses state context. Lifetime AWB uniqueness blocks valid later episodes. |
| Share one rolling per-key rate limit, reserving ten of thirty admissions for foreground work | Keeps interactive capacity available despite polling. Background polling can take longer. | Independent limits or fixed-minute counters can exceed the upstream limit. |
| Collect addresses locally and restrict provider input to allowlisted concepts | Protects identifiers even when redaction is uncertain. Ambiguous multilingual input can require clarification or an agent. | A zero-retention external model would still receive the raw address. |
| Authenticate the Next.js desk and authorize all queries by tenant | Operations can review and claim conversations without disclosing other customers' records. Requires session management. | A public demo console would expose operational data. |
| Suppress by tenant and securely keyed normalized phone | One explicit STOP survives new shipments. Cross-tenant separation requires key and normalization management. | Conversation-only suppression allows renewed outreach on the next AWB. |

The frontend uses TypeScript and Tailwind CSS. PostgreSQL, SQLAlchemy and Alembic own durable state. HTTPX provides a single integration boundary for Pytest transport tests. Playwright exercises authenticated desk workflows. Numeric retry budgets, cache TTL and evaluator failure responses are MVP proposals subject to integration testing.

Use PostgreSQL row locks to reserve TMS capacity across worker restarts. Each key retains at most 30 admission timestamps. Limit database work to two concurrent reservations to avoid exhausting the application pool. The additional round trips buy durable cooldowns. Reserve one admission for polling even under continuous interactive load.

Task 006 uses one action record for the proposal, authorization, execution and reconciliation outcome. Each record owns a stable UUID and encrypted payload. A unique constraint on tenant, episode, action type and revision makes concurrent creation idempotent. Reconciliation fences a stale claimant before recording evidence. Operator claim and release use optimistic version checks to keep ownership and audit history consistent.
