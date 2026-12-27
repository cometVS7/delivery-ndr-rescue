# MVP architecture

Deploy one modular FastAPI service with **one application process, one ASGI worker and one replica**. Its asyncio tasks poll, run reminder timers and reconcile pending actions. PostgreSQL is the recovery boundary. SQLAlchemy manages short transactions and Alembic manages migrations. Multiple workers require coordinated dispatch, leadership and rate limiting before rollout.

```mermaid
flowchart LR
 E[Evaluator] --> R[FastAPI request handler]
 UI[Authenticated Next.js / TypeScript / Tailwind desk] --> R
 R --> F[Local Python FSM and policy]
 F -->|allowlisted concepts only| M[IntentExtractor / Pydantic]
 F --> A[In-request action executor]
 A -->|claim and persist outcome| DB[(PostgreSQL)]
 A --> L[Shared priority limiter / HTTPX]
 L --> T[TMS]
 T -->|result| A
 A -->|committed outcome| R
 T -->|webhook hint| B[Async ingestion and recovery tasks]
 B --> DB
 B --> L
```

## Turn processing and ownership

Resolve tenant and episode, check suppression and run local STOP detection before intent extraction. Normalize Unicode and punctuation and match whole commands or explicit contact-cancellation phrases in all four languages. Distinguish a bus stop or a request to stop a booking from an instruction to end messages. Clarify ambiguous scope locally. Persist STOP immediately using a unique tenant plus HMAC of canonical phone with a tenant-specific secret. Keep the secret outside the database. Match this identifier across AWBs and check before first contact, timer, human send and response dispatch. Cancel pending outreach and unsent booking claims. If a write is already on the wire, reconcile it without sending a booking confirmation. Never infer that STOP reversed a remote booking.

| Current state | Event and transition |
|---|---|
| Open | Start in customer.preferred_language, default to English for null or unknown. Enter waiting after initial contact. |
| Waiting | Clarify missing fields or consent. First idle deadline sends one reminder using a unique durable timer. Second idle deadline moves to escalated, unclaimed. |
| Escalated, unclaimed | Late reply cancels timers and resumes the FSM for silence-only escalation. If an action is uncertain or manual review required, append the turn for the desk. |
| Waiting or escalated | Atomic desk claim sets owner and bumps version. During active ownership, record incoming turns and prohibit AI replies, including in-flight generated replies. Release explicitly to waiting or close. |
| Waiting | Complete authorized proposal enters pending. Verified action enters resolved. Ambiguous result stays pending, with an ops task. |
| Any, including closed or claimed | Explicit STOP enters suppressed. Persist opt-out action and a unique acknowledgement entitlement. After confirmed write allow one acknowledgement across the tenant/customer, manually during takeover. Further turns remain silent. |

Serialize dispatch decisions and claims within the worker. In short database transactions compare expected state version and ownership. Fence late results by version. Recheck suppression and ownership immediately before sending. Switch reply language on explicit preference or reliable local script/phrase evidence, retaining slots, pending proposal and ownership. An ambiguous short affirmation inherits the conversation language.

## Local extraction and consent

Normalize local digits to ASCII and segment turns by punctuation and language-specific cues for house/flat number, street, landmark, city and pin. Use local dictionaries for Devanagari, Tamil and Roman English/Hinglish markers. Bind a free-form answer to the single slot just requested. Keep original slot values encrypted locally. Prefer the existing city only when its continued use is clear. Ask one localized question for a missing or ambiguous field. A corrected value supersedes its earlier value and invalidates consent specific to the previous proposal.

Reject pincodes unless the entire normalized candidate is exactly six digits. Use a tenant/pincode cache with proposed five-minute TTL for definitive serviceability results. On expiry query again. Never cache a timeout as serviceable. Reject unserviceable codes and request correction before the address write.

Send the provider-independent IntentExtractor only locally allowlisted intent cues, pending action category and opaque per-turn slot markers. Drop raw text, courier remarks and identifiers. Map any needed remark to a locally recognized reason enum, discarding instructions. On uncertain parsing bypass external inference, clarify locally or escalate. Provider retention settings do not change this boundary. Validate structured output against a closed Pydantic schema of intents and slot references, rejecting unknown references. Only deterministic policy may authorize an action.

Bind confirmation to the active episode, action and current fields. Explicit instruction with complete fields or an affirmative reply to a specific outstanding proposal can authorize execution if policy checks pass. A statement of difficulty, unsupported inference or generic affirmation outside that state cannot. For refusal require an insistent or confirmed return. Execute as soon as authorized. Keep local turn sequence, proposal revision and action ID. Replayed text alone cannot identify a duplicate. Replaying a completed proposal returns its durable outcome subject to silence rules.

## Request lifecycle and recovery

1. The evaluator handler checks current episode, consent, IST clock, suppression and ownership. Lock the episode row briefly. Insert or reuse a logical action with a unique constraint on tenant, NDR episode, action type and proposal revision. For bookings also enforce one pending or confirmed booking per tenant/episode, across conversations. A subsequent distinct NDR on the same AWB is independently eligible.
2. Atomically claim by conditional update from ready to dispatching with a lease, fencing version and immutable payload. Commit an opaque idempotency key once. Competing requests read the existing record. Release all DB transactions before limiter waits or HTTP. Revalidate cancellation/ownership after waits and immediately before dispatch.
3. The same request awaits HTTPX and commits verified TMS success and the localized result together using the claim version. Only then return resolution. STOP supersedes the reply even if TMS accepted the action. A concurrent caller may observe completion within its deadline, otherwise use the proposed 503 policy in [the API contract](docs/API_CONTRACT.md).
4. Proposed limits: 15 seconds total per request including queueing, up to three attempts, 2 seconds connect and 4 seconds read per attempt, bounded by remaining deadline. For transient 5xx apply full jitter up to 0.5 then 1 second. Respect Retry-After seconds or HTTP date by blocking the whole key until eligible. Never shorten a server delay to fit the deadline. No retry for definitive validation/auth failures. For a potentially applied write, reconcile before retrying. Retry only with the original key within verified replay guarantees.
5. On timeout, crash or expired lease, persist or recover an uncertain action. Read shipment status/timeline for evidence specific to this episode and action. A status shared by multiple episodes is insufficient. Commit a matching outcome, or replay only if safe under the verified contract. Otherwise maintain pending and escalate for manual reconciliation. Proposed recovery schedule: 1, 5 and 15 minutes then desk review. Never replace an uncertain booking with a fresh key.

