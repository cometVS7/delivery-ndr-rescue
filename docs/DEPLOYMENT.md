# Production Deployment Guide

## Architecture & Hosting Topology

Deploy two public services backed by the existing Neon PostgreSQL database (`org-odd-haze-16894015` / `proud-tooth-58146652` / branch `production` at revision `0003_ops_and_chat`):

1. **FastAPI Backend (1 replica, 1 ASGI worker)**
   - **Start command (Linux):**
     ```bash
     python -m uvicorn app.main:create_app --factory --workers 1 --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*' --no-access-log
     ```
   - **Start command (Windows):** append `--loop asyncio:SelectorEventLoop` (required for `psycopg` async mode).
   - **Critical Region Co-location:** Neon project `proud-tooth-58146652` runs in `ap-southeast-1` (Singapore). Deploy FastAPI in `ap-southeast-1` (or a nearby region) so sequential DB transactions complete well within the **15-second evaluator request deadline** (`asyncio.timeout(15)` in `backend/app/evaluator.py`). Cross-continent DB latency (>150ms/query) can trigger `503` timeouts on multi-step evaluator turns.
   - **Reverse Proxy Timeout:** Configure the platform/ingress upstream timeout to **>= 25–30 seconds** so synchronous evaluator writes (`POST /api/eval/conversations` and `POST /api/eval/conversations/{id}/messages`) are never terminated prematurely before TMS confirmation commits.
   - **Database Pooling:** Application pool is pre-capped (`pool_size=2`, `max_overflow=1`) for single-worker safety with Neon transaction pooling (`DATABASE_URL`), while migrations use `DATABASE_URL_UNPOOLED`.

2. **Next.js Frontend (`output: "standalone"`)**
   - Build with `npm run build` (`next build --webpack`) and run `node .next/standalone/server.js` (or `npm run start`).
   - All `/api/ops/*` and `/api/chat/*` browser calls proxy server-side to `API_BASE_URL` with a 45s timeout for `/api/ops/*` and 18s for `/api/chat/*`.

## Required Production Environment Variables

### Backend (server-side only)
- `DATABASE_URL`: Neon pooled connection string (`channel_binding=require` or `sslmode=verify-full`).
- `DATABASE_URL_UNPOOLED`: Neon direct endpoint for `alembic upgrade head`.
- `NDR_ENCRYPTION_KEY`, `NDR_SUPPRESSION_KEY`: Independent 32-byte URL-safe base64 keys; preserve across restarts.
- `EVALUATOR_ENABLED=true`: Mounts mandatory routes `POST /api/eval/conversations` and `POST /api/eval/conversations/{id}/messages`.
- `WORKERS_ENABLED=true` (optional): Enables single-process polling, reminders, and action recovery (`POLL_INTERVAL_SECONDS=300`, `IDLE_SECONDS=1800`). Keep `--workers 1` and `1` replica.
- `CORS_ORIGINS`: Explicit JSON array of public frontend origin(s) if direct browser access is ever enabled, e.g. `["https://ops.example.com"]`. Empty `[]` is safest when using Next.js BFF proxies exclusively.
- `OPS_BOOTSTRAP_USER`, `OPS_BOOTSTRAP_PASSWORD`, `OPS_BOOTSTRAP_TMS_KEY`: Initial restricted demo/operator account + tenant key.
- `OPS_ONBOARDING_ENABLED=false`, `SESSION_COOKIE_SECURE=true`: Keep onboarding disabled in production unless needed, and enforce `Secure` cookies over HTTPS without trusting client-supplied `X-Forwarded-Proto` headers.
- `GEMINI_API_KEY` (optional), `GEMINI_MODEL=gemini-2.5-flash`, `GEMINI_TIMEOUT_SECONDS=3.0`: Enables Gemini runtime intent disambiguation on sanitized `SafeContext`; falls back cleanly to `LocalExtractor` if unset, timed out, or malformed.

### Frontend (server-side only)
- `API_BASE_URL`: Public/private origin of the FastAPI backend (e.g. `https://api.example.com` or internal service URL). Never expose `NEXT_PUBLIC_*` secrets.

## Verification Checks

- **HTTPS & Secure Cookies:** `--proxy-headers` ensures `x-forwarded-proto: https` is honored so `ndr_ops_session` sets `Secure; HttpOnly; SameSite=Lax`.
- **Health & Readiness:**
  - `GET /health` -> `200 {"status": "ok"}` (liveness probe)
  - `GET /ready` -> `200 {"status": "ready"}` (executes `SELECT 1` against Neon; returns `503` if DB is unreachable)
