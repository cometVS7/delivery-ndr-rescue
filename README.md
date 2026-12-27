# Delivery NDR Rescue

Delivery NDR Rescue helps customers resolve failed delivery attempts. FastAPI runs a four-language conversation engine, persists consent and outcomes in PostgreSQL, and calls the TMS before acknowledging a shipment change. The Next.js application provides the authenticated operations console (`/ops`, `/ops/inbox`, `/ops/cases/[id]`, `/ops/analytics`, `/login`) and the WhatsApp-style customer web chat (`/chat/[token]`), proxied server-side to FastAPI. See [discovery](docs/discovery.md) and [architecture](ARCHITECTURE.md).

## Repository structure

| Path | Purpose |
|---|---|
| backend/app | FastAPI factory, settings and async PostgreSQL sessions |
| backend/migrations, backend/tests | Alembic environment and Pytest checks |
| frontend/app | Next.js App Router landing page and Tailwind styles |
| docker-compose.yml | Local PostgreSQL, backend and frontend |
| .github/workflows | Linux CI for both projects |
| docs/, ARCHITECTURE.md, AGENTS.md | Approved design, delivery plan and repository rules |

## Windows setup with Docker Compose

Use Docker Desktop with Linux containers and Compose v2. From the repository root run:

```powershell
Copy-Item .env.example .env
```

Set POSTGRES_PASSWORD in .env to a unique local URL-safe value. Compose uses it during the first database initialization. Keep .env private. Subsequent starts reuse the named volume and its original credentials.

```powershell
docker compose config --quiet
docker compose up --build --wait
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/ready
docker compose exec backend alembic upgrade head
docker compose down
```

Open http://localhost:3000 while the stack is up. Ports 3000, 8000 and 5432 bind to loopback. Normal shutdown preserves the database. Readiness executes SELECT 1 and returns HTTP 503 if the connection or query fails. Liveness is independent of PostgreSQL.

## Windows setup with local runtimes

For Docker-free development with Neon, follow [Neon database setup](docs/NEON.md) to populate the backend environment. Then use the local Python and frontend commands below. With Neon configured, skip local PostgreSQL setup and the manual DATABASE_URL assignment.

Use Python 3.12, Node.js 24 and npm. Supply PostgreSQL locally or start only the Compose database with `docker compose up -d --wait db`. Set DATABASE_URL in the backend shell to your own async SQLAlchemy URL, using the form postgresql+asyncpg://USER:PASSWORD@127.0.0.1:5432/DBNAME. Percent-encode reserved URL characters in credentials.

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -c constraints.txt -e ".[dev]"
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --loop asyncio:SelectorEventLoop --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
```

In a second PowerShell window from the repository root:

```powershell
Set-Location frontend
npm.cmd ci
$env:API_BASE_URL = 'http://127.0.0.1:8000'
npm.cmd run dev
```

## Configuration

| Variable | Consumer and behavior |
|---|---|
| POSTGRES_PASSWORD | Required Compose input from the ignored root .env. Compose configures database rescue and user rescue. |
| DATABASE_URL | Required backend URL. The process environment takes precedence over the repository root .env.local and .env, in that order. Compose supplies its own URL. |
| DATABASE_URL_UNPOOLED | Direct connection for Alembic when DATABASE_URL uses the Neon pooler. |
| CORS_ORIGINS | Optional JSON array of explicit HTTP(S) origins. Empty by default locally. Compose allows http://localhost:3000. |
| API_BASE_URL | Server-side frontend setting. Defaults to http://127.0.0.1:8000 locally and uses http://backend:8000 in Compose. |
| EVALUATOR_ENABLED | Default false. Enable on the backend to mount the two evaluator POST routes. |
| WORKERS_ENABLED | Default false. Enables tenant polling, reminders and action recovery in the single ASGI process. |
| POLL_INTERVAL_SECONDS | Time between worker cycles, default 300 seconds, minimum 30. |
| IDLE_SECONDS | Inactivity before one reminder and again before unclaimed escalation, default 1800 seconds. |
| OPS_BOOTSTRAP_USER, OPS_BOOTSTRAP_PASSWORD, OPS_BOOTSTRAP_TMS_KEY | Optional startup bootstrap for an admin operator and tenant in the operations console. |
| OPS_ONBOARD_SECRET | Optional header secret (`X-Onboard-Secret`) for `POST /ops/tenants/onboard`. |
| GEMINI_API_KEY, GEMINI_MODEL, GEMINI_TIMEOUT_SECONDS | Active Gemini runtime inference over sanitized `SafeContext` (production model `gemini-flash-lite-latest`, timeout `4.0s`). Falls back to `LocalExtractor`. |

## Public Deployment & Demo (Task 010.1)

- **Public Application & Evaluator Base URL:** `https://47-131-229-191.sslip.io`
- **Health / Readiness:** `GET /health` (`200`), `GET /ready` (`200` against Neon `0003_ops_and_chat`)
- **Demo Console:** `https://47-131-229-191.sslip.io/login` (restricted synthetic operator account `demo_judge`, seeded with 5 representative demo cases plus a live synthetic sandbox shipment `DLVS10E64315`).
- **Deployment & Recovery Details:** See [Deployment guide](docs/DEPLOYMENT.md).

