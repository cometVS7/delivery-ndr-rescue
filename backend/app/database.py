import ssl

import certifi
from sqlalchemy import MetaData, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from .settings import Settings

metadata = MetaData()


class Database:
    def __init__(self, settings: Settings, *, migration: bool = False):
        secret = (
            settings.database_url_unpooled
            if migration and settings.database_url_unpooled
            else settings.database_url
        )
        url = make_url(secret.get_secret_value()).set(drivername="postgresql+asyncpg")
        host = url.host or ""
        if migration and host.split(".")[0].endswith("-pooler"):
            raise ValueError("Set DATABASE_URL_UNPOOLED to a direct migration endpoint")
        options = {"timeout": 8, "command_timeout": 10}
        if url.query.get("channel_binding") == "require":
            url = url.set(drivername="postgresql+psycopg").update_query_dict(
                {"sslmode": "verify-full", "sslrootcert": certifi.where()}
            )
            options = {"connect_timeout": 8, "prepare_threshold": None}
        elif host.endswith(".neon.tech") or "sslmode" in url.query:
            if url.query.get("sslmode", "verify-full") not in {
                "require",
                "verify-ca",
                "verify-full",
            }:
                raise ValueError("Expected TLS for remote Postgres")
            if set(url.query) - {"sslmode"}:
                raise ValueError(
                    "Unsupported connection option. Use an asyncpg-compatible TLS URL."
                )
            url = url.difference_update_query(["sslmode"])
            options["ssl"] = ssl.create_default_context()
        self.engine = create_async_engine(
            url,
            pool_pre_ping=True,
            hide_parameters=True,
            connect_args=options,
            pool_size=2,
            max_overflow=1,
            pool_timeout=3,
        )
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def probe(self):
        async with self.sessions() as session:
            await session.execute(text("SELECT 1"))
