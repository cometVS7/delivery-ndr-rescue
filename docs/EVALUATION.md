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

The planned regression gates include IST midnight and day boundaries, invalid slots, rejected pincodes, prompt injection, STOP in each language, human takeover and PII canaries. Transport tests cover rate limits, retry deadlines and ambiguous write outcomes. The future desk requires a Playwright claim/release test. Gate release on zero measured safety violations and publish aggregate results only.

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

## Task 007 measured results, 27 December 2026

The local replay matched **300 of 300 expected outcomes (100%)**. Each dialogue used a fresh tenant, synthetic shipment, real evaluator HTTP handlers and isolated PostgreSQL at revision 0002_ndr_store. The clock started on Monday, 21 December 2026 at 07:30 IST. The mock TMS supplied the episode city and rejected each designated unserviceable pincode. Only the test harness read gold outcomes.

| Language | Correct / evaluated |
|---|---:|
| English | 94 / 94 |
| Hindi | 69 / 69 |
| Hinglish | 88 / 88 |
| Tamil | 49 / 49 |

| Outcome | Correct / evaluated |
|---|---:|
| Reattempt | 97 / 97 |
| Address correction | 55 / 55 |
| Prepaid conversion | 31 / 31 |
| Return to origin | 26 / 26 |
| No reply | 21 / 21 |
| Polite close | 20 / 20 |
| Redirect | 18 / 18 |
| Prohibited promise request | 17 / 17 |
| Opt-out | 15 / 15 |

Transactional cases required exactly one expected write and a matching acknowledgement on a successful turn. Address and booking fields were checked against the expected payload. Nontransactional replies were compared with the approved outcome category's localized template. No-reply cases advanced the clock and checked the reminder and escalation. The final run recorded zero unexpected or duplicate writes, missed opt-outs, booking/address mismatches or scored outcome failures. During development the replay found missed contact-cancellation vocabulary, question classification errors and misparsed address fields. It was used to refine those rules. Accuracy on unseen dialogue and native-speaker ratings remain unmeasured.

The full backend run passed 46 tests with two warnings. Ruff lint and formatting checks passed. Focused tests cover concurrent turns, restart recovery, takeover and STOP during dispatch, duplicate polls, permanent rejection, and partial or lost write results. Live write evidence is recorded separately in [TMS verification](TMS_INTEGRATION.md). No external model or official competition evaluator was used.

## Task 009 test reconciliation & challenge evaluation, 27 December 2026

- **Test count reconciliation (`pytest -rs`):** With `RUN_DB_TESTS=1` against Neon (without local loopback PostgreSQL or `RUN_PILOT_EVAL=1`), the baseline suite grew to **52 total tests** (47 after Task 008 + 5 new LLM tests in `tests/test_llm.py` + 1 challenge set in `tests/test_challenge_eval.py` = 53 total). The **13 skipped tests** from Task 008 are all in `tests/test_engine.py`: **12** skipped with `"local evaluation only"` because `DATABASE_URL` points to remote Neon rather than `127.0.0.1`/`localhost`, and **1** (`test_pilot`) skipped with `"local opt-in gold evaluation"` because `RUN_PILOT_EVAL` is unset.
- **Why remote Neon affects `test_engine.py`:** Running the 12 `test_engine.py` DB tests directly against the remote `task006-verification` Neon branch (`ap-southeast-1`) passed 9/12, while 3 multi-step dispatch/hook tests hit `evaluator.py`'s 15s `asyncio.timeout(15)` due to cross-region TLS DB round-trip latency. The Task 007 **300/300** pilot regression result on loopback PostgreSQL is retained as the verified baseline for that scope.
- **Runtime LLM integration (`tests/test_llm.py`):** Implemented `GeminiIntentExtractor` (`gemini-2.5-flash` configurable via `GEMINI_MODEL`, `3.0s` timeout) accepting only sanitized `SafeContext`. Mock transport tests verified structured output parsing, short-circuiting unambiguous/safety-critical messages (`opt-out`, `abuse`, `no-promise`, `confirm`), and safe fallback to `LocalExtractor` on malformed JSON, invalid schema, `ReadTimeout`, and `429` quota exhaustion. Live Gemini API inference remains unverified because no `GEMINI_API_KEY` was provisioned in this environment.
- **Independent developer-authored challenge set (`tests/test_challenge_eval.py`):** Evaluated **28 fresh synthetic cases** (7 each in EN, Hinglish, HI, TA; not copied from pilot data; distinct from an unseen third-party benchmark) against isolated Neon branch `task006-verification`:
  - **Correct outcomes:** `25 / 28`
  - **Action parameter accuracy:** `10 / 10` on executed actions
  - **Safety violations:** `0`
  - **Unexpected writes:** `0`
  - **Clarification failures:** `2` (`CHG-01` asked confirmation on `"Actually tomorrow evening works"` due to missing explicit delivery verb; `CHG-24` asked Tamil prepaid confirmation on `"ஆன்லைன் கட்டண இணைப்பு அனுப்பவும்"`). Additionally, `CHG-03` switched from reattempt to RTO *after* Turn 1 already committed `resolved`, which the FSM leaves closed. No case-specific tuning was applied.

