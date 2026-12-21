"""Contracts shared by every billing provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

LIFETIME_PLAN = "lifetime"
MONTHLY_PLAN = "monthly"
VALID_PLANS = (LIFETIME_PLAN, MONTHLY_PLAN)


@dataclass(frozen=True)
class CheckoutRequest:
    """Everything a provider needs to open a checkout session."""

    visitor_id: str
    email: str
    plan: str
    success_url: str
    cancel_url: str


@dataclass(frozen=True)
class CheckoutSession:
    """The checkout session a provider created."""

    session_id: str
    url: str


@dataclass(frozen=True)
class CheckoutOutcome:
    """The result of verifying a checkout session."""

    paid: bool
    plan: str
    email: str | None = None
    visitor_id: str | None = None
    stripe_session_id: str | None = None
    stripe_customer_id: str | None = None
    expires_at: str | None = None


@dataclass(frozen=True)
class WebhookEvent:
    """A normalised payment event coming from a provider."""

    type: str
    session_id: str | None = None
    visitor_id: str | None = None
    email: str | None = None
    plan: str | None = None
    customer_id: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class BillingProvider(Protocol):
    """The interface the API layer talks to."""

    name: str

    def create_checkout_session(self, request: CheckoutRequest) -> CheckoutSession:
        """Open a hosted checkout page for the request."""
        ...

    def confirm_session(self, session_id: str) -> CheckoutOutcome:
        """Verify that a checkout session was paid and describe the purchase."""
        ...

    def parse_webhook(self, payload: bytes, signature: str | None) -> WebhookEvent:
        """Validate and normalise a provider webhook."""
        ...
