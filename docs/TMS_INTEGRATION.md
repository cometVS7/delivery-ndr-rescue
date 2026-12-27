# TMS verification

Using the [sandbox reference](https://d2fx6o52qv8n2b.cloudfront.net/), one development tenant was created. Its credentials are stored only in ignored local configuration. Minimal authenticated reads used seeded records.

| Probe | Observed shape |
|---|---|
| Tenant provisioning | tenant_id, api_key, ndr_events |
| NDR feed | data array, page, per_page, total, next_page. Event identity is ndr_id plus awb. The client follows increasing integer pages to null. |
| Shipment | awb, brand, status, payment_mode, cod_amount, address, next_attempt, opted_out, timeline. The sampled status was NDR. Timeline entries contained at, event and detail strings. |
| Pincode | pincode string and valid and serviceable booleans |

Per-call credentials isolate requests. Cache only validated matching pincode responses for five minutes, keyed by credential fingerprint. Each attempt consumes one durable admission. Reserve ten foreground admissions and one background admission per rolling minute. Two concurrent limiter transactions per process bound pool pressure. A failed write with ambiguous outcome requires reconciliation. The transport accepts a JSON object or empty successful write response; downstream resolution requires endpoint-specific confirmation.

## Controlled synthetic writes, 27 December 2026

Five separate newly seeded NDRs in the isolated development tenant exercised the five writes below. Each probe checked the seed identity before mutation and read the shipment timeline afterward. No customer records or credential values are included here. Successful responses were JSON objects with the keys `awb`, `status`, `next_attempt`, `address`, `payment_mode`, `payment_link` and `opted_out`.

| Write | Observed evidence |
|---|---|
| Reattempt | Status and timeline event REATTEMPT_SCHEDULED, matching date and slot. Timeline detail included the submitted note. One immediate replay with the same key returned an identical object and added no second event. |
| Address | Address fields reflected the submitted correction and the timeline contained ADDRESS_UPDATED. Status remained NDR. |
| Payment mode | PREPAID mode, a payment link and PAYMENT_LINK_SENT. These establish conversion and link issuance. Payment settlement requires separate evidence. |
| RTO | Status and timeline event RTO_CONFIRMED after submitting the synthetic refusal reason. |
| Opt-out | opted_out became true and the timeline contained CUSTOMER_OPTED_OUT. Status remained NDR. |

The engine requires matching shipment identity and endpoint-specific fields in the synchronous response. For uncertain reattempts and returns it looks for the action UUID in the corresponding event detail. Recovery accepts that evidence only when present. A generic status or historical event cannot attribute an address, conversion or opt-out to a particular request. Those uncertain writes require review. Replay retention over time, replay on the other four endpoints, webhook authentication and fault behavior in the live sandbox remain unverified. Fault tests use mock transport.
