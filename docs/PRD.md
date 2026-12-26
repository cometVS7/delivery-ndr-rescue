# Product requirements

The customer needs a feasible delivery choice, the courier needs one confirmed instruction, and the desk needs a queue showing ownership, transcript, pending action, outcome and age. Operations can claim a conversation, reply and explicitly release it. The dashboard must distinguish requested reattempts from rescued deliveries and show cost per rescue using the discovery scorecard.

| Situation | Required behavior |
|---|---|
| First contact | Ingest each NDR once across webhook and poll. Initiate outreach within 30 minutes in the preferred language, supporting English, Devanagari Hindi, Roman Hinglish and Tamil throughout. |
| Scheduling | Clarify ambiguous date or slot. At execution validate inclusive IST dates today through +3, exclude Sunday, allow morning, afternoon or evening. Block duplicate and conflicting bookings. |
| Address correction | Collect house number/address line, landmark and pincode locally. Verify serviceability before writing. Request correction for an invalid pincode. |
| COD unavailable | Offer prepaid with consent. TMS sends the payment link. Never claim payment completed from a mode change. |
| Refusal | Clarify uncertainty once if needed. Honor an insistent refusal with RTO. |
| Abuse or unrelated requests | Close abuse politely, offer desk contact and avoid a shipment write. Redirect off-topic turns. Never promise discounts, refunds or free delivery. |
| Silence or takeover | Send at most one reminder, then queue for operations. Cancel timers on response, takeover or STOP. Disable automated replies during human ownership. |
| STOP | Persist suppression immediately, write opt-out and allow one confirmation only. Silence applies to subsequent turns and timers. |

Successful action language requires verified TMS completion. Failed dependencies produce a pending state or human task. Keep durable state across restarts, isolate tenants, bound retries and expose queue age, latency, throttling, action failures and sanitized cost metrics. Avoid PII and secrets in logs, traces, reports and model inputs. Validate all requirements through the evaluator and desk flows in EVALUATION.md.

## Acceptance details

Use customer.preferred_language for first contact with English fallback. Switch between English, Hindi, Hinglish and Tamil based on incoming messages while retaining the agreed action and accumulated fields. Parse addresses locally, including city. Reject malformed pincodes before a lookup. Use only fresh, definitive serviceability evidence. Clarify uncertain spans locally. Exclude raw customer content and courier remarks from provider calls.

Confirm the customer's specific requested change when authorization or fields are ambiguous. Execute immediately once the active proposal has all required fields, authorization and policy checks. A repeated affirmation must have the meaning of its current conversation state. Suppress duplicate logical actions per NDR episode. Keep a subsequent episode on the same AWB eligible.

Unclaimed escalation places the thread in the authenticated desk queue. A late reply after silence-only escalation can resume automation before claim. A claimed thread stays silent until explicit release. STOP takes precedence across all episodes for the tenant/customer and cancels reminders, including during takeover. Pending or uncertain writes use the proposed 503 evaluator policy. See [architecture](../ARCHITECTURE.md) for deadlines and transitions.

Report requested bookings, TMS-confirmed dispositions and delivered rescues as separate counts. Publish cost inputs and the delivery attribution window alongside results.
