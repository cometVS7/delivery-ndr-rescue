from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_health_and_readiness():
    app = create_app(Settings(database_url="postgresql+asyncpg://localhost/test"))
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        app.state.db.probe = AsyncMock()
        assert client.get("/ready").json() == {"status": "ready"}
        app.state.db.probe.side_effect = OSError("private detail")
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert client.get("/missing").json() == {"error": "request_failed"}
