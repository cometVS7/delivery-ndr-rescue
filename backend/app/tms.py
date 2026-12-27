"""Authenticated TMS transport. Callers supply durable action keys for writes."""

import asyncio
import hashlib
import random
import re
import time
from contextvars import ContextVar
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import quote

import httpx
from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    validate_call,
)

BASE_URL = "https://d2fx6o52qv8n2b.cloudfront.net"
dispatch_guard = ContextVar("tms_dispatch_guard", default=None)


class TmsError(Exception):
    """Safe error for callers. Never includes upstream content or identifiers."""


class UncertainWrite(TmsError):
    """Reconcile the recorded action before considering a replay."""


class Rejected(TmsError):
    """The TMS definitively refused the request, or local policy cancelled it."""


class Payload(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        str_min_length=1,
        hide_input_in_errors=True,
    )


class Address(Payload):
    line1: str
    city: str
    landmark: str
    pincode: str = Field(pattern=r"^[0-9]{6}$")


class Reattempt(Payload):
    date: date
    slot: Literal["morning", "afternoon", "evening"]
    note: str


class Response(BaseModel):
    model_config = ConfigDict(strict=True, hide_input_in_errors=True)


class Event(Response):
    awb: str
    ndr_id: str


class Page(Response):
    data: list[Event]
    next_page: int | None


class TimelineEntry(Response):
    at: str
    event: str
    detail: str | None


class Shipment(Response):
    awb: str
    status: str
    timeline: list[TimelineEntry]


class Pincode(Response):
    pincode: str
    valid: bool
    serviceable: bool


def validated(model, data):
    try:
        model.model_validate(data)
    except ValidationError:
        raise TmsError("Unexpected TMS response schema") from None
    return data


def retry_after(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        try:
            return max(
                0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()
            )
        except (TypeError, ValueError, OverflowError):
            return 1


def shipment_path(awb):
    if not awb or awb in {".", ".."} or "/" in awb or "\\" in awb:
        raise ValueError("Invalid shipment identifier")
    return f"/v1/shipments/{quote(awb, safe='')}"


class TmsClient:
    def __init__(self, http, limiter):
        self.cache = {}
        self.http = http
        self.limiter = limiter

    async def _request(
        self,
        path,
        key: SecretStr | None,
        *,
        payload=None,
        action_key=None,
        params=None,
        background=False,
    ):
        write = payload is not None
        if write and (
            not action_key or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", action_key)
        ):
            raise ValueError("A stable idempotency key is required")
        token = key.get_secret_value() if key is not None else ""
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if write:
            headers["Idempotency-Key"] = action_key
        dispatched = False
        try:
            async with asyncio.timeout(15):
                for attempt in range(3):
                    await self.limiter.acquire(token, background)
                    guard = dispatch_guard.get()
                    if write and guard is not None and not await guard():
                        raise Rejected("Dispatch cancelled")
                    request = self.http.build_request(
                        "POST" if write else "GET",
                        path,
                        headers=headers,
                        params=params,
                        json=payload,
                    )
                    request.headers.pop("cookie", None)
                    try:
                        dispatched = True
                        response = await self.http.send(request, follow_redirects=False)
                    except httpx.TransportError:
                        if write:
                            raise UncertainWrite("TMS write outcome unknown") from None
                    else:
                        if response.status_code == 429:
                            dispatched = False
                            await self.limiter.cooldown(
                                token, retry_after(response.headers.get("Retry-After"))
                            )
                            continue
                        if response.is_success:
                            if not response.content:
                                return None
                            try:
                                result = response.json()
                                if not isinstance(result, dict):
                                    raise ValueError
                                return result
                            except ValueError:
                                error = UncertainWrite if write else TmsError
                                raise error("Invalid TMS response") from None
                        if response.status_code < 500 and response.status_code != 408:
                            raise Rejected(f"TMS returned HTTP {response.status_code}")
                        if write:
                            raise UncertainWrite("TMS write outcome unknown")
                    if attempt < 2:
                        await asyncio.sleep(random.uniform(0, 0.5 * (2**attempt)))
        except TimeoutError:
            error = UncertainWrite if write and dispatched else TmsError
            raise error("TMS deadline exceeded") from None
        raise TmsError("TMS retry limit reached")

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def shipment(self, key: SecretStr, awb: str, *, background=False):
        return validated(
            Shipment,
            await self._request(shipment_path(awb), key, background=background),
        )

    async def ndr_pages(self, key, *, status="open", awb=None, start_page=1):
        if status not in {"open", "closed"}:
            raise ValueError("Invalid NDR status")
        page = start_page
        while True:
            params = {"status": status, "page": page, "per_page": 50}
            if awb is not None:
                params["awb"] = awb
            data = await self._request(
                "/v1/ndr", key, params=params, background=awb is None
            )
            validated(Page, data)
            following = data["next_page"]
            if following is not None and (
                type(following) is not int or following <= page
            ):
                raise TmsError("Invalid next page")
            yield data
            if following is None:
                return
            page = following

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def pincode(self, key: SecretStr, code: str):
        if not re.fullmatch("[0-9]{6}", code):
            raise ValueError("Expected six-digit pincode")
        cache_key = (hashlib.sha256(key.get_secret_value().encode()).digest(), code)
        entry = self.cache.get(cache_key)
        if entry and entry[0] > time.monotonic():
            return entry[1].copy()
        result = validated(Pincode, await self._request(f"/v1/pincodes/{code}", key))
        if result["pincode"] != code:
            raise TmsError("Mismatched pincode response")
        if len(self.cache) >= 2048:
            self.cache.pop(next(iter(self.cache)))
        self.cache[cache_key] = time.monotonic() + 300, result.copy()
        return result

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def reattempt(
        self, key: SecretStr, awb: str, booking: Reattempt, action_key: str
    ):
        return await self._request(
            shipment_path(awb) + "/reattempt",
            key,
            payload=booking.model_dump(mode="json"),
            action_key=action_key,
        )

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def address(
        self, key: SecretStr, awb: str, address: Address, action_key: str
    ):
        return await self._request(
            shipment_path(awb) + "/address",
            key,
            payload=address.model_dump(),
            action_key=action_key,
        )

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def prepaid(self, key: SecretStr, awb: str, action_key: str):
        return await self._request(
            shipment_path(awb) + "/payment-mode",
            key,
            payload={"mode": "prepaid"},
            action_key=action_key,
        )

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def rto(self, key: SecretStr, awb: str, reason: str, action_key: str):
        return await self._request(
            shipment_path(awb) + "/rto",
            key,
            payload={"reason": reason},
            action_key=action_key,
        )

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def opt_out(self, key: SecretStr, awb: str, action_key: str):
        return await self._request(
            shipment_path(awb) + "/opt-out", key, payload={}, action_key=action_key
        )

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def register_webhook(self, key: SecretStr, url: AnyHttpUrl, action_key: str):
        return await self._request(
            "/v1/webhooks", key, payload={"url": str(url)}, action_key=action_key
        )

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def create_tenant(self, name: str, action_key: str):
        return await self._request(
            "/v1/sandbox/tenants", None, payload={"name": name}, action_key=action_key
        )

    @validate_call(config=ConfigDict(hide_input_in_errors=True, str_min_length=1))
    async def seed_ndr(
        self,
        key: SecretStr,
        reason_code: str,
        language: str,
        customer_name: str,
        action_key: str,
    ):
        return await self._request(
            "/v1/sandbox/ndr",
            key,
            payload={
                "reason_code": reason_code,
                "language": language,
                "customer_name": customer_name,
            },
            action_key=action_key,
        )
