# Delivery NDR Rescue

Development foundation for a delivery exception management pilot. The landing page checks API liveness server-side. The backend exposes liveness and database readiness. See [discovery](docs/discovery.md) and [architecture](ARCHITECTURE.md) for the planned workflows. The backend has an HTTPX TMS client tested with a mock transport. Customer conversations, scheduled ingestion and the authenticated desk are future work.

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

From backend/ against a dedicated migrated PostgreSQL test database, set RUN_DB_TESTS=1 and run the usual Pytest command. Tests create random tenant IDs, encrypt synthetic values with ephemeral keys, and remove only their own rows. Use alembic current and alembic check to verify the schema against the model. The repository has no live conversation routes yet.
