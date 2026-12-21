"""FastAPI application factory for the data-janitor web app."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .billing.base import BillingProvider
from .billing.mock_provider import MockBillingProvider
from .billing.stripe_provider import StripeBillingProvider
from .jobs import JobStore
from .routers import billing as billing_router
from .routers import files as files_router
from .settings import Settings, get_settings
from .storage import EntitlementStore

logger = logging.getLogger(__name__)
FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"

MOCK_PROVIDER_NOT_ALLOWED = (
    "DJ_STRIPE_SECRET_KEY no está configurado y DJ_APP_URL apunta a «{app_url}». "
    "El proveedor de pruebas concede el plan de pago sin cobrar, así que no puede "
    "usarse en un despliegue público. Define DJ_STRIPE_SECRET_KEY o deja "
    "DJ_APP_URL en localhost durante el desarrollo."
)
NO_BILLING_PROVIDER = (
    "No hay proveedor de pagos configurado. Define DJ_STRIPE_SECRET_KEY "
    "o activa DJ_MOCK_BILLING_ENABLED para desarrollo."
)


def build_provider(settings: Settings) -> BillingProvider:
    """Return the billing provider to use for the current configuration."""
    if settings.stripe_configured:
        return StripeBillingProvider(
            secret_key=settings.stripe_secret_key,
            webhook_secret=settings.stripe_webhook_secret,
            price_lifetime=settings.stripe_price_lifetime,
            price_monthly=settings.stripe_price_monthly,
        )
    if settings.mock_billing_enabled:
        if not settings.is_local:
            raise RuntimeError(
                MOCK_PROVIDER_NOT_ALLOWED.format(app_url=settings.app_url)
            )
        logger.warning(
            "DJ_STRIPE_SECRET_KEY no está configurado: se usa el proveedor de pruebas."
        )
        return MockBillingProvider(settings.app_url)
    raise RuntimeError(NO_BILLING_PROVIDER)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""
    settings = settings or get_settings()
    settings.ensure_directories()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """Remove the files of the jobs that are older than the time to live."""
        removed = app.state.job_store.cleanup_expired(settings.artifact_ttl_hours)
        if removed:
            logger.info("Removed %s expired jobs", removed)
        yield

    app = FastAPI(
        title="Data Janitor",
        description=(
            "Sube un CSV sucio, revisa los errores detectados y descarga el archivo limpio."
        ),
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.store = EntitlementStore(settings.database_path)
    app.state.job_store = JobStore(settings.uploads_dir, settings.artifacts_dir)
    app.state.provider = build_provider(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(files_router.router)
    app.include_router(billing_router.router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Report that the service is up and which billing provider it uses."""
        return {"status": "ok", "billing": app.state.provider.name}

    @app.exception_handler(413)
    def file_too_large(request: Request, exc: Exception) -> JSONResponse:
        """Return a readable message when an upload is too big."""
        return JSONResponse(
            status_code=413,
            content={"detail": f"El archivo supera el límite de {settings.max_upload_mb} MB."},
        )

    if FRONTEND_DIST.exists():
        assets = FRONTEND_DIST / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/{full_path:path}")
        def serve_frontend(full_path: str) -> FileResponse:
            """Serve the built single page application."""
            candidate = FRONTEND_DIST / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(FRONTEND_DIST / "index.html")

    return app


app = create_app()


def run() -> None:
    """Start the development server of the web application."""
    import uvicorn  # noqa: PLC0415 - the server is only needed to run the app

    settings = get_settings()
    uvicorn.run(
        "webapp.main:app",
        host="127.0.0.1",
        port=8000,
        reload=not settings.stripe_configured,
    )
