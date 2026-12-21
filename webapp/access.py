"""Paywall rules: what a visitor may download and how much of it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .settings import Settings
    from .storage import Entitlement, current_period


@dataclass(frozen=True)
class DownloadDecision:
    """The outcome of checking a download against the paywall rules."""

    allowed: bool
    reason: str | None = None
    downloads_used: int = 0
    downloads_limit: int | None = None
    downloads_remaining: int | None = None
    formats: tuple[str, ...] = ("csv",)

    @property
    def requires_payment(self) -> bool:
        """Return True when the download is blocked by the paywall."""
        return not self.allowed


def allowed_formats(entitlement: Entitlement, settings: Settings) -> tuple[str, ...]:
    """Return the download formats the visitor is entitled to."""
    if entitlement.is_paid and not entitlement.is_expired:
        return settings.paid_formats
    return settings.free_formats


def check_download(
    entitlement: Entitlement,
    downloads_used: int,
    fmt: str,
    settings: Settings,
) -> DownloadDecision:
    """Decide whether a visitor may download a file in a given format."""
    formats = allowed_formats(entitlement, settings)
    is_paid = entitlement.is_paid and not entitlement.is_expired
    limit = None if is_paid else settings.free_downloads_per_month
    remaining = None if limit is None else max(limit - downloads_used, 0)

    if fmt not in formats:
        return DownloadDecision(
            allowed=False,
            reason="Este formato es exclusivo del plan de pago.",
            downloads_used=downloads_used,
            downloads_limit=limit,
            downloads_remaining=remaining,
            formats=formats,
        )

    if limit is not None and downloads_used >= limit:
        return DownloadDecision(
            allowed=False,
            reason=(
                f"Has usado tus {limit} descargas gratuitas de este mes. "
                "Desbloquea el plan Pro para descargas ilimitadas."
            ),
            downloads_used=downloads_used,
            downloads_limit=limit,
            downloads_remaining=0,
            formats=formats,
        )

    return DownloadDecision(
        allowed=True,
        downloads_used=downloads_used,
        downloads_limit=limit,
        downloads_remaining=remaining,
        formats=formats,
    )


def usage_of(entitlement: Entitlement, count_downloads: int) -> int:
    """Return how many downloads the visitor spent in the current period."""
    if entitlement.is_paid and not entitlement.is_expired:
        return 0
    return count_downloads
