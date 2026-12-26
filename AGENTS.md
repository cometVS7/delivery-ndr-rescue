# Repository rules for Codex, Gemini and other coding agents

Read docs/discovery.md and the contracts in docs before changing behavior. Prioritize the mandatory evaluator routes and verified TMS outcomes. Label assumptions. Confirm external schemas against authorized documentation or test observations.

Process pilot data locally. Never upload raw records or expose names, addresses, phones, keys or authorization headers in prompts, telemetry, screenshots, fixtures or Git. Use synthetic data in tests and keep credentials server-side. Inspect staged filenames and diffs before a commit. Keep pilot archives, extracted data and local secrets ignored.

Keep model intent extraction behind a provider-independent interface. Enforce scheduling, serviceability, consent, suppression, ownership and commercial policy deterministically. Serialize shipment actions, retain stable idempotency keys and reconcile uncertain writes. Never acknowledge resolution before required write-back. Preserve the evaluator JSON shapes.

During discovery, edit documentation and exclusion rules only. Obtain authorization before tenant creation, live writes, dependency installation, commits or pushes during this phase. Later changes should exercise Pytest policy and integration checks plus Playwright for desk behavior. Report what was actually verified.

Use the approved single-process, single-worker modular FastAPI design in docs/DECISIONS.md. Keep the deterministic Python FSM separate from the Pydantic IntentExtractor. Parse addresses and detect STOP locally before inference. Never pass raw remarks or uncertain text to external models. Execute authorized evaluator writes inside the request and share one restart-safe per-key limiter with background tasks. Scope booking protection to tenant and NDR episode. Check desk authentication, tenant and current ownership on every operation. Treat unresolved writes as pending under the proposed API policy. Verify the repository root before Git operations.