- **Public demo login:** username `demo_judge`, password `NdrDemoJudge!2026`. This intentionally public credential is for the restricted synthetic demo tenant only; never reuse it for administrative or real customer access.

## Feature status

| Requirement | Status and scope |
|---|---|
| M1 Discovery | Documented in [discovery](docs/discovery.md). |
| M2 TMS reliability | Implemented: pagination, bounded retries, persistent rate limiting and idempotency. |
| M3 Conversation | Implemented: English, Hindi, Hinglish and Tamil; consent, delivery choices, reminder and escalation. |
| M4 TMS write-back | Implemented: verified shipment actions and durable action timeline; live sandbox evidence in evaluation. |
| M5 Operations | Implemented: authenticated inbox, filters, transcripts, human takeover and analytics. |
| M6 Safety | Implemented: local STOP handling, PII sanitization, tenant isolation and prohibited-promise controls. |
| G1 Evaluation and cost | 300/300 local regression; 25/28 earlier developer-authored challenge cases. Cost per rescue is an estimate, not verified production unit economics. |
| G2 Brand configuration | Not fully verified; do not claim complete configurable brand policies. |
| Bonus | Pincode serviceability and Hindi/Tamil script supported; voice and external WhatsApp delivery not claimed. |

## Evidence and AI usage

- [Evaluation results and limitations](docs/EVALUATION.md): includes live Gemini activation, multilingual sandbox tests and fallback evidence.
- [AI usage log](docs/AI_USAGE.md): records Codex and Gemini Hydrogen contributions and human review.
- [Evaluator API contract](docs/API_CONTRACT.md): exact required routes and payloads.
- Production inference uses `gemini-flash-lite-latest`, a 4-second timeout and deterministic fallback. The 300-case regression is not an unseen Gemini accuracy benchmark.

## Engineering checks

From backend, run:

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\ruff check .
.\.venv\Scripts\ruff format --check .
```

From frontend, run:

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

The backend test substitutes a database probe to exercise both readiness branches. CI also starts PostgreSQL and checks real HTTP readiness. Alembic is configured for online migrations. The first migration creates the TMS rate limiter table. Apply it to your development database before using the TMS client. Keep backend deployment at one ASGI worker.

## Persistent store

Revision 0002_ndr_store adds tenant-scoped NDR, conversation, message, action, ownership audit and suppression records. Set NDR_ENCRYPTION_KEY and NDR_SUPPRESSION_KEY in the backend process environment through your local secret manager. Use two independent URL-safe base64 keys, each encoding 32 random bytes. Preserve the keys across restarts. Replacing either key requires migrating ciphertext or suppression identifiers.

From backend/ against a dedicated migrated PostgreSQL test database, set RUN_DB_TESTS=1 and run Pytest. Conversation tests require loopback PostgreSQL. They create random tenants and remove their own rows. Use alembic current and alembic check to verify the schema. To replay the private pilot locally, also set RUN_PILOT_EVAL=1 and run `python -m pytest -q -s tests/test_engine.py -k pilot` with the backend virtual environment active. The replay uses simulated TMS responses.

For the evaluator, apply migrations through 0003_ops_and_chat, supply both persistent encryption and suppression keys in the backend process environment, set EVALUATOR_ENABLED=true and start one worker. Each evaluator session supplies its own TMS credential. Treat the returned conversation ID as a confidential capability. The deterministic extractor needs no model credential. [Evaluator contract](docs/API_CONTRACT.md)
