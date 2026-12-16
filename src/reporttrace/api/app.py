"""The app factory of the backend (C11).

    uvicorn reporttrace.api.app:create_app --factory --host 127.0.0.1

The app has no CORS middleware (BR-U4-14) and no interactive documentation pages, which
would load scripts from the network (BR-U4-104). Every failure has the one error shape.
"""

from __future__ import annotations

from fastapi import FastAPI

from reporttrace.api.errors import add_error_handlers
from reporttrace.api.reports import ReportCache
from reporttrace.api.routers import evidence, health, library, questions
from reporttrace.runtime import Runtime, build_runtime
from reporttrace.settings import Settings, load_settings


def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI:
    """Build the app. Production passes nothing: the settings are loaded and the runtime
    is built once for the process (BR-U4-9). Tests pass a runtime on a test library.

    A missing or wrong setting raises the ``SettingsError`` of U0, which names variables
    and never a value (BR-U4-13).
    """
    if runtime is None:
        runtime = build_runtime(settings if settings is not None else load_settings())
    app = FastAPI(
        title="ReportTrace",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        on_shutdown=[runtime.close],
    )
    app.state.runtime = runtime
    app.state.reports = ReportCache()
    add_error_handlers(app)
    app.include_router(health.router)
    app.include_router(library.router)
    app.include_router(questions.router)
    app.include_router(evidence.router)
    return app
