"""Persistent rolling admission window for the single-worker TMS client."""

import asyncio
import hashlib
import time

from sqlalchemy import JSON, Column, Float, String, Table, select, update
from sqlalchemy.dialects.postgresql import insert

from .database import metadata

windows = Table(
    "tms_rate_windows",
    metadata,
    Column("fingerprint", String(64), primary_key=True),
    Column("admissions", JSON, nullable=False),
    Column("blocked_until", Float, nullable=False),
)


def window_delay(entries, blocked_until, now, background):
    active = [t for t, _ in entries if t > now - 60]
    background_times = [t for t, bg in entries if bg and t > now - 60]
    until = blocked_until
    interactive = [t for t, bg in entries if not bg and t > now - 60]
    if not background and len(interactive) >= 29:
        until = max(until, min(interactive) + 60)
    if len(active) >= 30:
        until = max(until, min(active) + 60)
    if background and len(background_times) >= 20:
        until = max(until, min(background_times) + 60)
    return max(0.0, until - now)


class RateLimiter:
    def __init__(self, sessions):
        self.sessions = sessions
        self.db_slots = asyncio.Semaphore(2)

    async def _update(self, key, background, cooldown=None):
        fingerprint = hashlib.sha256(key.encode()).hexdigest()
        row_filter = windows.c.fingerprint == fingerprint
        async with self.db_slots, self.sessions.begin() as session:
            await session.execute(
                insert(windows)
                .values(fingerprint=fingerprint, admissions=[], blocked_until=0)
                .on_conflict_do_nothing()
            )
            row = (
                await session.execute(
                    select(windows).where(row_filter).with_for_update()
                )
            ).one()
            now = time.time()
            if cooldown is not None:
                await session.execute(
                    update(windows)
                    .where(row_filter)
                    .values(blocked_until=max(row.blocked_until, now + cooldown))
                )
                return 0
            delay = window_delay(row.admissions, row.blocked_until, now, background)
            if not delay:
                active = [entry for entry in row.admissions if entry[0] > now - 60]
                await session.execute(
                    update(windows)
                    .where(row_filter)
                    .values(admissions=active + [[now, background]])
                )
            return delay

    async def acquire(self, key, background):
        while delay := await self._update(key, background):
            await asyncio.sleep(delay)

    async def cooldown(self, key, seconds):
        await self._update(key, False, seconds)
