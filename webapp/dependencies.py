"""FastAPI dependencies shared by the routers."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, Request, Response

from .billing.base import BillingProvider
from .jobs import JobStore
from .settings import Settings
from .storage import EntitlementStore


def get_settings(request: Request) -> Settings:
    """Return the application settings."""
    return request.app.state.settings


def get_store(request: Request) -> EntitlementStore:
    """Return the entitlement store."""
    return request.app.state.store


def get_job_store(request: Request) -> JobStore:
    """Return the job store."""
    return request.app.state.job_store


def get_provider(request: Request) -> BillingProvider:
    """Return the configured billing provider."""
    return request.app.state.provider


def get_visitor_id(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> str:
    """Return the visitor identifier, creating one when the browser is new.

    The identifier lives in an HTTP only cookie, so the free tier applies per
    browser and no account is needed to try the product.
    """
    visitor_id = request.cookies.get(settings.cookie_name)
    if visitor_id:
        return visitor_id

    visitor_id = uuid.uuid4().hex
    response.set_cookie(
        settings.cookie_name,
        visitor_id,
        max_age=60 * 60 * 24 * 365,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return visitor_id


VisitorId = Annotated[str, Depends(get_visitor_id)]
AppSettings = Annotated[Settings, Depends(get_settings)]
EntitlementStoreDep = Annotated[EntitlementStore, Depends(get_store)]
JobStoreDep = Annotated[JobStore, Depends(get_job_store)]
BillingProviderDep = Annotated[BillingProvider, Depends(get_provider)]