## Ingestion, scheduling and rate limits

Poll open NDR pages, follow next_page to null, upsert by tenant/ndr_id and advance checkpoints after durable receipt. Periodically rescan from page one to tolerate shifting pages and webhook loss. Verify webhook hints via authenticated reads before acting. Resume due timers and pending actions from the database after restart.

All outbound TMS attempts, including retries, background reads and reconciliation, share one scheduler per credential fingerprint. Serialize admission immediately before dispatch. Persist timestamps across restarts. At most 30 admissions in any rolling 60 seconds, with at most 20 background admissions in that window. Prioritize interactive reads and writes for the remaining capacity. Deduct every attempt, honor key-wide cooldowns, and expire interactive waits at the request deadline. Inject an Asia/Kolkata clock for business dates. Treat same-day elapsed slot cutoffs as a proposed rule requiring agreed local slot times.

## Security and telemetry

Encrypt evaluator credentials and sensitive transcripts at rest with separately managed keys. Bind opaque conversation IDs to a tenant and scoped credential reference. Desk sessions require authentication, role checks and tenant filters on every record and aggregate. Disable header/body capture in proxies, HTTPX, exceptions and tracing. Log only allowlisted metrics, timings, status categories and random internal correlation IDs. Restrict retention and audit access. Authentication provider, contact transport and retention periods require deployment approval.

TMS admission uses a persisted per-key row and a two-slot database semaphore. Interactive admissions are capped at 29 per minute to preserve polling progress. Release the database transaction before waiting or sending HTTP.

## Durable conversation records

A Store is scoped to one tenant. Composite foreign keys keep episode, conversation, message and action references in that tenant. Multiple NDR IDs may reference one AWB. A conversation holds partial encrypted slots, version, reminder count/time and current human owner. Claim and release check the expected version and append an audit event in the same transaction.

Actions start as immutable proposals. Authorize before claiming and pass the persisted action UUID as the TMS idempotency key. A partial unique index admits one active or confirmed reattempt per episode. Claim commits a fencing token before returning the decrypted payload. Complete only with that token. Reconciliation rotates the token on stale dispatches and marks them uncertain. Use episode-specific TMS evidence before recording a final disposition.

Opt-out inserts a keyed phone identifier in a separate tenant-scoped table. It can proceed independently of pending bookings. Dispatch must check suppression and ownership again immediately before sending. Suppression cannot undo an external action already dispatched.

## Implemented engine and recovery

The evaluator and the optional worker use the same Python conversation service. Language selection, STOP detection, free-form address parsing and consent checks run locally. `redact_for_model` strips phones, emails/UPIs, pincodes, numbers, and street/landmark spans before building `SafeContext` (`language`, `intent`, `has_date`, `slot`, `affirmative`, `active_flow`, `expected_field`, `sanitized_cue`). Unambiguous and safety-critical turns short-circuit locally; ambiguous turns call `GeminiIntentExtractor` (`gemini-flash-lite-latest`, 4.0s timeout, 30s cooldown on HTTP 429) for intent, slot, and conversational consent disambiguation, falling back to `LocalExtractor` on any timeout, quota error, or schema mismatch. Deterministic policy (`available_slot`, `Address`, `ActionExecutor`, `STOP`) still gates every TMS action.

The evaluator loads the matching open NDR and shipment using its supplied credential. Encrypted slots preserve the active flow and last prompt between turns. The current NDR city is used as a default for a correction and can be replaced by customer input. Reattempt cutoffs are 12:00, 17:00 and 21:00 IST for morning, afternoon and evening respectively, pending operations approval.

A versioned conversation transition records pending work. The executor commits the immutable proposal and fenced claim, releases the database connection, then dispatches. It verifies the returned shipment identity and action fields before acknowledging. The ledger outcome and final conversation transition are separate commits. Recovery completes a pending transition after a confirmed ledger result. A two-minute stale-claim threshold fences abandoned requests. Unattributed outcomes stay in the ledger for manual review. For a pending conversation without proof after two minutes, the next recovery cycle records an unclaimed escalation. A restart between the pending transition and proposal creation also follows this path. The application never automatically replays an uncertain write.

Each enabled worker cycle scans idle conversations and processes one open NDR page per registered tenant. The page cursor is in memory. Restart resumes from page one and the tenant/episode unique constraint deduplicates intake. Initial outreach, reminders and reconciliation acknowledgements are persisted locally. The authenticated Next.js operations console (`/ops/*`), server-side session auth (`ops_operators`, `ops_sessions`), and opaque-token customer web chat (`/chat/[token]` backed by `chat_links` and `ConversationEngine`) are implemented and proxied through Next.js Route Handlers (`/api/ops/*`, `/api/chat/*`). External WhatsApp/webhook delivery remains outside this prototype scope.
