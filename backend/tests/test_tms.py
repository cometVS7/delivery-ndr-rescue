import asyncio
import json
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import SecretStr

from app.tms import (
    BASE_URL,
    Address,
    Reattempt,
    TmsClient,
    TmsError,
    UncertainWrite,
    retry_after,
)
from app.tms_limits import window_delay


def exercise(handler, scenario):
    async def run():
        async with httpx.AsyncClient(
            base_url=BASE_URL, transport=httpx.MockTransport(handler)
        ) as http:
            await scenario(TmsClient(http, AsyncMock()))

    asyncio.run(run())


KEY = SecretStr("test-only")


def test_page_traversal_and_filter():
    def handler(request):
        page = int(request.url.params["page"])
        assert request.url.params["awb"] == "sample"
        assert request.headers["Authorization"] == "Bearer test-only"
        return httpx.Response(
            200, json={"data": [], "next_page": 2 if page == 1 else None}
        )

    async def scenario(client):
        pages = [page async for page in client.ndr_pages(KEY, awb="sample")]
        assert len(pages) == 2
        client.limiter.acquire.assert_awaited_with("test-only", False)

    exercise(handler, scenario)


@pytest.mark.parametrize("next_page", [1, False, "2", -1])
def test_invalid_cursor_fails_closed(next_page):
    async def scenario(client):
        with pytest.raises(TmsError):
            await anext(client.ndr_pages(KEY))

    exercise(
        lambda _: httpx.Response(200, json={"data": [], "next_page": next_page}),
        scenario,
    )


def test_shipment_writes_and_admin_routes():
    requests = []

    def handler(request):
        assert request.headers["Idempotency-Key"] == "episode-1"
        requests.append(
            (request.url.path.rsplit("/", 1)[-1], json.loads(request.content))
        )
        assert ("Authorization" in request.headers) == (
            request.url.path != "/v1/sandbox/tenants"
        )
        return httpx.Response(204)

    async def scenario(c):
        args = (KEY, "sample")
        k = "episode-1"
        booking = Reattempt(date="2026-12-28", slot="morning", note="confirmed")
        addr = Address(
            line1="synthetic", landmark="test", city="sample", pincode="000001"
        )
        await c.reattempt(*args, booking, k)
        await c.address(*args, addr, k)
        await c.prepaid(*args, k)
        await c.rto(*args, "declined", k)
        await c.opt_out(*args, k)
        await c.register_webhook(KEY, "https://example.invalid/hook", k)
        await c.create_tenant("test", k)
        await c.seed_ndr(KEY, "sample", "en", "synthetic", k)
        assert requests == [
            ("reattempt", booking.model_dump(mode="json")),
            ("address", addr.model_dump()),
            ("payment-mode", {"mode": "prepaid"}),
            ("rto", {"reason": "declined"}),
            ("opt-out", {}),
            ("webhooks", {"url": "https://example.invalid/hook"}),
            ("tenants", {"name": "test"}),
            (
                "ndr",
                {
                    "reason_code": "sample",
                    "language": "en",
                    "customer_name": "synthetic",
                },
            ),
        ]

    exercise(handler, scenario)


def test_throttle_retries_same_key():
    requests = []

    def handler(request):
        requests.append(request.headers["Idempotency-Key"])
        if len(requests) == 1:
            return httpx.Response(429, headers={"Retry-After": "60"})
        return httpx.Response(204)

    async def scenario(c):
        await c.opt_out(KEY, "sample", "persisted")
        c.limiter.cooldown.assert_awaited_once_with("test-only", 60)
        assert requests == ["persisted", "persisted"]

    exercise(handler, scenario)


@pytest.mark.parametrize("failure", ["timeout", "5xx", "malformed"])
def test_ambiguous_write_never_replayed(failure):
    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("private detail")
        if failure == "5xx":
            return httpx.Response(503, text="private detail")
        return httpx.Response(200, text="private detail")

    async def scenario(c):
        with pytest.raises(UncertainWrite) as err:
            await c.opt_out(KEY, "sample", "persisted")
        assert "private detail" not in str(err.value)
        assert c.limiter.acquire.await_count == 1

    exercise(handler, scenario)


def test_read_retry_bound_and_permanent_failure(monkeypatch):
    monkeypatch.setattr("app.tms.random.uniform", lambda *args: 0)
    responses = iter([503, 503, 503, 401, 200])

    async def scenario(c):
        with pytest.raises(TmsError, match="retry limit"):
            await c.shipment(KEY, "sample")
        with pytest.raises(TmsError, match="401"):
            await c.pincode(KEY, "000001")
        assert (await c.pincode(KEY, "000001"))["valid"]
        assert (await c.pincode(KEY, "000001"))["serviceable"]
        with pytest.raises(ValueError):
            await c.pincode(KEY, "12345")
        with pytest.raises(ValueError):
            await c.opt_out(KEY, "sample", "")
        assert c.limiter.acquire.await_count == 5

    exercise(
        lambda r: httpx.Response(
            next(responses),
            json={"pincode": "000001", "valid": True, "serviceable": True},
        ),
        scenario,
    )


def test_per_tenant_headers_and_cookies():
    seen = []

    def handler(r):
        seen.append((r.headers["Authorization"], r.headers.get("cookie")))
        return httpx.Response(
            200,
            json={"awb": "x", "status": "NDR", "timeline": []},
            headers={"set-cookie": "test=one; Path=/"},
        )

    async def scenario(c):
        await c.shipment(KEY, "a")
        await c.shipment(SecretStr("another"), "b")
        assert seen == [("Bearer test-only", None), ("Bearer another", None)]

    exercise(handler, scenario)


def test_rolling_minute_and_key_cooldown():
    bg = [[10, True]] * 20
    assert window_delay(bg, 0, 11, True) == 59
    assert window_delay(bg, 0, 11, False) == 0
    full = bg + [[20, False]] * 10
    assert window_delay(full, 0, 11, False) == 59
    assert window_delay(full, 0, 70, True) == 0
    assert window_delay([], 100, 70, False) == 30
    assert retry_after("oops") == 1
    assert (
        7 <= retry_after(format_datetime(datetime.now(UTC) + timedelta(seconds=9))) <= 9
    )
