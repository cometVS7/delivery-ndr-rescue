# Delivery NDR Rescue | Pilot discovery

About 18% of COD shipments fail on the first attempt. A 40-person desk calls from spreadsheets, reaches roughly 35% of customers and often intervenes after return processing begins. Each return costs the brand INR 150–200. The pilot should contact customers in their language within 30 minutes, resolve recoverable failures and put confirmed instructions in the courier's TMS before the next run.

## Evidence and scope

Local inspection of the v1.1 pack found 2,000 COD events. Reasons were unreachable (757), address issue (462), future delivery (270), refusal (266) and cash unavailable (245). Records contain shipment and event identifiers, attempt number/time, brand, reason, remark, payment details, customer, address and items. Customer records contain name, phone and language. Address records contain line, city and pincode. Items contain SKU, name and quantity.

The 300 labeled dialogues contain a conversation ID, reason, language, city, brand, ordered customer turns and gold fields. Language counts are English 94, Hinglish 88, Hindi 69 and Tamil 49. Twenty-one have no incoming turns. Dialogues have no AWB field. Sandbox keys receive fresh identifiers and attempt times. These fixtures describe scenarios and cannot establish field delivery success.

## Four-week scorecard

| Measure | Target and proposed measurement |
|---|---|
| Pilot-brand RTO | Reduce 31% to below 24%. Compare returned shipments / eligible shipments using the same cohort definition and maturity window as the baseline. |
| Reattempt success | Above 70%. Track delivered reattempts / completed reattempts and report pending separately. |
| Time to resolution | Median under two hours from failed attempt to verified disposition. Report unresolved volume and age alongside median. |
| Outreach | Every eligible NDR within 30 minutes of failed attempt. Track dispatch and confirmed receipt separately. |
| Unit economics | Divide attributable channel, model, infrastructure and desk costs by verified rescued deliveries. Explain costs above INR 10 per rescue. |

## Constraints and open decisions

Prioritize chat, safe write-back, evaluator compatibility and desk takeover. STOP suppresses contact immediately. A silent customer gets one reminder then human follow-up. Scheduling uses IST, excludes Sundays and allows today through three days ahead. Validate addresses and avoid duplicate bookings even after timeouts.

Assumptions pending client approval include using delivered-after-intervention as a rescue proxy and first outbound dispatch as the outreach clock endpoint. Confirm cohort denominator, attribution and delivery-status source with operations. Agree on channel, reminder timing, human coverage and retention. Ask TMS engineering about pagination consistency, webhook authenticity, deduplication lifetime and reconciliation after ambiguous writes.

Sources are the client brief, kickoff transcript, pilot README and local aggregates from both pilot datasets.

The source field customer.preferred_language is Hindi for 675 events, English for 452, Tamil for 260 and null for 613. Start unknown-language threads in English and adapt to incoming turns. Distinguish requests, TMS-confirmed resolutions and downstream delivered rescues. For cost per rescue, configure channel volume × unit tariff, model usage × tariff, desk minutes × loaded rate and allocated hosting for the cohort. Divide their sum by unique verified rescued deliveries. Show inputs and report unavailable when the denominator is zero.
