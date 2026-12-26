# TMS verification

Using the [sandbox reference](https://d2fx6o52qv8n2b.cloudfront.net/), one development tenant was created. Its credentials are stored only in ignored local configuration. Minimal authenticated reads used seeded records.

| Probe | Observed shape |
|---|---|
| Tenant provisioning | tenant_id, api_key, ndr_events |
| NDR feed | data array, page, per_page, total, next_page. Event identity is ndr_id plus awb. The client follows increasing integer pages to null. |
| Shipment | awb, brand, status, payment_mode, cod_amount, address, next_attempt, opted_out, timeline. The sampled status was NDR. Timeline entries contained at, event and detail strings. |
| Pincode | pincode string and valid and serviceable booleans |

Per-call credentials isolate requests. Cache only validated matching pincode responses for five minutes, keyed by credential fingerprint. Each attempt consumes one durable admission. Reserve ten foreground admissions and one background admission per rolling minute. Two concurrent limiter transactions per process bound pool pressure. A failed write with ambiguous outcome requires reconciliation. The transport accepts a JSON object or empty successful write response; downstream resolution requires endpoint-specific confirmation.

All shipment writes, retry faults and registration routes use mock transport tests. Only tenant creation and authenticated reads were exercised live. Dedupe retention, webhook authenticity and definitive write evidence still require sandbox verification.
