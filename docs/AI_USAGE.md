# AI usage log

| Task | Model or tool | Contribution | Verification and human review |
|---|---|---|---|
| Discovery and architecture | Codex | Summarized pilot evidence locally and drafted requirements, architecture, contracts and evaluation plan. | Local fixture aggregates checked. Project owner subsequently approved the remediated design. |
| Independent audit and remediation | Gemini Hydrogen (audit, as reported by owner), Codex (remediation) | Audit identified five blockers. Codex revised the design and checked turn counts and language distribution. | Owner approved architecture remediation. |
| 004 and 004.1 | Codex | Scaffolded backend, frontend and CI. Integrated Neon and documented local setup. | Prior verification included real SELECT 1, Alembic connectivity, readiness, five unit tests and frontend checks. Owner approved infrastructure and authorized the baseline commit. |
| 005 | Codex (GPT-6.2) | Reviewed the baseline, relocated canonical documents and implemented the TMS transport and reliability tests from the approved API contract. | 18 backend tests passed, including 13 TMS cases using mock transport or local rate-limit logic. Ruff lint and format checks passed. Human review pending. No live TMS actions taken. |

Earlier Codex model versions were not recorded in the project log. No pilot records or credentials are reproduced here.

Task 006 Part A used Codex to inspect the official sandbox, validate read schemas, implement cache and admission controls, and test PostgreSQL concurrency with synthetic identifiers. All 19 backend tests passed on isolated local PostgreSQL. Human review pending.
