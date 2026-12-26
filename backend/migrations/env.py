import asyncio

from alembic import context

from app.database import Database
from app.settings import Settings
from app.tms_limits import metadata


def migrate(connection):
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run():
    db = Database(Settings(), migration=True)
    try:
        async with db.engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await db.engine.dispose()


asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
