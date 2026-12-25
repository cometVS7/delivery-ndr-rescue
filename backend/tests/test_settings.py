import logging

import pytest
from pydantic import ValidationError

from app.main import SafeFormatter
from app.settings import Settings


def test_log_formatter_omits_runtime_message_and_arguments():
    record = logging.LogRecord(
        "runtime", logging.WARNING, "", 0, "token=%s", ("canary",), None
    )
    assert SafeFormatter().format(record) == '{"level": "WARNING", "event": "runtime"}'


def test_requires_async_postgres_and_explicit_origins():
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///sample")
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://localhost/test",
            cors_origins=["http://*"],
        )
