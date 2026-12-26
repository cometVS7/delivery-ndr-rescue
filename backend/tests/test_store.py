import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.database import Database
from app.repository import Store, ist_date
from app.schema import audit, messages, tenants
from app.settings import Settings


@pytest.fixture
def run_store(monkeypatch):
    if os.getenv("RUN_DB_TESTS") != "1":
        pytest.skip("requires a migrated integration database")
    for name in ["NDR_ENCRYPTION_KEY", "NDR_SUPPRESSION_KEY"]:
        monkeypatch.setenv(name, Fernet.generate_key().decode())

    def exercise(scenario):
        async def run():
            db = Database(Settings())
            stores = [Store(db.sessions, uuid4()) for _ in range(2)]
            try:
                for store in stores:
                    await store.create_tenant("synthetic-credential")
                await scenario(db, *stores)
            finally:
                async with db.sessions.begin() as session:
                    await session.execute(
                        delete(tenants).where(
                            tenants.c.tenant_id.in_([s.tenant for s in stores])
                        )
                    )
                await db.engine.dispose()

        asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)

    return exercise


def test_recover_conversation_and_ciphertext(run_store):
    async def scenario(db, a, b):
        await a.upsert_episode("first", "same-shipment", "0000000000")
        await a.upsert_episode("second", "same-shipment", "0000000000")
        assert (await a.episode("first")).awb == "same-shipment"
        assert await b.episode("first") is None
        cid = await a.create_conversation("first")
        assert cid == await a.create_conversation("first")
        assert await a.transition(
            cid, 0, "escalated", slots={"landmark": "example"}, remind=True
        )
        assert not await a.transition(cid, 1, "waiting", remind=True)
        assert (await a.conversation(cid)).owner is None
        await a.message(cid, "customer", "example-message")
        await db.engine.dispose()
        fresh = Store(db.sessions, a.tenant)
        assert await fresh.history(cid) == [("customer", "example-message")]
        assert await b.conversation(cid) is None
        assert await b.history(cid) == []
        with pytest.raises(IntegrityError):
            await b.message(cid, "customer", "cross-tenant")
        assert await fresh.credential() == "synthetic-credential"
        row = await fresh.conversation(cid)
        assert row.reminded_at.utcoffset() is not None
        assert fresh.open(row.slots) == {"landmark": "example"}
        async with db.sessions() as s:
            encrypted = await s.scalar(
                select(tenants.c.credential).where(a.scope(tenants))
            )
            body = await s.scalar(select(messages.c.body).where(a.scope(messages)))
            assert (
                b"synthetic-credential" not in encrypted
                and b"example-message" not in body
            )
        wins = await asyncio.gather(
            *(a.ownership(cid, 1, who, True) for who in ["one", "two"])
        )
        assert sum(wins) == 1
        owner = (await a.conversation(cid)).owner
        assert not await a.transition(cid, 2, "waiting")
        assert not await a.ownership(cid, 2, "wrong", False)
        assert await a.ownership(cid, 2, owner, False)
        async with db.sessions() as s:
            assert sorted(
                (await s.scalars(select(audit.c.operation).where(a.scope(audit)))).all()
            ) == ["claim", "release"]

    run_store(scenario)


def test_action_races_and_reconciliation(run_store):
    async def scenario(db, a, b):
        await a.upsert_episode("first", "shipment", "0000000000")
        keys = await asyncio.gather(
            *(a.propose("first", "reattempt", 1, {"slot": "morning"}) for _ in range(3))
        )
        key = keys[0]
        assert len(set(keys)) == 1
        with pytest.raises(ValueError):
            await a.propose("first", "reattempt", 1, {"slot": "evening"})
        assert await a.authorize(key)
        second = await a.propose("first", "reattempt", 2, {})
        with pytest.raises(IntegrityError):
            await a.authorize(second)
        assert await b.claim(key) is None
        results = await asyncio.gather(*(a.claim(key) for _ in range(3)))
        claimed = [v for v in results if v]
        assert len(claimed) == 1
        old_token, payload = claimed[0]
        assert payload == {"slot": "morning"}
        recovery = await a.reconciliation(datetime.now(UTC) + timedelta(seconds=1))
        assert len(recovery) == 1 and recovery[0].action_key == key
        assert not await a.finish(key, old_token, "confirmed")
        assert await a.claim(key) is None
        assert await a.finish(key, recovery[0].claim_token, "confirmed")

    run_store(scenario)


def test_suppression_independent_of_booking(run_store):
    async def scenario(db, a, b):
        for ndr, awb in [("one", "shipment-a"), ("two", "shipment-b")]:
            await a.upsert_episode(ndr, awb, "0000000000")
        booking = await a.propose("one", "reattempt", 1, {})
        assert await a.authorize(booking)
        other = await a.propose("two", "address", 1, {})
        assert await a.authorize(other)
        await a.suppress("+91 0000000000")
        assert await a.suppressed("0000000000")
        assert not await b.suppressed("0000000000")
        assert await a.claim(booking) is None and await a.claim(other) is None
        stop = await a.propose("one", "opt-out", 1, {})
        assert await a.authorize(stop) and await a.claim(stop)

    run_store(scenario)


def test_ist_scheduling_date():
    assert str(ist_date(datetime(2026, 12, 26, 18, 30, tzinfo=UTC))) == "2026-12-27"
