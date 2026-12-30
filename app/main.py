"""Application factory. Importing this module opens and changes nothing."""

from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, transactions
from app.api.errors import UnexpectedErrorMiddleware, install_error_handlers
from app.core.clock import Clock, utc_now
from app.core.config import Settings, get_settings
from app.db.readiness import check_database
from app.db.session import create_db_engine, create_session_factory, enable_wal

DEFAULT_SERVER_URL = "http://localhost:8000"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = app.state.settings
    check_database(settings.database_path)  # never creates, migrates or seeds
    engine = create_db_engine(settings.database_path, settings.busy_timeout_ms)
    try:
        enable_wal(engine)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        yield
    finally:
        engine.dispose()


def create_app(settings: Settings | None = None, *, clock: Clock = utc_now,
               server_url: str = DEFAULT_SERVER_URL) -> FastAPI:
    """`server_url` is the running address when the port is overridden. It is listed
    first so Swagger UI calls this server; the default stays listed for reference."""
    settings = settings or get_settings()
    servers = [{"url": server_url}]
    if server_url != DEFAULT_SERVER_URL:
        servers.append({"url": DEFAULT_SERVER_URL})
    app = FastAPI(
        title="FinTrack \u2014 Personal Finance Tracker API",
        description="Record income and expenses, classify them automatically, reject accidental "
                    "duplicates and summarize each month. Amounts are INR decimal strings; "
                    "timestamps and reporting months are UTC.",
        version="1.0.0",
        servers=servers,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.clock = clock
    install_error_handlers(app)
    # The last middleware added is outermost: CORS wraps the error middleware.
    app.add_middleware(UnexpectedErrorMiddleware)
    # Swagger UI opened at 127.0.0.1 calls the 'localhost' server URL (and vice versa),
    # which the browser treats as cross-origin, so the API's own loopback origins are allowed.
    port = urlsplit(server_url).port
    own = [f"http://localhost:{port}", f"http://127.0.0.1:{port}"]
    app.add_middleware(
        CORSMiddleware, allow_origins=[*settings.cors_origins, *own], allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "Accept"],
        expose_headers=["Retry-After"])
    app.include_router(transactions.router)
    app.include_router(health.router)
    return app


app = create_app()
