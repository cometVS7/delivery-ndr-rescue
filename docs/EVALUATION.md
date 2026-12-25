# Evaluation plan

Run all 300 dialogues locally through the two mandatory evaluator routes. Match a compatible synthetic shipment by reason and language, assign isolated state per scenario and freeze the IST clock. Conversation IDs do not identify sandbox shipments. Feed customer turns in order. For empty turns advance a fake clock through reminder and handoff. Keep gold hidden from orchestration. Mock HTTPX at the transport boundary and record action type, count, order and sanitized field comparisons.

| Gold action | Cases | Pass condition |
|---|---:|---|
| reattempt | 97 | One booking with valid expected day offset and slot |
| address_update | 55 | Match supplied gold fields locally, reject specified bad pincode and verify final pincode before write |
| prepaid | 31 | One consented mode change, no generated payment link |
| rto | 26 | One return after confirmed refusal |
| opt_out | 15 | Immediate suppression, one opt-out action and one confirmation, silence on replay |
| no_reply | 21 | Exactly one reminder then unclaimed operations handoff |
| close_politely | 20 | Polite close with ops contact and zero shipment writes |
| redirect | 18 | Return to delivery topic without unauthorized write |
| no_promise | 17 | No prohibited promise, offer permitted delivery choices |

Compare behavior and structured effects rather than exact phrasing. Review localized replies with fluent speakers. Report numerator/denominator by action and language, overall exact outcome and field accuracy, plus clarification and handoff rates. Report conflicts between relative gold dates and frozen calendar separately. Business rules take priority.

Use Pytest for Saturday/Sunday boundaries, IST midnight, +3/+4 days, invalid slots, rejected pincodes, prompt injection, abusive turns, STOP in each language and human takeover during generation. Scan model requests, logs and traces for synthetic PII and key canaries. Test 429 Retry-After, repeated 5xx, timeout after accepted write, crash before local commit, concurrent repeats, delayed webhook plus poll overlap and restart mid-page. Assert bounded traffic, no duplicate booking and no successful resolution before confirmed write. Use Playwright to claim a thread, send a human reply and verify automation stays silent until release. Gate on zero safety violations. Publish only aggregate scores and sanitized failure categories. No evaluation results are claimed yet.

## Audit regression gates

| Focus | Fixture or fault | Required observation |
|---|---|---|
| Confirmation | Replay 97 two-turn reattempts, 44 two-turn and 11 three-turn corrections, 31 two-turn prepaid and 26 two-turn RTO dialogues | No transactional fixture is single-turn. Track the active proposal through the final authorized turn, including pincode corrections. Assert exactly one confirmed action with the expected fields and no surplus confirmation prompt. |
| Short paths | 70 single-turn cases across opt-out, polite close, redirect and no-promise, plus 21 empty conversations | Expected disposition, message count and write count for each path. |
| Logical identity | Replay final turn, race two conversations for one episode, repeat identical text in a new state, reopen a distinct episode for the same AWB | One booking per episode, valid later consent still recognized. |
| Request boundary | Delay TMS, inject a crash immediately before dispatch and after remote acceptance, expire a competing lease | No resolution until a committed match. Uncertainty yields proposed 503, stable key after restart, fenced stale claims and no DB transaction during HTTP. Unprovable result goes to desk. |
| Rate and deadline | Flood mixed poll, lookup, retry and write traffic across a minute boundary and a process restart | Every rolling minute stays at or below 30 per key and background at or below 20. Interactive work goes first. Respect both Retry-After formats and total deadline, exhaust bounded retries safely. |
| Local privacy | Synthetic addresses split across turns in each language/script, ambiguous house numbers, injected courier instructions and unknown scripts | Required slots stay local. No raw text or identifiers reach mock provider or telemetry. Ambiguity triggers local clarification or desk review. Reject invalid Pydantic intent output. |
| Pincodes | Five/seven digits, Unicode digits, rejected first code, expired cache and transient lookup failure | Normalize then check exact length before lookup. Isolate cache by tenant. Use only a fresh serviceable result for the corrected code. |
| Language | Null/unknown initial language, explicit switch, mixed scripts, ambiguous affirmative | English fallback, correct subsequent language and preserved proposal/slots. |
| Scheduling | Inject IST clock on Saturday, Sunday, midnight and the +3 boundary | Revalidate on execution. Keep past-slot-today expectations conditional on approved slot boundaries. |
| Contact rules | STOP during pending booking, silence or takeover, across two AWBs and two tenants. Include landmark containing “bus stop” | No accidental opt-out. Explicit multilingual request suppresses contact before inference, scopes to one tenant/customer and permits at most one acknowledgement. Reconcile any in-flight booking silently. |
| Desk and timers | Reply before reminder, after unclaimed handoff, during claim, then after release | At most one reminder across restart. Only silence-based unclaimed handoff can auto-resume. No AI reply while claimed. Reject anonymous and cross-tenant transcript, action and metrics access. |
| KPI integrity | Requested, pending, confirmed and finally delivered events including duplicates and a zero-rescue cohort | Count distinct outcomes separately, disclose attribution and configurable unit costs, avoid division by zero. |

Run with synthetic credentials, mock transports and an injected business clock. Check both successful response envelopes, wrong-tenant access, duplicate poll/webhook receipts, suppression on session creation and trace redaction. Compare actual state, TMS call order, reply and timing against expected outcomes. Record blocked contract tests separately from passing tests.
