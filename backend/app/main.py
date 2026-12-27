import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from .chat import router as chat_router
from .database import Database
from .engine import ConversationEngine
from .evaluator import router
from .intent import GeminiIntentExtractor, LocalExtractor
from .ops import ensure_bootstrap_operator
from .ops import router as ops_router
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
        app.state.settings = settings
        try:
            async with httpx.AsyncClient(
                base_url=BASE_URL, timeout=httpx.Timeout(4, connect=2), trust_env=False
            ) as http:
                app.state.tms = TmsClient(http, RateLimiter(db.sessions))
                extractor = (
                    GeminiIntentExtractor(
                        settings.gemini_api_key,
                        model=settings.gemini_model,
                        timeout_seconds=settings.gemini_timeout_seconds,
                        base_url=str(settings.gemini_base_url),
                    )
                    if settings.gemini_api_key
                    else LocalExtractor()
                )
                app.state.engine = ConversationEngine(
                    db, app.state.tms, extractor=extractor
                )
                with suppress(Exception):
                    await ensure_bootstrap_operator(db, settings)

                async def worker():
                    while True:
                        try:
                            await app.state.engine.cycle(settings.idle_seconds)
                        except Exception:
                            logging.warning(
                                "worker", extra={"safe_event": "worker_cycle_failed"}
                            )
                        await asyncio.sleep(max(30, settings.poll_interval_seconds))

                task = (
                    asyncio.create_task(worker()) if settings.workers_enabled else None
                )
                try:
                    yield
                finally:
                    if task:
                        task.cancel()
                        with suppress(asyncio.CancelledError):
                            await task
        finally:
            await db.engine.dispose()

    app = FastAPI(title="Delivery NDR Rescue", lifespan=lifespan)
    if settings.evaluator_enabled:
        app.include_router(router)
    app.include_router(ops_router)
    app.include_router(chat_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(o).rstrip("/") for o in settings.cors_origins],
        allow_methods=["GET", "POST"],
        allow_credentials=True,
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
