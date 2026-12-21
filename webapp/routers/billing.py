"""Endpoints for the paywall: checkout, confirmation, webhook and claims."""

from __future__ import annotations

import logging
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse

from ..billing.base import LIFETIME_PLAN, MONTHLY_PLAN, CheckoutRequest
from ..billing.stripe_provider import StripeError
from ..dependencies import (
    AppSettings,
    BillingProviderDep,
    EntitlementStoreDep,
    VisitorId,
)
from ..schemas import (
    CheckoutRequestModel,
    CheckoutResponseModel,
    ClaimRequestModel,
    EntitlementModel,
    MessageResponseModel,
)
from ..storage import current_period

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["billing"])


def _entitlement_model(entitlement, used: int, settings) -> EntitlementModel:
    """Describe the plan and the usage of the current visitor."""
    is_paid = entitlement.is_paid and not entitlement.is_expired
    limit = None if is_paid else settings.free_downloads_per_month
    return EntitlementModel(
        plan=entitlement.plan,
        status=entitlement.status,
        is_paid=is_paid,
        email=entitlement.email,
        downloads_used=used,
        downloads_limit=limit,
        downloads_remaining=None if limit is None else max(limit - used, 0),
        formats=list(
            settings.paid_formats if is_paid else settings.free_formats
        ),
        expires_at=entitlement.expires_at,
    )


@router.get("/status", response_model=EntitlementModel)
def billing_status(
    visitor_id: VisitorId,
    store: EntitlementStoreDep,
    settings: AppSettings,
) -> EntitlementModel:
    """Return the plan and the remaining downloads of the current visitor."""
    entitlement = store.get_entitlement(visitor_id)
    used = store.count_downloads(visitor_id, current_period())
    return _entitlement_model(entitlement, used, settings)


@router.post("/checkout", response_model=CheckoutResponseModel)
def create_checkout(
    payload: CheckoutRequestModel,
    visitor_id: VisitorId,
    provider: BillingProviderDep,
    settings: AppSettings,
) -> CheckoutResponseModel:
    """Open a hosted checkout page for the requested plan."""
    base = settings.app_url.rstrip("/")
    success_url = f"{base}/?checkout=success&session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{base}/?checkout=cancelled"

    try:
        session = provider.create_checkout_session(
            request=_checkout_request(payload, visitor_id, success_url, cancel_url)
        )
    except StripeError as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(err)
        ) from err

    return CheckoutResponseModel(
        url=session.url, session_id=session.session_id, provider=provider.name
    )


def _checkout_request(
    payload: CheckoutRequestModel, visitor_id: str, success_url: str, cancel_url: str
) -> CheckoutRequest:
    """Build the provider agnostic checkout request."""
    return CheckoutRequest(
        visitor_id=visitor_id,
        email=payload.email,
        plan=payload.plan,
        success_url=success_url,
        cancel_url=cancel_url,
    )


@router.post("/confirm", response_model=MessageResponseModel)
def confirm_checkout(
    session_id: Annotated[str, Query(min_length=3)],
    visitor_id: VisitorId,
    provider: BillingProviderDep,
    store: EntitlementStoreDep,
) -> MessageResponseModel:
    """Verify a checkout session and grant the entitlement it paid for."""
    try:
        outcome = provider.confirm_session(session_id)
    except StripeError as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(err)
        ) from err

    if not outcome.paid:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="El pago todavía no se ha completado.",
        )

    target_visitor = visitor_id
    if outcome.visitor_id and outcome.visitor_id != visitor_id:
        # The payment was started in another browser: link it to the email used.
        existing = store.find_by_email(outcome.email) if outcome.email else None
        if existing is None:
            target_visitor = outcome.visitor_id

    store.grant(
        target_visitor,
        email=outcome.email,
        plan=outcome.plan,
        stripe_session_id=outcome.stripe_session_id,
        stripe_customer_id=outcome.stripe_customer_id,
        expires_at=outcome.expires_at,
    )
    return MessageResponseModel(
        message="Plan desbloqueado. Ya puedes descargar sin límites.", plan=outcome.plan
    )


@router.post("/claim", response_model=MessageResponseModel)
def claim_purchase(
    payload: ClaimRequestModel,
    visitor_id: VisitorId,
    store: EntitlementStoreDep,
) -> MessageResponseModel:
    """Link a purchase made with an email to the current browser."""
    existing = store.find_by_email(payload.email)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No encontramos ninguna compra con ese correo.",
        )
    if existing.is_expired:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Esa compra ya expiró. Renueva el plan para volver a usarla.",
        )

    store.grant(
        visitor_id,
        email=payload.email,
        plan=existing.plan,
        stripe_session_id=existing.stripe_session_id,
        stripe_customer_id=existing.stripe_customer_id,
        expires_at=existing.expires_at,
    )
    return MessageResponseModel(
        message="Compra vinculada a este navegador.", plan=existing.plan
    )


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    provider: BillingProviderDep,
    store: EntitlementStoreDep,
    stripe_signature: Annotated[str | None, Header(alias="stripe-signature")] = None,
) -> dict[str, str]:
    """Handle the payment events sent by the billing provider."""
    payload = await request.body()
    try:
        event = provider.parse_webhook(payload, stripe_signature)
    except StripeError as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(err)
        ) from err
    except NotImplementedError:
        return {"status": "ignored"}

    if event.type == "checkout.session.completed" and event.visitor_id:
        store.grant(
            event.visitor_id,
            email=event.email,
            plan=event.plan or LIFETIME_PLAN,
            stripe_session_id=event.session_id,
            stripe_customer_id=event.customer_id,
        )
        logger.info("Entitlement granted to %s", event.visitor_id)

    if event.type == "customer.subscription.deleted":
        store.set_status(MONTHLY_PLAN, "canceled")
        logger.info("Monthly plan marked as canceled")

    return {"status": "ok"}


@router.get("/mock/checkout")
def mock_checkout(
    session_id: Annotated[str, Query(min_length=3)],
    plan: Annotated[str, Query(pattern="^(lifetime|monthly)$")],
    visitor_id: Annotated[str, Query(min_length=4)],
    email: Annotated[str, Query(min_length=3)],
    provider: BillingProviderDep,
    store: EntitlementStoreDep,
    settings: AppSettings,
) -> RedirectResponse:
    """Simulate a successful payment so the paywall can be tested locally.

    This endpoint grants a plan without any payment, so it only exists while the
    mock provider is the one in use. With a real payment provider configured it
    answers 404, otherwise anyone could unlock Pro for free.
    """
    if provider.name != "mock":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No encontrado."
        )

    store.grant(
        visitor_id,
        email=email,
        plan=plan,
        stripe_session_id=session_id,
    )
    target = f"{settings.app_url.rstrip('/')}/?checkout=success&session_id={quote(session_id)}"
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
