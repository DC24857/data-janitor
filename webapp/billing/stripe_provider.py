"""Stripe implementation of the billing provider."""

from __future__ import annotations

from typing import Any

import stripe

from .base import (
    LIFETIME_PLAN,
    MONTHLY_PLAN,
    CheckoutOutcome,
    CheckoutRequest,
    CheckoutSession,
    WebhookEvent,
)

CHECKOUT_COMPLETED = "checkout.session.completed"
SUBSCRIPTION_DELETED = "customer.subscription.deleted"


def _as_dict(value: Any) -> dict[str, Any]:
    """Return a plain dictionary for a Stripe object or a plain mapping."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    return {}


class StripeError(RuntimeError):
    """Raised when Stripe rejects a request or a webhook signature.

    The messages live in the class so that every caller raises them the same
    way and the wording only has to be changed in one place.
    """

    NO_PRICE = (
        "No hay un precio de Stripe configurado para el plan «{plan}». "
        "Define DJ_STRIPE_PRICE_LIFETIME o DJ_STRIPE_PRICE_MONTHLY."
    )
    REQUEST_REJECTED = "Stripe rechazó la solicitud de pago: {error}"
    NO_CHECKOUT_URL = "Stripe no devolvió una URL de pago."
    VERIFY_FAILED = "No se pudo verificar la sesión de pago: {error}"
    NO_WEBHOOK_SECRET = "DJ_STRIPE_WEBHOOK_SECRET no está configurado."
    MISSING_SIGNATURE = "Falta la firma del webhook de Stripe."
    INVALID_SIGNATURE = "Firma de webhook inválida: {error}"
    VERIFY_WEBHOOK_FAILED = "No se pudo verificar el webhook de Stripe: {error}"


class StripeBillingProvider:
    """Open Stripe Checkout sessions and verify their webhooks."""

    name = "stripe"

    def __init__(
        self,
        secret_key: str,
        webhook_secret: str = "",
        price_lifetime: str = "",
        price_monthly: str = "",
    ) -> None:
        """Configure the Stripe client."""
        self.secret_key = secret_key
        self.webhook_secret = webhook_secret
        self.price_lifetime = price_lifetime
        self.price_monthly = price_monthly
        http_client = _build_http_client()
        if http_client is None:
            self._client = stripe.StripeClient(secret_key)
        else:
            self._client = stripe.StripeClient(secret_key, http_client=http_client)

    def _price_for(self, plan: str) -> str:
        """Return the Stripe price configured for a plan."""
        price = self.price_lifetime if plan == LIFETIME_PLAN else self.price_monthly
        if not price:
            raise StripeError(
                f"No hay un precio de Stripe configurado para el plan «{plan}». "
                "Define DJ_STRIPE_PRICE_LIFETIME o DJ_STRIPE_PRICE_MONTHLY."
            )
        return price

    @property
    def _checkout(self) -> Any:
        """Return the checkout resource of the client, on the current API version."""
        client = self._client
        v1 = getattr(client, "v1", None)
        if v1 is not None:
            return v1.checkout
        return client.checkout

    def create_checkout_session(self, request: CheckoutRequest) -> CheckoutSession:
        """Create a Stripe Checkout session for a one-off or subscription purchase."""
        mode = "subscription" if request.plan == MONTHLY_PLAN else "payment"
        try:
            session = self._checkout.sessions.create(
                mode=mode,
                line_items=[{"price": self._price_for(request.plan), "quantity": 1}],
                client_reference_id=request.visitor_id,
                customer_email=request.email,
                success_url=request.success_url,
                cancel_url=request.cancel_url,
                metadata={
                    "visitor_id": request.visitor_id,
                    "plan": request.plan,
                },
                subscription_data=(
                    {"metadata": {"visitor_id": request.visitor_id, "plan": request.plan}}
                    if mode == "subscription"
                    else None
                ),
                allow_promotion_codes=True,
            )
        except stripe.StripeError as err:
            raise StripeError(f"Stripe rechazó la solicitud de pago: {err}") from err

        if not session.url:
            raise StripeError("Stripe no devolvió una URL de pago.")
        return CheckoutSession(session_id=session.id, url=session.url)

    def confirm_session(self, session_id: str) -> CheckoutOutcome:
        """Verify that a checkout session was paid and read its metadata."""
        try:
            session = self._checkout.sessions.retrieve(session_id)
        except stripe.StripeError as err:
            raise StripeError(f"No se pudo verificar la sesión de pago: {err}") from err

        metadata = _as_dict(session.metadata)
        paid = session.payment_status in ("paid", "no_payment_required")
        plan = metadata.get("plan") or LIFETIME_PLAN
        visitor_id = metadata.get("visitor_id") or session.client_reference_id
        email = session.customer_details.email if session.customer_details else None
        customer_id = session.customer if isinstance(session.customer, str) else None

        return CheckoutOutcome(
            paid=paid,
            plan=plan,
            email=email,
            visitor_id=visitor_id,
            stripe_session_id=session.id,
            stripe_customer_id=customer_id,
        )

    def parse_webhook(self, payload: bytes, signature: str | None) -> WebhookEvent:
        """Validate the webhook signature and normalise the event."""
        if not self.webhook_secret:
            raise StripeError("DJ_STRIPE_WEBHOOK_SECRET no está configurado.")
        if not signature:
            raise StripeError("Falta la firma del webhook de Stripe.")

        try:
            event = stripe.Webhook.construct_event(
                payload, signature, self.webhook_secret
            )
        except ValueError as err:
            raise StripeError(f"Firma de webhook inválida: {err}") from err
        except stripe.SignatureVerificationError as err:
            raise StripeError(f"No se pudo verificar el webhook de Stripe: {err}") from err

        return self._normalise(event)

    def _normalise(self, event: Any) -> WebhookEvent:
        """Turn a Stripe event into the provider independent shape."""
        if event.type == CHECKOUT_COMPLETED:
            session = event.data.object
            metadata = _as_dict(session.metadata)
            customer_details = getattr(session, "customer_details", None)
            email = getattr(customer_details, "email", None) if customer_details else None
            customer_id = session.customer if isinstance(session.customer, str) else None
            return WebhookEvent(
                type=CHECKOUT_COMPLETED,
                session_id=session.id,
                visitor_id=metadata.get("visitor_id") or session.client_reference_id,
                email=email or metadata.get("email"),
                plan=metadata.get("plan") or LIFETIME_PLAN,
                customer_id=customer_id,
            )

        if event.type == SUBSCRIPTION_DELETED:
            subscription = event.data.object
            metadata = _as_dict(getattr(subscription, "metadata", None))
            customer_id = (
                subscription.customer if isinstance(subscription.customer, str) else None
            )
            return WebhookEvent(
                type=SUBSCRIPTION_DELETED,
                visitor_id=metadata.get("visitor_id"),
                plan=MONTHLY_PLAN,
                customer_id=customer_id,
            )

        return WebhookEvent(type=event.type)


def _build_http_client() -> Any:
    """Return an HTTP client with sane timeouts, falling back to the default one."""
    try:
        import httpx  # noqa: PLC0415 - the client is an optional dependency
    except ImportError:  # pragma: no cover - httpx ships with the Stripe client
        return None
    return httpx.Client(timeout=30.0)
