import json
from datetime import UTC, datetime

import httpx
from pydantic import SecretStr

from app.intent import Extraction, GeminiIntentExtractor, SafeContext, redact_for_model
from app.policy import decide
from app.settings import Settings


def test_gemini_extractor_success_and_sanitized_payload():
    seen_bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "synthetic-gemini-key"
        body = json.loads(request.content)
        seen_bodies.append(body)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "language": "hinglish",
                                            "intent": "reattempt",
                                            "has_date": False,
                                            "slot": None,
                                            "affirmative": False,
                                            "clarify": True,
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    extractor = GeminiIntentExtractor(
        SecretStr("synthetic-gemini-key"),
        model="gemini-2.5-flash",
        timeout_seconds=2.0,
        client=client,
    )
    ctx = SafeContext(language="hinglish", intent="unknown")
    result = extractor.extract(ctx)
    assert result.intent == "reattempt"
    assert result.clarify is True
    assert extractor.calls == 1
    assert extractor.fallbacks == 0
    # Verify only SafeContext JSON crossed the boundary
    sent_text = seen_bodies[0]["contents"][0]["parts"][0]["text"]
    assert json.loads(sent_text) == ctx.model_dump()


def test_gemini_extractor_skips_unambiguous_and_safety_critical():
    called = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called += 1
        return httpx.Response(500)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    extractor = GeminiIntentExtractor(SecretStr("k"), client=client)

    for ctx in [
        SafeContext(language="en", intent="opt-out"),
        SafeContext(language="hi", intent="abuse"),
        SafeContext(language="ta", intent="no-promise"),
        SafeContext(language="en", intent="confirm", affirmative=True),
        SafeContext(
            language="en",
            intent="reattempt",
            has_date=True,
            slot="afternoon",
            affirmative=True,
        ),
    ]:
        out = extractor.extract(ctx)
        assert out.intent == ctx.intent

    addr_out = extractor.extract_semantic(
        SafeContext(language="en", intent="address"),
        active_flow="address",
        sanitized_cue="[ADDRESS_DETAILS]",
    )
    assert addr_out.intent == "address"
    assert called == 0
    assert extractor.calls == 0
    assert extractor.skipped_unambiguous == 6


def test_gemini_extractor_fallbacks_on_invalid_json_schema_timeout_and_quota():
    ctx = SafeContext(language="en", intent="unknown")

    # 1. Malformed JSON
    c_bad_json = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "{not json"}]}}]},
            )
        )
    )
    e1 = GeminiIntentExtractor(SecretStr("k"), client=c_bad_json)
    r1 = e1.extract(ctx)
    assert r1.intent == "unknown" and r1.clarify is True and e1.fallbacks == 1

    # 2. Invalid schema (unknown intent or extra field)
    c_bad_schema = httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "language": "en",
                                                "intent": "grant_refund",
                                                "has_date": False,
                                                "slot": None,
                                                "affirmative": False,
                                                "clarify": False,
                                            }
                                        )
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        )
    )
    e2 = GeminiIntentExtractor(SecretStr("k"), client=c_bad_schema)
    r2 = e2.extract(ctx)
    assert r2.intent == "unknown" and e2.fallbacks == 1

    # 3. Timeout
    def timeout_handler(r):
        raise httpx.ReadTimeout("timed out")

    e3 = GeminiIntentExtractor(
        SecretStr("k"),
        client=httpx.Client(transport=httpx.MockTransport(timeout_handler)),
    )
    r3 = e3.extract(ctx)
    assert r3.intent == "unknown" and e3.fallbacks == 1

    # 4. Quota exhaustion (429) triggers cooldown & immediate fallback
    e4 = GeminiIntentExtractor(
        SecretStr("k"),
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(429, json={"error": "quota_exceeded"})
            )
        ),
    )
    r4 = e4.extract(ctx)
    assert r4.intent == "unknown" and e4.fallbacks == 1
    r4_cooldown = e4.extract(ctx)
    assert r4_cooldown.intent == "unknown" and e4.fallbacks == 2 and e4.calls == 1


def test_policy_never_sends_raw_pii_to_extractor():
    seen = []

    class SpyExtractor:
        def extract(self, context: SafeContext):
            seen.append(context.model_dump())
            return Extraction(**context.model_dump(), clarify=False)

        def extract_semantic(
            self,
            context: SafeContext,
            *,
            active_flow: str | None = None,
            expected_field: str | None = None,
            sanitized_cue: str = "",
        ):
            seen.append(
                {
                    **context.model_dump(),
                    "active_flow": active_flow,
                    "expected_field": expected_field,
                    "sanitized_cue": sanitized_cue,
                }
            )
            return Extraction(**context.model_dump(), clarify=False)

    slots = {
        "lang": "en",
        "flow": "address",
        "prompted": "address",
        "address": {"city": "Pune"},
    }
    raw = "Flat 42B, Near Temple Road, Pune 411001 call me 9876543210 user@upi"
    decide(slots, raw, SpyExtractor(), datetime(2026, 12, 21, 5, tzinfo=UTC))
    assert len(seen) == 1
    dumped = json.dumps(seen[0])
    assert seen[0]["sanitized_cue"] == "[ADDRESS_DETAILS]"
    assert "9876543210" not in dumped
    assert "Flat 42B" not in dumped
    assert "411001" not in dumped
    assert "user@upi" not in dumped
    assert (
        redact_for_model("Call 9876543210 tomorrow evening")
        == "Call [PHONE] tomorrow evening"
    )


def test_policy_uses_gemini_for_natural_reattempt_disambiguation():
    class DisambiguatingExtractor:
        def extract(self, context: SafeContext):
            return Extraction(
                language=context.language,
                intent="reattempt",
                has_date=True,
                slot="evening",
                affirmative=True,
                clarify=False,
            )

    slots = {
        "lang": "en",
        "flow": "reattempt",
        "prompted": "reattempt",
        "address": {"city": "Mumbai"},
    }
    outcome, payload = decide(
        slots,
        "Actually tomorrow evening works",
        DisambiguatingExtractor(),
        datetime(2026, 12, 21, 5, tzinfo=UTC),
    )
    assert outcome == "execute"
    assert payload["date"] == "2026-12-22"
    assert payload["slot"] == "evening"


def test_settings_gemini_model_configurable():
    s = Settings(
        database_url="postgresql+asyncpg://localhost/test",
        gemini_model="gemini-2.5-flash-lite",
        gemini_timeout_seconds=2.5,
    )
    assert s.gemini_model == "gemini-2.5-flash-lite"
    assert s.gemini_timeout_seconds == 2.5
