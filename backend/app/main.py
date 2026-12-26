import asyncio
import json
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from .database import Database
from .settings import Settings
from .tms import BASE_URL, TmsClient
from .tms_limits import RateLimiter


class SafeFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "level": record.levelname,
                "event": getattr(record, "safe_event", "runtime"),
            }
        )


def create_app(settings=None):
    handler = logging.StreamHandler()
    handler.setFormatter(SafeFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    try:
        settings = settings or Settings()
    except ValidationError:
        raise RuntimeError("Invalid application settings") from None

    @asynccontextmanager
    async def lifespan(app):
        db = Database(settings)
        app.state.db = db
        try:
            async with httpx.AsyncClient(
                base_url=BASE_URL, timeout=httpx.Timeout(4, connect=2), trust_env=False
            ) as http:
                app.state.tms = TmsClient(http, RateLimiter(db.sessions))
                yield
        finally:
            await db.engine.dispose()

    app = FastAPI(title="Delivery NDR Rescue", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(o).rstrip("/") for o in settings.cors_origins],
        allow_methods=["GET"],
    )

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc):
        return JSONResponse({"error": "invalid_request"}, status_code=422)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc):
        return JSONResponse(
            {"error": "request_failed"},
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc):
        return JSONResponse({"error": "internal_error"}, status_code=500)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(request: Request):
        try:
            async with asyncio.timeout(12):
                await request.app.state.db.probe()
        except Exception:
            logging.warning("probe", extra={"safe_event": "database_unavailable"})
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ready"}

    return app
