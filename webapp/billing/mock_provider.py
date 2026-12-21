"""A local provider that simulates a successful payment.

It exists so the paywall can be developed, demonstrated and tested without a
Stripe account. It is never selected when a real Stripe key is configured.
"""

from __future__ import annotations

import uuid
from urllib.parse import urlencode

from .base import (
    LIFETIME_PLAN,
    CheckoutOutcome,
    CheckoutRequest,
    CheckoutSession,
    WebhookEvent,
)


class MockBillingProvider:
    """Simulate Stripe Checkout with a local confirmation page."""

    name = "mock"

    def __init__(self, app_url: str) -> None:
        """Store the public URL of the application."""
        self.app_url = app_url.rstrip("/")

    def create_checkout_session(self, request: CheckoutRequest) -> CheckoutSession:
        """Return a link to the local simulated checkout page."""
        session_id = f"mock_{uuid.uuid4().hex}"
        query = urlencode({
            "session_id": session_id,
            "plan": request.plan,
            "visitor_id": request.visitor_id,
            "email": request.email,
        })
        return CheckoutSession(
            session_id=session_id,
            url=f"{self.app_url}/api/billing/mock/checkout?{query}",
        )

    def confirm_session(self, session_id: str) -> CheckoutOutcome:
        """Treat every mock session as a paid lifetime purchase."""
        return CheckoutOutcome(
            paid=True,
            plan=LIFETIME_PLAN,
            email=None,
            visitor_id=None,
            stripe_session_id=session_id,
        )

    def parse_webhook(self, payload: bytes, signature: str | None) -> WebhookEvent:
        """Report that the mock provider does not receive webhooks."""
        raise NotImplementedError("El proveedor de pruebas no procesa webhooks.")