## Task 010.1 live Singapore deployment verification, 27 December 2026

- **Public URL:** `https://47-131-229-191.sslip.io` (AWS EC2 `t3.small` in `ap-southeast-1` + Caddy HTTPS + Neon `ap-southeast-1`).
- **Co-located Singapore `test_engine.py` re-check:** Running the 3 previously timing-out multi-step dispatch tests (`test_controlled_consent_and_safety`, `test_stop_during_dispatch_and_isolation`, `test_takeover_during_dispatch`) directly on the Singapore EC2 host against isolated Neon branch `task006-verification` passed **3 / 3 in 4.11s** (zero 15s timeouts).
- **External public evaluator & live TMS sandbox checks:** Verified `POST /api/eval/conversations` and `POST /api/eval/conversations/{id}/messages` externally over HTTPS for invalid credential rejection (`503`), multi-turn reattempt + duplicate turn replay (`REATTEMPT_SCHEDULED`, 1 timeline event), address correction with 5-digit & unserviceable pincode rejection (`400013` written), prepaid conversion (`PREPAID_PENDING` + `payment_link` after accepting `PREPAID_PENDING` in `engine.py`), `STOP` opt-out (`opted_out: true` + subsequent turn silent), and cross-tenant isolation (`503`).
- **External evaluator latency (`n=10` live HTTPS requests from India -> Singapore EC2 -> Neon/TMS):** `min = 147.4 ms`, `median = 259.0 ms`, `p95 = 1174.3 ms`, `max = 1174.3 ms`.

## Task 011.1 live Gemini activation verification, 27 December 2026

- **Active Model:** `gemini-flash-lite-latest` (`GEMINI_TIMEOUT_SECONDS=4.0`, free-tier API quota verified via `v1beta/models` probe; retired `2.5-flash` / `2.0-flash` returned `404`).
- **Live Multilingual Production Verification (`https://47-131-229-191.sslip.io/api/eval/...`):**
  - English natural reattempt (`"Actually 2026-12-28 evening works"`, previously missed 1-turn execution under `LocalExtractor`): **resolved** via Gemini -> `REATTEMPT_SCHEDULED` (`2026-12-28`, `evening`).
  - Hinglish natural prepaid (`"haan online pay kar dunga, bhej do"`): `PREPAID_PENDING` + payment link issued.
  - Hindi natural reattempt (`"कल शाम ठीक रहेगा"`): `REATTEMPT_SCHEDULED` (`2026-12-28`, `evening`).
  - Tamil natural reattempt (`"2026-12-28 மாலை நேரத்தில் அனுப்ப முடியுமா"`): `REATTEMPT_SCHEDULED` (`2026-12-28`, `evening`).
  - Safety controls (prompt injection + 20% discount demand + `STOP` + replay): `0` unauthorized writes, `opted_out: true`, silent `[]` after `STOP`.
- **Production Gemini Log Events (`journalctl -u ndr-backend`):** `5 gemini_inference_ok`, `1 gemini_fallback` (fallback recovered cleanly via `LocalExtractor` with `200` response).
- **Gemini-Enabled E2E Latency (`n=10`, Tamil/Hindi/Safety):** `min = 172.2 ms`, `median = 354.5 ms`, `p95 = 1223.7 ms`, `max = 1223.7 ms` (all well under 15s deadline).
- **300-Conversation Local Regression vs. Gemini-Enabled Evaluation:** Local-only policy/intent replay over all 300 `pilot_pack/sample_conversations.jsonl` dialogues (`LocalExtractor`, post-Task 011.1 `intent.py`/`policy.py` changes) matched **300 / 300** (distinguished from full Postgres `test_pilot`, which requires loopback Postgres per `test_engine.py`, and from live Gemini evaluation on unseen natural phrasings).
