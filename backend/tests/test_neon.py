import ssl
from unittest.mock import patch

import pytest

from app.database import Database
from app.settings import Settings


def test_pooled_app_and_direct_migration_use_verified_tls():
    settings = Settings(
        database_url="postgresql://example-pooler.neon.tech/test?sslmode=require",
        database_url_unpooled="postgresql://example.neon.tech/test?sslmode=require",
    )
    with patch("app.database.create_async_engine") as engine:
        for migration, host in [
            (False, "example-pooler.neon.tech"),
            (True, "example.neon.tech"),
        ]:
            Database(settings, migration=migration)
            url = engine.call_args.args[0]
            assert url.host == host
            assert url.drivername == "postgresql+asyncpg"
            tls = engine.call_args.kwargs["connect_args"]["ssl"]
            assert tls.check_hostname and tls.verify_mode == ssl.CERT_REQUIRED


def test_migration_rejects_pooled_endpoint(monkeypatch):
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)
    settings = Settings(
        _env_file=None, database_url="postgresql://example-pooler.neon.tech/test"
    )
    with pytest.raises(ValueError, match="direct migration"):
        Database(settings, migration=True)
