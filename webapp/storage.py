"""SQLite persistence for entitlements and download usage.

The store keeps two things: which visitors own a paid entitlement, and how many
downloads a free visitor has spent in the current billing period.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

FREE_PLAN = "free"
PAID_PLANS = ("lifetime", "monthly")
SCHEMA = """
CREATE TABLE IF NOT EXISTS entitlements (
    visitor_id TEXT PRIMARY KEY,
    email TEXT,
    plan TEXT NOT NULL DEFAULT 'free',
    status TEXT NOT NULL DEFAULT 'active',
    stripe_session_id TEXT,
    stripe_customer_id TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_entitlements_email ON entitlements (email);

CREATE TABLE IF NOT EXISTS download_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    visitor_id TEXT NOT NULL,
    period TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_downloads_visitor_period
    ON download_events (visitor_id, period);
"""


@dataclass(frozen=True)
class Entitlement:
    """The plan a visitor currently owns."""

    visitor_id: str
    plan: str
    status: str
    email: str | None
    stripe_session_id: str | None
    stripe_customer_id: str | None
    created_at: str
    expires_at: str | None

    @property
    def is_paid(self) -> bool:
        """Return True when the visitor holds an active paid plan."""
        return self.plan in PAID_PLANS and self.status == "active"

    @property
    def is_expired(self) -> bool:
        """Return True when the plan carries an expiry date in the past."""
        if not self.expires_at:
            return False
        expires_at = datetime.fromisoformat(self.expires_at)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        return expires_at < datetime.now(UTC)


class EntitlementStore:
    """Read and write access to entitlements and download counters."""

    def __init__(self, database_path: Path) -> None:
        """Create the database file and apply the schema when needed."""
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        """Open a connection with row access by name."""
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    @staticmethod
    def _row_to_entitlement(row: sqlite3.Row) -> Entitlement:
        """Convert a database row into an :class:`Entitlement`."""
        return Entitlement(
            visitor_id=row["visitor_id"],
            plan=row["plan"],
            status=row["status"],
            email=row["email"],
            stripe_session_id=row["stripe_session_id"],
            stripe_customer_id=row["stripe_customer_id"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
        )

    def get_entitlement(self, visitor_id: str) -> Entitlement:
        """Return the entitlement of a visitor, defaulting to the free plan."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM entitlements WHERE visitor_id = ?", (visitor_id,)
            ).fetchone()
        if row is None:
            return Entitlement(
                visitor_id=visitor_id,
                plan=FREE_PLAN,
                status="active",
                email=None,
                stripe_session_id=None,
                stripe_customer_id=None,
                created_at=datetime.now(UTC).isoformat(),
                expires_at=None,
            )
        return self._row_to_entitlement(row)

    def find_by_email(self, email: str) -> Entitlement | None:
        """Return the most recent paid entitlement registered for an email."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM entitlements WHERE email = ? AND plan != ? "
                "ORDER BY created_at DESC LIMIT 1",
                (email, FREE_PLAN),
            ).fetchone()
        return self._row_to_entitlement(row) if row else None

    def find_by_session(self, stripe_session_id: str) -> Entitlement | None:
        """Return the entitlement created for a Stripe checkout session."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM entitlements WHERE stripe_session_id = ? LIMIT 1",
                (stripe_session_id,),
            ).fetchone()
        return self._row_to_entitlement(row) if row else None

    def grant(
        self,
        visitor_id: str,
        *,
        email: str | None = None,
        plan: str = "lifetime",
        stripe_session_id: str | None = None,
        stripe_customer_id: str | None = None,
        expires_at: str | None = None,
    ) -> Entitlement:
        """Grant a paid plan to a visitor, replacing any previous plan."""
        created_at = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO entitlements "
                "(visitor_id, email, plan, status, stripe_session_id, stripe_customer_id, "
                " created_at, expires_at) "
                "VALUES (?, ?, ?, 'active', ?, ?, ?, ?) "
                "ON CONFLICT(visitor_id) DO UPDATE SET "
                "email = COALESCE(excluded.email, entitlements.email), "
                "plan = excluded.plan, status = 'active', "
                "stripe_session_id = excluded.stripe_session_id, "
                "stripe_customer_id = excluded.stripe_customer_id, "
                "created_at = excluded.created_at, expires_at = excluded.expires_at",
                (
                    visitor_id,
                    email,
                    plan,
                    stripe_session_id,
                    stripe_customer_id,
                    created_at,
                    expires_at,
                ),
            )
        return self.get_entitlement(visitor_id)

    def set_status(self, plan: str, status: str) -> None:
        """Set the status of every entitlement on a given plan."""
        with self._connect() as connection:
            connection.execute(
                "UPDATE entitlements SET status = ? WHERE plan = ?", (status, plan)
            )

    def record_download(self, visitor_id: str, period: str) -> int:
        """Record a download and return the number of downloads in the period."""
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO download_events (visitor_id, period, created_at) VALUES (?, ?, ?)",
                (visitor_id, period, datetime.now(UTC).isoformat()),
            )
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM download_events "
                "WHERE visitor_id = ? AND period = ?",
                (visitor_id, period),
            ).fetchone()
        return int(row["total"])

    def count_downloads(self, visitor_id: str, period: str) -> int:
        """Return how many downloads a visitor spent in the period."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM download_events "
                "WHERE visitor_id = ? AND period = ?",
                (visitor_id, period),
            ).fetchone()
        return int(row["total"])


def current_period() -> str:
    """Return the current billing period as ``YYYY-MM`` in UTC."""
    return datetime.now(UTC).strftime("%Y-%m")
