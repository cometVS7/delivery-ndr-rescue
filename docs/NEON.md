# Docker-free development with Neon

From the repository root, authenticate with `neon login`. Select the approved organization `org-odd-haze-16894015`, project `proud-tooth-58146652` and branch `production`. Initialize with:

```powershell
neon init -y --org-id org-odd-haze-16894015 --project-id proud-tooth-58146652 --branch production --services postgres
```

Check the local .neon target and review neon.ts before running `neon deploy`. The Postgres-only starter config disables Auth. Deploy pulls environment settings into an ignored root environment file. Preserve unrelated settings and keep both database URLs outside frontend/. The root npm manifest belongs to Neon tooling. Run the Next.js commands from frontend/.

FastAPI loads DATABASE_URL and Alembic prefers DATABASE_URL_UNPOOLED. Both accept PostgreSQL URLs through SQLAlchemy's async engine. The generated URLs require SCRAM channel binding. The pinned asyncpg driver lacks that connection option, so these URLs select async psycopg 3 with channel_binding=require intact, sslmode=verify-full and the certifi CA bundle. Automatic preparation is disabled for transaction pooling. Ordinary local PostgreSQL URLs continue to use asyncpg. A pooled hostname is rejected for migrations. Neon connections verify the certificate chain and hostname. The application limits each worker to two pooled connections and one overflow connection, with an eight-second connect timeout and disposal on shutdown. Use one worker. Unsupported URL options fail closed.

After installing the local dependencies described in the README, run from backend/:

```powershell
.\.venv\Scripts\alembic heads
.\.venv\Scripts\alembic current
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --loop asyncio:SelectorEventLoop --workers 1 --no-access-log
```

In another shell, request /health and /ready on http://localhost:8000. Readiness runs SELECT 1 through the application engine. Start the frontend with `npm.cmd run dev` from frontend/. Its server reads API_BASE_URL and checks FastAPI liveness. Use /ready to verify the database separately. The Compose workflow remains available for local PostgreSQL.

References: [Neon SQLAlchemy guide](https://neon.com/docs/guides/sqlalchemy) and [Neon connection pooling](https://neon.com/docs/connect/connection-pooling).
