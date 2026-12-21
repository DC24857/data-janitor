"""Runtime settings for the web application.

Every value can be overridden with an environment variable prefixed with ``DJ_``,
for example ``DJ_STRIPE_SECRET_KEY`` or ``DJ_FREE_DOWNLOADS_PER_MONTH``.
"""

from __future__ import annotations

from functools import lru_cache
from ipaddress import ip_address, ip_network
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


PRIVATE_NETWORKS = (
    ip_network("10.0.0.0/8"),
    ip_network("172.16.0.0/12"),
    ip_network("192.168.0.0/16"),
)


def _is_private_address(host: str) -> bool:
    """Return True when a host is an address of a private network.

    The reserved documentation ranges are not private: they are reachable
    addresses as far as the deployment is concerned.
    """
    try:
        address = ip_address(host)
    except ValueError:
        return False
    if address.is_loopback or address.is_link_local:
        return True
    return any(address in network for network in PRIVATE_NETWORKS)


class Settings(BaseSettings):
    """Configuration for the data-janitor web app."""

    model_config = SettingsConfigDict(
        env_prefix="DJ_",
        env_file=(".env",),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Data Janitor"
    app_url: str = "http://localhost:8000"

    data_dir: Path = REPO_ROOT / ".data"
    max_upload_mb: int = 25
    preview_rows: int = 50
    max_flagged_cells: int = 2000
    artifact_ttl_hours: int = 24

    free_downloads_per_month: int = 3
    paid_formats: tuple[str, ...] = ("csv", "parquet", "report", "bundle")
    free_formats: tuple[str, ...] = ("csv",)

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_lifetime: str = ""
    stripe_price_monthly: str = ""
    mock_billing_enabled: bool = True

    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    cookie_secure: bool = False
    cookie_name: str = "dj_visitor"

    @field_validator("data_dir", mode="before")
    @classmethod
    def _expand_data_dir(cls, value: Path | str) -> Path:
        """Expand a user supplied data directory into an absolute path."""
        path = Path(value).expanduser()
        return path if path.is_absolute() else (REPO_ROOT / path)

    @field_validator("cors_origins", "paid_formats", "free_formats", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Accept comma separated lists for tuple valued settings."""
        if isinstance(value, str):
            return tuple(item.strip() for item in value.split(",") if item.strip())
        return value

    @property
    def stripe_configured(self) -> bool:
        """Return True when a real Stripe secret key is available."""
        return bool(self.stripe_secret_key)

    @property
    def is_local(self) -> bool:
        """Return True when the application is not reachable from the internet.

        A public deployment must never run with the mock billing provider,
        because it hands out paid plans without charging. A host counts as
        local when it is a loopback address, a single label name such as
        ``localhost`` or ``testserver``, or a private network address.
        """
        host = (urlsplit(self.app_url).hostname or "").strip()
        if not host:
            return True
        if host in {"localhost", "127.0.0.1", "::1"}:
            return True
        if "." not in host:
            return True
        return _is_private_address(host)

    @property
    def uploads_dir(self) -> Path:
        """Directory that holds the uploaded source files."""
        return self.data_dir / "uploads"

    @property
    def artifacts_dir(self) -> Path:
        """Directory that holds the generated clean files."""
        return self.data_dir / "artifacts"

    @property
    def database_path(self) -> Path:
        """Path of the SQLite database holding entitlements and usage."""
        return self.data_dir / "data-janitor.db"

    def ensure_directories(self) -> None:
        """Create the directories the application writes to."""
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
