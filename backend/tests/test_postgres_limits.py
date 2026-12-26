import asyncio
import hashlib
import os
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.database import Database
from app.settings import Settings
from app.tms_limits import RateLimiter, windows


@pytest.mark.skipif(
    os.getenv("RUN_DB_TESTS") != "1", reason="requires migrated development database"
)
def test_real_rolling_limit():
    async def run():
        db = Database(Settings())
        keys = [uuid4().hex for _ in range(2)]
        limiter = RateLimiter(db.sessions)
        try:
            results = await asyncio.gather(
                *(limiter._update(keys[0], True) for _ in range(22))
            )
            assert results.count(0) == 20
            results = await asyncio.gather(
                *(limiter._update(keys[0], False) for _ in range(12))
            )
            assert results.count(0) == 10
            assert await RateLimiter(db.sessions)._update(keys[0], False) > 0
            assert await limiter._update(keys[1], False) == 0
        finally:
            async with db.sessions.begin() as session:
                await session.execute(
                    delete(windows).where(
                        windows.c.fingerprint.in_(
                            [hashlib.sha256(k.encode()).hexdigest() for k in keys]
                        )
                    )
                )
            await db.engine.dispose()

    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
