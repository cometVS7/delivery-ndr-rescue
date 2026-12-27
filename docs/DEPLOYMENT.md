# Production Deployment Guide

## Live AWS EC2 Singapore Deployment (Task 010.1)

- **Public Application & Evaluator Base URL:** `https://47-131-229-191.sslip.io`
- **Mandatory Evaluator Endpoints:**
  - `POST https://47-131-229-191.sslip.io/api/eval/conversations`
  - `POST https://47-131-229-191.sslip.io/api/eval/conversations/{id}/messages`
- **Host:** AWS EC2 `delivery-ndr-rescue-prod` (`t3.small`, 2 vCPU, 1.9 GiB RAM + 2 GiB swap, Ubuntu 24.04.5 LTS, `ap-southeast-1` Singapore, IP `47.131.229.191`).
- **Database:** Neon PostgreSQL (`org-odd-haze-16894015` / `proud-tooth-58146652` / branch `production` at `0003_ops_and_chat`, `ap-southeast-1` Singapore).
- **Reverse Proxy & TLS:** Caddy v2.11.9 on ports `80`/`443` with automatic Let's Encrypt HTTPS for `47-131-229-191.sslip.io`. Routes `/health`, `/ready`, and `/api/eval/*` directly to `127.0.0.1:8000` (`30s` header timeout), and all UI/BFF routes (`/`, `/login`, `/ops/*`, `/chat/*`, `/api/ops/*`, `/api/chat/*`) to `127.0.0.1:3000` (`60s` header timeout). Ports `3000` and `8000` are bound to `127.0.0.1` only and blocked externally.
- **Services (`systemd` auto-restart & boot enabled):**
  - `ndr-backend.service`: Single-worker Uvicorn (`--workers 1 --proxy-headers --forwarded-allow-ips=127.0.0.1`), env from `/etc/delivery-ndr-rescue/backend.env` (`chmod 600`), `EVALUATOR_ENABLED=true`, `WORKERS_ENABLED=true`, `SESSION_COOKIE_SECURE=true`, `OPS_ONBOARDING_ENABLED=false`.
  - `ndr-frontend.service`: Next.js standalone server (`API_BASE_URL=http://127.0.0.1:8000`).
- **Recovery & Operations:**
  - Check status: `sudo systemctl status ndr-backend ndr-frontend caddy`
  - Restart stack: `sudo systemctl restart ndr-backend ndr-frontend && sudo systemctl reload caddy`
  - View logs: `sudo journalctl -u ndr-backend -n 50 --no-pager`
- **Cost & Availability Risks (through Jan 31, 2027):**
  - `t3.small` in `ap-southeast-1` is not covered by the legacy 12-month `t2.micro`/`t3.micro` free tier (~$0.026/hr, ~$19/mo on-demand, or covered if AWS promotional/student credits apply).
  - Public IP `47.131.229.191` is ephemeral across stop/start unless an Elastic IP is attached; do not stop/start the instance without updating `sslip.io` / `CORS_ORIGINS`.
  - Restrict AWS Security Group inbound TCP `22` to your current IP/CIDR (`ufw` allows `22/tcp`, `80/tcp`, `443/tcp`; `sshd` enforces key-only auth with `PermitRootLogin no` and `PasswordAuthentication no`).

## Architecture & Hosting Topology (Reference)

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
- `GEMINI_API_KEY` (optional), `GEMINI_MODEL=gemini-flash-lite-latest`, `GEMINI_TIMEOUT_SECONDS=4.0`: Enables Gemini runtime intent disambiguation on sanitized context (`SafeContext` + redacted `sanitized_cue`); falls back cleanly to `LocalExtractor` if unset, timed out, or malformed.

### Frontend (server-side only)
- `API_BASE_URL`: Public/private origin of the FastAPI backend (e.g. `https://api.example.com` or internal service URL). Never expose `NEXT_PUBLIC_*` secrets.

## Verification Checks

- **HTTPS & Secure Cookies:** `--proxy-headers` ensures `x-forwarded-proto: https` is honored so `ndr_ops_session` sets `Secure; HttpOnly; SameSite=Lax`.
- **Health & Readiness:**
  - `GET /health` -> `200 {"status": "ok"}` (liveness probe)
  - `GET /ready` -> `200 {"status": "ready"}` (executes `SELECT 1` against Neon; returns `503` if DB is unreachable)
