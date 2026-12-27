# Frontend integration handover

**Approved backend baseline:** `e289803`. The Next.js App Router landing page checks FastAPI liveness server-side. FastAPI owns conversation state, authorization and TMS writes. The operations desk, desk authentication, customer messaging transport and inbound webhook receiver are future work.

## Running the backend on Windows

Start a dedicated PostgreSQL instance, make its connection settings available to FastAPI and Alembic, and supply the two stable application secrets through the backend process environment. Generate the encryption and suppression keys independently and preserve them across restarts. Enable the evaluator routes for integration. The background worker is optional. Docker is optional.

From the repository root, use Python 3.12 and PowerShell. Run the virtual environment creation and dependency installation on first setup.

```powershell
Set-Location backend
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -c constraints.txt -e ".[dev]"
.\.venv\Scripts\alembic heads
.\.venv\Scripts\alembic current
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\alembic current
.\.venv\Scripts\alembic check
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --loop asyncio:SelectorEventLoop --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

Check the target before upgrading. For local integration the expected head is `0002_ndr_store`. Ordinary PostgreSQL uses SQLAlchemy async with asyncpg. For Neon, the application uses the pooled connection and Alembic uses the direct connection. The verified channel-binding configuration selects async psycopg with certificate and hostname verification. The last confirmed Neon revision was `0001_tms_rate_windows`. DNS failed during Task 007, so revision 0002 was verified only on isolated local PostgreSQL. Restore normal DNS and check the direct target before applying the migration there. [Neon setup](NEON.md)

### Configuration names

| Scope | Variables | Purpose |
|---|---|---|
| Backend database | `DATABASE_URL`, `DATABASE_URL_UNPOOLED` | Application connection and direct migration connection |
| Backend process secrets | `NDR_ENCRYPTION_KEY`, `NDR_SUPPRESSION_KEY` | Encrypt sensitive records and derive tenant-scoped contact suppression identifiers |
| Backend features | `EVALUATOR_ENABLED`, `WORKERS_ENABLED` | Mount evaluator routes and start optional polling, reminder and recovery tasks |
| Backend timing and browser access | `POLL_INTERVAL_SECONDS`, `IDLE_SECONDS`, `CORS_ORIGINS` | Polling interval, inactivity interval and explicit allowed origins |
| Next.js server | `API_BASE_URL` | FastAPI origin for server-side requests |
| Optional Compose database | `POSTGRES_PASSWORD` | Local database initialization |
| Local tests | `RUN_DB_TESTS`, `RUN_PILOT_EVAL` | Enable database integration tests and private pilot replay |

The settings loader accepts root environment files for database settings and flags. The store reads its two secret keys from the process environment. The TMS credential comes from the evaluator start request. Keep credentials, private environment files and customer records outside Git and out of browser bundles.

## API available today

The table describes the four application routes. JSON object keys are literal, and angle brackets in strings denote the indicated types. Both POST inputs require exactly the listed fields. Arrays contain ordered assistant messages. An empty array is a valid silent turn.

| Method and path | Request | Response |
|---|---|---|
| GET `/health` | No body | 200 `{"status":"ok"}` |
| GET `/ready` | No body | 200 `{"status":"ready"}` after a database query, or 503 `{"status":"unavailable"}` |
| POST `/api/eval/conversations` | `{"awb":"<shipment identifier>","tms_api_key":"<credential>"}` | 200 `{"conversation_id":"<UUID>","messages":[{"text":"<string>"}]}` |
| POST `/api/eval/conversations/{conversation_id}/messages` | `{"text":"<string>"}` | 200 `{"messages":[{"text":"<string>"}]}` |

The AWB accepts 1–128 characters and excludes whitespace, slash, backslash and the path segments `.` and `..`. The credential accepts 1–2048 characters, message text 1–4000, and the turn path takes a UUID. Schema validation returns 422 `{"error":"invalid_request"}`. The two explicitly rejected AWB path segments return 422 `{"error":"request_failed"}`. An unknown conversation or missing matching episode returns 404. Unavailable TMS operations, rejected writes, uncertain outcomes and the 15-second request deadline return 503. These 404 and 503 evaluator responses use `{"error":"request_failed"}`. Unexpected errors return 500 `{"error":"internal_error"}`. FastAPI also serves GET `/openapi.json` (OpenAPI JSON), `/docs` (Swagger UI), `/docs/oauth2-redirect` (Swagger helper HTML) and `/redoc` (ReDoc HTML).

## Frontend behavior

- Use a Next.js server-side handler for evaluator calls. The configured cross-origin browser middleware permits GET. Keep the evaluator credential and the conversation ID on the server. Bind the opaque ID to the appropriate frontend session. No evaluator endpoint lists conversations or retrieves transcript history.
- Start once per episode and retain its ID. Render only returned messages. An empty array can mean takeover, suppression or a completed turn. A 503 leaves the outcome unresolved from the caller's perspective. Retain the same conversation ID for a retry. The backend owns idempotency and reconciliation.
- FastAPI runs a deterministic English, Hindi, Hinglish and Tamil conversation policy. The runtime extractor accepts allowlisted local concepts. No approved external model credential was available, and no live LLM inference was verified. The backend confirms a shipment change only after checking TMS evidence. Prepaid conversion confirms link issuance.
- Run one ASGI worker and one replica. PostgreSQL stores encrypted transcripts, partial fields, ownership, suppression and action outcomes. The optional worker deduplicates polled episodes, records outreach, sends at most one reminder to the transcript, escalates silence and reconciles uncertain actions. Customer-channel delivery needs a separate integration.
- Proposed desk endpoints in the design documents are unavailable. For a local frontend start, run `npm.cmd ci` and `npm.cmd run dev` from `frontend/`. Check backend liveness and readiness independently.

## Task 008 completion update

- **Database revision:** Applied `0003_ops_and_chat` on Neon (`org-odd-haze-16894015`, project `proud-tooth-58146652`, branch `production`) and verified with `alembic current` and `alembic check`.
- **Operations API & Auth:** Implemented `/ops/auth/login`, `/ops/auth/logout`, `/ops/auth/me`, `/ops/tenants/onboard`, `/ops/conversations`, `/ops/conversations/{id}`, `/ops/conversations/{id}/claim`, `/ops/conversations/{id}/release`, `/ops/conversations/{id}/messages`, `/ops/conversations/{id}/chat-link`, `/ops/metrics`, and `/ops/demo/seed` using `HttpOnly` server-side sessions and strict tenant isolation.
- **Customer Web Chat:** Implemented `/chat/{token}` and `/chat/{token}/messages` backed by opaque `chat_links` tokens and `ConversationEngine`, with Next.js BFF proxies at `/api/ops/*` and `/api/chat/*`.
- **Frontend Console:** Built `/login`, `/ops` (Overview), `/ops/inbox` (NDR Inbox), `/ops/cases/[id]` (Case Detail & Takeover), `/ops/analytics` (Analytics), and `/chat/[token]` (WhatsApp-style Customer Chat).

## Task 009 completion update

- **Runtime LLM:** Added `GeminiIntentExtractor` (`backend/app/intent.py`, `backend/app/settings.py`, `backend/app/main.py`) with configurable `GEMINI_MODEL` (default `gemini-2.5-flash`), bounded `3.0s` timeout, sanitized `SafeContext`-only payloads, unambiguous/safety short-circuits, and automatic `LocalExtractor` fallback. Verified with `tests/test_llm.py` (`MockTransport`); live provider call blocked pending `GEMINI_API_KEY`.
- **Visual Browser Verification:** Verified rendered UI end-to-end with Playwright + headless Chrome (`login`, `ops_overview`, `ops_inbox`, `ops_case_takeover`, `chat_desktop`, `chat_mobile`, `ops_mobile`), confirming live TMS reattempt write-back, human takeover + operator reply, metric updates, `HttpOnly` cookie isolation, and zero exposed DB/TMS secrets.
- **Deployment Readiness:** Added [Deployment guide](DEPLOYMENT.md) covering public Next.js + FastAPI hosting, `ap-southeast-1` Neon co-location for the 15s evaluator deadline, `--proxy-headers` for HTTPS cookies, and `>= 25–30s` proxy timeouts.

## Task 010.1 production deployment update

- **Live Public URL:** `https://47-131-229-191.sslip.io` (AWS EC2 `t3.small`, `ap-southeast-1` Singapore, Caddy HTTPS, `systemd` services `ndr-backend`, `ndr-frontend`, `caddy`).
- **Verified Live:** `/health` (`200`), `/ready` (`200`), external evaluator routes + live TMS writes (`reattempt`, `address`, `PREPAID_PENDING`, `opt-out`), `systemd` auto-restart after `SIGKILL`, `OPS_ONBOARDING_ENABLED=false` lockdown (`404`), and incognito Playwright acceptance (`Secure; HttpOnly` cookies, 0 `5xx` errors).
- **Mode:** Deterministic `LocalExtractor` active (no `GEMINI_API_KEY` provisioned).

## Task 011.1 Gemini activation update

- **Active Production LLM:** `gemini-flash-lite-latest` (`GEMINI_TIMEOUT_SECONDS=4.0`) enabled in `/etc/delivery-ndr-rescue/backend.env` on EC2 `47.131.229.191`, with `redact_for_model` PII stripping, unambiguous/safety short-circuits, 30s HTTP `429` cooldown, and `LocalExtractor` fallback.
- **Verified Live:** English, Hinglish, Hindi, and Tamil natural-phrasing evaluator flows with live TMS writes, safety/STOP enforcement, `5 gemini_inference_ok` + `1 gemini_fallback` events in `journalctl`, and `p95 = 1223.7 ms` latency.

## Verification

From `backend/`, use the migrated loopback test database. Enable both local test flags as described in the [README](../README.md) for the complete run. The pilot replay also requires the private dataset in its ignored local directory.

```powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m pytest -q -s tests/test_engine.py -k pilot
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
```

Task 007 passed **46 backend tests with two warnings**, including the local replay, and both Ruff checks. All **300/300** pilot dialogues matched their scored outcomes with a mock TMS and real local PostgreSQL. The pilot also informed parser development. In a separate isolated live sandbox run, five newly seeded shipments confirmed reattempt, address correction, prepaid conversion, RTO and opt-out. One immediate same-key booking replay produced no second event. Official evaluator acceptance, live model inference and the Neon migration remain unverified. [Evaluation results](EVALUATION.md) · [Live TMS evidence](TMS_INTEGRATION.md)
