"""Tests for the Stripe billing provider.

The tests never reach the Stripe network: they sign the payloads locally with
the same scheme Stripe uses, so the signature verification, the normalisation
of the events and the entitlement granting are all covered.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
import stripe

from webapp.billing.stripe_provider import StripeBillingProvider, StripeError
from webapp.main import create_app
from webapp.settings import Settings
from fastapi.testclient import TestClient

WEBHOOK_SECRET = "whsec_test_secret"


def _signed_header(payload: str, secret: str = WEBHOOK_SECRET) -> str:
    """Build the Stripe signature header for a payload."""
    timestamp = int(time.time())
    return stripe.WebhookSignature.generate_signature_header(
        payload=payload, secret=secret, timestamp=timestamp
    )


def _checkout_event(visitor_id: str = "visitor-123") -> dict:
    """Return a checkout.session.completed event payload."""
    return {
        "id": "evt_1",
        "object": "event",
        "type": "checkout.session.completed",
        "created": int(time.time()),
        "data": {
            "object": {
                "id": "cs_test_1",
                "object": "checkout.session",
                "payment_status": "paid",
                "client_reference_id": visitor_id,
                "customer": "cus_test_1",
                "customer_details": {"email": "ana@example.com"},
                "metadata": {"visitor_id": visitor_id, "plan": "lifetime"},
            }
        },
    }


@pytest.fixture
def provider() -> StripeBillingProvider:
    """Return a Stripe provider that only uses the local webhook secret."""
    return StripeBillingProvider(
        secret_key="sk_test_dummy",
        webhook_secret=WEBHOOK_SECRET,
        price_lifetime="price_lifetime_test",
        price_monthly="price_monthly_test",
    )


class TestWebhookParsing:
    """Verifying and normalising the Stripe events."""

    def test_parses_a_completed_checkout(self, provider):
        payload = json.dumps(_checkout_event())

        event = provider.parse_webhook(payload.encode(), _signed_header(payload))

        assert event.type == "checkout.session.completed"
        assert event.visitor_id == "visitor-123"
        assert event.email == "ana@example.com"
        assert event.plan == "lifetime"
        assert event.session_id == "cs_test_1"

    def test_rejects_a_wrong_signature(self, provider):
        payload = json.dumps(_checkout_event())
        header = _signed_header(payload, secret="whsec_other_secret")

        with pytest.raises(StripeError):
            provider.parse_webhook(payload.encode(), header)

    def test_rejects_a_missing_signature(self, provider):
        payload = json.dumps(_checkout_event())

        with pytest.raises(StripeError):
            provider.parse_webhook(payload.encode(), None)

    def test_requires_a_configured_webhook_secret(self):
        provider = StripeBillingProvider(secret_key="sk_test_dummy")

        with pytest.raises(StripeError):
            provider.parse_webhook(b"{}", "signature")

    def test_ignores_unrelated_events(self, provider):
        payload = json.dumps({"id": "evt_2", "type": "customer.created", "data": {"object": {}}})

        event = provider.parse_webhook(payload.encode(), _signed_header(payload))

        assert event.type == "customer.created"


class TestStripeWebhookEndpoint:
    """The endpoint that grants the entitlement when Stripe confirms a payment."""

    @pytest.fixture
    def client(self, tmp_path: Path) -> TestClient:
        """Return a client whose application uses the Stripe provider."""
        settings = Settings(
            data_dir=tmp_path / "data",
            app_url="http://testserver",
            stripe_secret_key="sk_test_dummy",
            stripe_webhook_secret=WEBHOOK_SECRET,
            mock_billing_enabled=False,
        )
        with TestClient(create_app(settings)) as client:
            yield client

    def test_grants_the_entitlement_after_a_payment(self, client):
        payload = json.dumps(_checkout_event(visitor_id="buyer-1"))

        response = client.post(
            "/api/billing/webhook",
            content=payload.encode(),
            headers={
                "stripe-signature": _signed_header(payload),
                "content-type": "application/json",
            },
        )

        assert response.status_code == 200
        entitlement = client.app.state.store.get_entitlement("buyer-1")
        assert entitlement.is_paid
        assert entitlement.email == "ana@example.com"

    def test_rejects_a_request_without_a_valid_signature(self, client):
        payload = json.dumps(_checkout_event())

        response = client.post(
            "/api/billing/webhook",
            content=payload.encode(),
            headers={"stripe-signature": "t=1,v1=invalid"},
        )

        assert response.status_code == 400


class TestCheckoutSession:
    """Building the checkout request."""

    def test_requires_a_price_for_the_plan(self, provider):
        from webapp.billing.base import CheckoutRequest

        provider.price_lifetime = ""
        request = CheckoutRequest(
            visitor_id="visitor",
            email="ana@example.com",
            plan="lifetime",
            success_url="http://test/success",
            cancel_url="http://test/cancel",
        )

        with pytest.raises(StripeError):
            provider.create_checkout_session(request)
