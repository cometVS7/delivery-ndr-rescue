# API contract

## Mandatory evaluator interface

| Method and route | JSON input | Successful JSON output |
|---|---|---|
| POST /api/eval/conversations | `{"awb":"...","tms_api_key":"..."}` | `{"conversation_id":"...","messages":[{"text":"..."}]}` |
| POST /api/eval/conversations/{id}/messages | `{"text":"..."}` | `{"messages":[{"text":"..."}]}` |

Set EVALUATOR_ENABLED=true to mount these routes. Start fetches the shipment and open NDR using the supplied key, registers its encrypted credential and returns a tenant-bound opaque conversation ID. Treat this ID as a bearer capability. Reopening the same episode reuses the ID and avoids duplicate outreach. Each message request reads persisted state and waits for any required write and its evidence. A silent turn returns HTTP 200 with `{"messages":[]}`. Invalid input returns 422, an unknown conversation returns 404, and an uncertain or rejected downstream write returns 503 with a generic error object. The official evaluator's treatment of silence, retries and error envelopes is unverified. The turn input has no request ID.

## Implemented operations interface (`/ops/*`)

Authenticated desk operations use an `HttpOnly` server-side session cookie (`ndr_ops_session`) backed by `ops_sessions` and `ops_operators`, with strict tenant isolation on every query (`404` for out-of-tenant IDs, `401` when unauthenticated).

| Method and route | Purpose |
|---|---|
| POST `/ops/auth/login` | Authenticate operator and set `HttpOnly` session cookie |
| POST `/ops/auth/logout` | Revoke session and clear cookie |
| GET `/ops/auth/me` | Return current authenticated operator context |
| POST `/ops/tenants/onboard` | Controlled tenant & operator onboarding (`admin` or `X-Onboard-Secret`) |
| GET `/ops/conversations` | Paginated NDR inbox (`status`, `reason`, `language`, `awb`, `owner`, `offset`, `limit`; masked customer data) |
| GET `/ops/conversations/{id}` | Case detail, transcript, masked collected details, TMS action timeline, ownership audit |
| POST `/ops/conversations/{id}/claim` | Optimistic versioned human takeover (`409` on conflict) |
| POST `/ops/conversations/{id}/release` | Release case back to automation (`409` on conflict) |
| POST `/ops/conversations/{id}/messages` | Send authorized human operator reply (`409` if unowned or suppressed) |
| POST `/ops/conversations/{id}/chat-link` | Generate/retrieve opaque customer web chat URL (`/chat/<token>`) |
| GET `/ops/metrics` | Tenant-scoped operational KPIs, distributions, and estimated vs. realized RTO avoidance |
| POST `/ops/demo/seed` | Seed clearly labelled synthetic demo episodes for the current tenant |

## Customer web chat interface (`/chat/*`)

Authorized via an opaque, unguessable URL token (`chat_links.token_hash`), never by raw `conversation_id`. Backed by the same `ConversationEngine` as the evaluator API.

| Method and route | Purpose |
|---|---|
| GET `/chat/{token}` | Fetch non-PII shipment summary, conversation state, action status, and full transcript |
| POST `/chat/{token}/messages` | Submit customer turn through `engine.turn()` and return updated state/messages |

Next.js proxies `/api/ops/*` and `/api/chat/*` server-side via `API_BASE_URL` so TMS credentials and backend URLs never enter browser bundles.

## TMS integration inventory

Base URL is `https://d2fx6o52qv8n2b.cloudfront.net`. Use Authorization with Bearer token for authenticated calls. Provisioning authentication is unverified.

| Endpoint | Purpose |
|---|---|
| POST /v1/sandbox/tenants | Provision isolated test data during authorized setup |
| GET /v1/ndr | Poll paginated events and recover missed notifications |
| GET /v1/shipments/{awb} | Load shipment and reconcile actions where observable |
| POST /v1/shipments/{awb}/reattempt | Book validated date and slot |
| POST /v1/shipments/{awb}/address | Apply confirmed serviceable correction |
| POST /v1/shipments/{awb}/payment-mode | Request prepaid conversion |
| POST /v1/shipments/{awb}/rto | Record confirmed refusal |
| POST /v1/shipments/{awb}/opt-out | Persist STOP |
| GET /v1/pincodes/{pincode} | Check serviceability |
| POST /v1/webhooks | Register delivery endpoint |
| POST /v1/sandbox/ndr | Seed an authorized test event |

The single worker applies the shared per-key limit and retry policy in [architecture](../ARCHITECTURE.md). Pilot record shapes describe local fixtures only.

## Provenance and evaluator completion

The owner supplied the successful JSON envelopes from the competition statement. The backend applies the local silence and error policy above. It imposes a 15-second request deadline, claims the proposed action and dispatches using its durable key. On a retry, an unresolved action returns 503. When reconciliation subsequently confirms the action, the next eligible turn can retrieve its acknowledgement once. Locally invalid business inputs prompt clarification. A definitive downstream rejection escalates for review.

The public [TMS sandbox reference](https://d2fx6o52qv8n2b.cloudfront.net/) was read at the root only. It documents the following request details.

| Route or operation | Documented input or behavior |
|---|---|
| Tenant creation | name |
| NDR feed | status=open or closed, page, per_page (example 50), optional awb. Stop at null next_page. |
| Shipment lookup | Returns shipment, status and timeline |
| Reattempt | date in YYYY-MM-DD format, slot, note |
| Address | line1, landmark, city, pincode |
| Payment mode | mode set to prepaid |
| RTO and opt-out | reason for RTO, empty object for opt-out |
| Pincode | Serviceability lookup |
| Webhook registration | url, receives ndr.created |
| Sandbox NDR creation | reason_code, language, customer_name |

The reference describes bearer authentication, the rate limit, Retry-After, transient failures, scheduling window and Idempotency-Key support. Live response and timeline observations are in [TMS verification](TMS_INTEGRATION.md). Error schemas, deduplication retention, signing and ordering remain unverified.

Desk APIs require authenticated sessions and tenant-scoped authorization, including metrics, claim, release and reply. Proposed denials are 401 for missing authentication, 403 for insufficient role and 404 for out-of-tenant IDs. Check current ownership on every desk reply. Evaluator credentials are encrypted and never enter the browser, telemetry or provider context.
