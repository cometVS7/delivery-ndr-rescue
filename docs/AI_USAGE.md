# AI usage log

| Task | Model or tool | Contribution | Verification and human review |
|---|---|---|---|
| Discovery and architecture | Codex | Summarized pilot evidence locally and drafted requirements, architecture, contracts and evaluation plan. | Local fixture aggregates checked. Project owner subsequently approved the remediated design. |
| Independent audit and remediation | Gemini Hydrogen (audit, as reported by owner), Codex (remediation) | Audit identified five blockers. Codex revised the design and checked turn counts and language distribution. | Owner approved architecture remediation. |
| 004 and 004.1 | Codex | Scaffolded backend, frontend and CI. Integrated Neon and documented local setup. | Prior verification included real SELECT 1, Alembic connectivity, readiness, five unit tests and frontend checks. Owner approved infrastructure and authorized the baseline commit. |
| 005 | Codex (GPT-6.2) | Reviewed the baseline, relocated canonical documents and implemented the TMS transport and reliability tests from the approved API contract. | 18 backend tests passed, including 13 TMS cases using mock transport or local rate-limit logic. Ruff lint and format checks passed. Human review pending. No live TMS actions taken. |

Earlier Codex model versions were not recorded in the project log. No pilot records or credentials are reproduced here.

Task 006 Part A used Codex to inspect the official sandbox, validate read schemas, implement cache and admission controls, and test PostgreSQL concurrency with synthetic identifiers. All 19 backend tests passed on isolated local PostgreSQL. Human review pending.

Task 006 Parts B/C used Codex to implement tenant-scoped SQLAlchemy tables, the repository and additive migration. Isolated PostgreSQL passed the full 23-test suite, including synthetic concurrency, encryption, suppression and restart checks. Alembic reported no schema drift there. The confirmed Neon production database reached revision 0001. Ordinary DNS failed for the production and expiring test branch endpoints before revision 0002 could be applied remotely. Parts B/C await human review.

Task 007 used Codex (GPT-6) to review and commit the owner-authorized persistence baseline, implement the Python conversation engine, evaluator routes and worker, and write the tests and documentation. Codex exercised all five shipment writes with separate synthetic sandbox cases. Private pilot turns were processed on the local machine against a mock TMS and isolated PostgreSQL. The same pilot was used during language and parser development, so its score measures regression coverage. The application used its deterministic extractor throughout. An approved external model credential was unavailable. The owner approved Task 007 for frontend integration. [Verification and aggregate results](EVALUATION.md)

Task 007.1 used Codex (GPT-6) to review the outgoing history and working tree, check for credentials and pilot identifiers locally, and prepare the frontend handover. Codex checked the mounted routes and OpenAPI paths against the application. The test results in the handover come from the approved Task 007 run. The owner authorized the implementation and handover commits and a private backup to origin/main. [Frontend handover](HANDOVER.md)

Task 008 used Gemini Hydrogen to implement the authenticated operations API (`/ops/*`), customer web chat API (`/chat/*`), Alembic migration `0003_ops_and_chat`, Next.js BFF proxies, operations dashboard (`/ops`, `/ops/inbox`, `/ops/cases/[id]`, `/ops/analytics`, `/login`), and WhatsApp-style customer chat (`/chat/[token]`). All backend tests (including `test_ops_and_chat.py` against Neon), Ruff lint/format, ESLint, TypeScript typecheck, and `next build` were verified locally.

Task 009 used Gemini Hydrogen to add `GeminiIntentExtractor` (configurable `GEMINI_MODEL`, sanitized `SafeContext` only, bounded timeout, deterministic `LocalExtractor` fallback) with `tests/test_llm.py`, reconcile `pytest -rs` skip counts, evaluate a 28-case independent challenge set (`tests/test_challenge_eval.py` against isolated Neon branch `task006-verification`), run Playwright headless Chrome visual verification across desktop and mobile viewports, and author [Deployment guide](DEPLOYMENT.md).

Task 010 / 010.1 used Gemini Hydrogen to resolve the GitHub Actions `.gitignore` (`lib/` -> `frontend/app/lib/ops-types.ts`) CI failure, harden production proxy/cookie/onboarding controls, fix `PREPAID_PENDING` matching in `engine.py`, deploy the application to AWS EC2 Singapore (`47.131.229.191` / `https://47-131-229-191.sslip.io`) with Caddy HTTPS and `systemd` services, verify all mandatory evaluator & live TMS flows externally, and run public incognito browser acceptance.

Task 011.1 used Gemini Hydrogen to activate `gemini-flash-lite-latest` in production on EC2 with `redact_for_model` PII sanitization, ambiguity/consent disambiguation in `policy.py`, 30s `429` cooldown + `LocalExtractor` fallback, live multilingual verification across EN/HI/Hinglish/TA against the TMS sandbox, and 300/300 local policy regression replay.
