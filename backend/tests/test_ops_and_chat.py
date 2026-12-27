import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import create_app
from app.schema import tenants
from app.settings import Settings
from app.tms import BASE_URL, TmsClient


def _test_settings():
    return Settings(
        evaluator_enabled=True,
        workers_enabled=False,
        ops_onboarding_enabled=True,
        ops_bootstrap_user=None,
        ops_bootstrap_password=None,
        ops_bootstrap_tms_key=None,
    )


@pytest.mark.skipif(
    os.environ.get("RUN_DB_TESTS") != "1",
    reason="Set RUN_DB_TESTS=1 against a migrated PostgreSQL database",
)
def test_ops_auth_isolation_takeover_chat_and_metrics(monkeypatch):
    monkeypatch.setenv("NDR_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("NDR_SUPPRESSION_KEY", Fernet.generate_key().decode())
    onboard_secret = "test-onboard-secret-xyz"
    monkeypatch.setenv("OPS_ONBOARD_SECRET", onboard_secret)

    tomorrow = (datetime.now(UTC) + timedelta(days=1)).date()
    if tomorrow.weekday() == 6:
        tomorrow = tomorrow + timedelta(days=1)

    def tms_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith("/v1/shipments/") and request.method == "GET":
            awb = path.split("/")[-1]
            return httpx.Response(
                200, json={"awb": awb, "status": "NDR", "timeline": []}
            )
        if path == "/v1/ndr" and request.method == "GET":
            awb = request.url.params.get("awb", "SYN-AWB-1")
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "ndr_id": f"NDR-{awb}",
                            "awb": awb,
                            "reason_code": "CUSTOMER_NOT_REACHABLE",
                            "brand": "TestBrand",
                            "attempt_no": 1,
                            "cod_amount": 599,
                            "customer": {
                                "name": "Test User",
                                "phone": "+919876543210",
                                "preferred_language": "en",
                            },
                            "address": {
                                "city": "Pune",
                                "line1": "12 MG Road",
                                "pincode": "411001",
                            },
                        }
                    ],
                    "next_page": None,
                },
            )
        if path.endswith("/reattempt") and request.method == "POST":
            awb = path.split("/")[-2]
            if "FAIL" in awb:
                return httpx.Response(500, json={"error": "upstream_down"})
            return httpx.Response(
                200,
                json={
                    "awb": awb,
                    "status": "REATTEMPT_SCHEDULED",
                    "next_attempt": {
                        "date": tomorrow.isoformat(),
                        "slot": "afternoon",
                    },
                },
            )
        if path.endswith("/opt-out") and request.method == "POST":
            awb = path.split("/")[-2]
            return httpx.Response(200, json={"awb": awb, "opted_out": True})
        return httpx.Response(404)

    app = create_app(_test_settings())
    backend_options = (
        {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    )
    created_tenants: list[UUID] = []
    with TestClient(app, backend_options=backend_options) as client:
        try:
            # Replace TMS client with mock transport for deterministic tests
            mock_http = httpx.AsyncClient(
                base_url=BASE_URL, transport=httpx.MockTransport(tms_handler)
            )
            app.state.tms = TmsClient(mock_http, AsyncMock())
            app.state.engine.tms = app.state.tms
            app.state.engine.executor.tms = app.state.tms

            # 1. Unauthenticated access rejected
            assert client.get("/ops/auth/me").status_code == 401
            assert client.get("/ops/conversations").status_code == 401
            assert client.get("/ops/metrics").status_code == 401

            # 2. Onboard two isolated tenants
            suffix = uuid4().hex[:8]
            key_a = f"tms-key-a-{suffix}"
            key_b = f"tms-key-b-{suffix}"
            user_a = f"op_a_{suffix}"
            user_b = f"op_b_{suffix}"

            r = client.post(
                "/ops/tenants/onboard",
                headers={"X-Onboard-Secret": onboard_secret},
                json={
                    "tms_api_key": key_a,
                    "username": user_a,
                    "display_name": "Operator A",
                    "password": "password-alpha-123",
                    "role": "admin",
                },
            )
            assert r.status_code == 200
            created_tenants.append(UUID(r.json()["tenant_id"]))
            r = client.post(
                "/ops/tenants/onboard",
                headers={"X-Onboard-Secret": onboard_secret},
                json={
                    "tms_api_key": key_b,
                    "username": user_b,
                    "display_name": "Operator B",
                    "password": "password-beta-123",
                    "role": "operator",
                },
            )
            assert r.status_code == 200
            created_tenants.append(UUID(r.json()["tenant_id"]))

            # 3. Start synthetic episodes via evaluator
            awb_a1 = f"SYN-A1-{suffix}"
            awb_a2 = f"SYN-FAIL-{suffix}"
            awb_b1 = f"SYN-B1-{suffix}"

            s_a1 = client.post(
                "/api/eval/conversations", json={"awb": awb_a1, "tms_api_key": key_a}
            )
            assert s_a1.status_code == 200
            cid_a1 = s_a1.json()["conversation_id"]

            s_a2 = client.post(
                "/api/eval/conversations", json={"awb": awb_a2, "tms_api_key": key_a}
            )
            assert s_a2.status_code == 200
            cid_a2 = s_a2.json()["conversation_id"]

            s_b1 = client.post(
                "/api/eval/conversations", json={"awb": awb_b1, "tms_api_key": key_b}
            )
            assert s_b1.status_code == 200
            cid_b1 = s_b1.json()["conversation_id"]

            # 4. Login as Operator A (forged X-Forwarded-Proto must not mark HTTP cookie Secure)
            assert (
                client.post(
                    "/ops/auth/login",
                    json={"username": user_a, "password": "wrong-password"},
                ).status_code
                == 401
            )
            login_a = client.post(
                "/ops/auth/login",
                headers={"X-Forwarded-Proto": "https"},
                json={"username": user_a, "password": "password-alpha-123"},
            )
            assert login_a.status_code == 200
            assert "Secure" not in login_a.headers.get("set-cookie", "")
            assert client.get("/ops/auth/me").status_code == 200

            # 5. Tenant isolation: Operator A cannot see or claim Tenant B's case
            assert client.get(f"/ops/conversations/{cid_b1}").status_code == 404
            assert (
                client.post(
                    f"/ops/conversations/{cid_b1}/claim", json={"version": 0}
                ).status_code
                == 404
            )

            # 6. List & filter AWB, verify no raw phone/address leaked
            inbox = client.get(f"/ops/conversations?awb={awb_a1}&language=en").json()
            assert inbox["total"] == 1
            item = inbox["items"][0]
            assert item["awb"] == awb_a1
            assert "phone" not in item
            assert "line1" not in item

            # 7. Customer chat access control (invalid token -> 404, valid token -> 200)
            assert client.get("/chat/invalid-token-1234567890").status_code == 404
            link_res = client.post(f"/ops/conversations/{cid_a1}/chat-link")
            assert link_res.status_code == 200
            token_a1 = link_res.json()["chat_path"].split("/chat/")[-1]

            chat_get = client.get(f"/chat/{token_a1}")
            assert chat_get.status_code == 200
            assert chat_get.json()["awb"] == awb_a1
            assert len(chat_get.json()["messages"]) == 1

            # 8. Customer chat flow -> successful TMS reattempt write
            chat_post = client.post(
                f"/chat/{token_a1}/messages",
                json={"text": f"{tomorrow.isoformat()} afternoon"},
            )
            assert chat_post.status_code == 200
            assert chat_post.json()["state"] == "resolved"
            assert chat_post.json()["pending"] is False

            # 9. Pending write handling on awb_a2 (TMS returns 500 -> pending state)
            link_a2 = client.post(f"/ops/conversations/{cid_a2}/chat-link").json()[
                "chat_path"
            ]
            token_a2 = link_a2.split("/chat/")[-1]
            pend_res = client.post(
                f"/chat/{token_a2}/messages",
                json={"text": f"{tomorrow.isoformat()} afternoon"},
            )
            assert pend_res.status_code == 200
            assert pend_res.json()["pending"] is True
            assert pend_res.json()["state"] == "pending"

            # 10. Human takeover & operator reply on cid_a2
            detail_a2 = client.get(f"/ops/conversations/{cid_a2}").json()
            ver = detail_a2["conversation"]["version"]
            claim_res = client.post(
                f"/ops/conversations/{cid_a2}/claim", json={"version": ver}
            )
            assert claim_res.status_code == 200
            assert claim_res.json()["state"] == "claimed"

            # Stale version rejected with 409
            assert (
                client.post(
                    f"/ops/conversations/{cid_a2}/claim", json={"version": ver}
                ).status_code
                == 409
            )

            # Operator sends message
            op_msg = client.post(
                f"/ops/conversations/{cid_a2}/messages",
                json={"text": "Hi, I am checking with the courier hub now."},
            )
            assert op_msg.status_code == 200

            # Customer sends message during takeover -> automated reply disabled ([])
            cust_during_claim = client.post(
                f"/chat/{token_a2}/messages", json={"text": "Thanks, waiting"}
            )
            assert cust_during_claim.status_code == 200
            assert cust_during_claim.json()["messages"] == []
            assert cust_during_claim.json()["human_active"] is True

            # 11. STOP suppression via customer chat
            stop_res = client.post(f"/chat/{token_a1}/messages", json={"text": "STOP"})
            assert stop_res.status_code == 200
            assert stop_res.json()["suppressed"] is True
            # Subsequent turn silent
            after_stop = client.post(
                f"/chat/{token_a1}/messages", json={"text": "Hello?"}
            )
            assert after_stop.status_code == 200
            assert after_stop.json()["messages"] == []

            # 12. Dashboard metrics correctness
            metrics = client.get("/ops/metrics").json()
            assert metrics["summary"]["total_episodes"] == 2
            assert metrics["summary"]["reattempts_requested"] >= 1
            assert metrics["summary"]["pending_write_back"] >= 1
            assert metrics["summary"]["realized_rto_savings_inr"] is None

            # Logout revokes session
            assert client.post("/ops/auth/logout").status_code == 200
            assert client.get("/ops/auth/me").status_code == 401
        finally:
            if created_tenants:

                async def _cleanup():
                    async with app.state.db.sessions.begin() as s:
                        await s.execute(
                            delete(tenants).where(
                                tenants.c.tenant_id.in_(created_tenants)
                            )
                        )

                client.portal.call(_cleanup)
