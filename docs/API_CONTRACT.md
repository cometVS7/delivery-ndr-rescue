# API contract

## Mandatory evaluator interface

| Method and route | JSON input | Successful JSON output |
|---|---|---|
| POST /api/eval/conversations | `{"awb":"...","tms_api_key":"..."}` | `{"conversation_id":"...","messages":[{"text":"..."}]}` |
| POST /api/eval/conversations/{id}/messages | `{"text":"..."}` | `{"messages":[{"text":"..."}]}` |

Bind opaque conversation ID to tenant and shipment server-side. Fetch shipment context with the supplied credential. Return ordered assistant turns. Persist and confirm required writes before reporting resolution. Proposed silence representation is an empty messages array. Proposed local errors are 422 for invalid input, 404 for unknown conversation and 503 for an unavailable dependency. Verify evaluator expectations for timeouts and errors. The turn input has no request ID. Protect actions independently of repeated turn text.

## Proposed internal FastAPI interface

Authenticated desk operations include GET /ops/conversations with status, owner and cursor filters, GET /ops/conversations/{id} for history and action status, POST /ops/conversations/{id}/claim and /release for ownership transitions, and POST /ops/conversations/{id}/messages with text for the current owner. Use a state version for conflicting ownership updates (409). GET /ops/metrics returns aggregate cohort results. POST /hooks/tms accepts verified event notifications and acknowledges after durable ingestion. Internal routes are project proposals.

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

The project owner relayed the two evaluator routes and exact successful JSON envelopes above from the official competition statement. Only those successful shapes are contractual. Proposed behavior for a suppressed or human-owned turn is HTTP 200 with an empty messages array. Proposed behavior for a pending, uncertain or unavailable TMS action is HTTP 503, with no success envelope or resolution message. The request handler persists and atomically claims the action, dispatches with its durable key and awaits verified write-back within the request deadline. A retry consults the existing record. Reconciliation can finish pending work after the request ends. Permanent business-rule failures prompt clarification where possible. Request validation and unknown conversation errors use the proposed 422 and 404 above.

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

The reference confirms bearer authentication, the rate limit, Retry-After, transient failures, scheduling window and Idempotency-Key support. Field-level responses, error schemas, success evidence, key retention, signing and ordering still need verification. Do not derive them from fixture shapes.

Desk APIs require authenticated sessions and tenant-scoped authorization, including metrics, claim, release and reply. Proposed denials are 401 for missing authentication, 403 for insufficient role and 404 for out-of-tenant IDs. Check current ownership on every desk reply. Evaluator credentials are encrypted and never enter the browser, telemetry or provider context.
