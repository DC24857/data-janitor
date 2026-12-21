"""Tests for the data-janitor web application."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from webapp.main import create_app
from webapp.settings import Settings
from webapp.storage import EntitlementStore

DIRTY_ROWS = [
    ["id", "name", "email", "hire_date", "notes"],
    ["1", "Ana Pérez", "ana@example.com", "2020-01-15", "buena"],
    ["2", "  Luis Gómez  ", "luis@example.com", "15/03/2021", ""],
    ["2", "  Luis Gómez  ", "luis@example.com", "15/03/2021", ""],
    ["3", "Marta Ruiz", "", "2021-07-10", "ok"],
]


@pytest.fixture
def dirty_csv() -> bytes:
    """Return a small CSV with nulls, duplicates, whitespace and mixed dates."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerows(DIRTY_ROWS)
    return buffer.getvalue().encode("utf-8")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Return settings that keep every artifact inside the test directory."""
    return Settings(
        data_dir=tmp_path / "data",
        app_url="http://testserver",
        mock_billing_enabled=True,
        stripe_secret_key="",
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    """Return a test client bound to an application using test settings."""
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def _upload(client: TestClient, content: bytes, name: str = "dirty.csv") -> dict:
    """Upload a file and return the analysis response."""
    response = client.post("/api/analyze", files={"file": (name, content, "text/csv")})
    assert response.status_code == 200, response.text
    return response.json()


class TestAnalysis:
    """The upload and analysis endpoint."""

    def test_detects_nulls_duplicates_whitespace_and_dates(self, client, dirty_csv):
        analysis = _upload(client, dirty_csv)["analysis"]

        codes = {issue["code"] for issue in analysis["issues"]}
        assert "nulls" in codes
        assert "duplicates" in codes
        assert "whitespace" in codes
        assert "mixed_dates" in codes

    def test_reports_shape_and_preview(self, client, dirty_csv):
        analysis = _upload(client, dirty_csv)["analysis"]

        assert analysis["row_count"] == 4
        assert analysis["column_count"] == 5
        assert analysis["preview"]["columns"][0] == "id"
        assert len(analysis["preview"]["rows"]) == 4

    def test_flags_the_cells_with_problems(self, client, dirty_csv):
        analysis = _upload(client, dirty_csv)["analysis"]

        flagged = {
            (cell["row"], cell["column"])
            for issue in analysis["issues"]
            for cell in issue["cells"]
        }
        assert (2, "name") in flagged
        assert (3, "email") in flagged

    def test_rejects_unsupported_formats(self, client):
        response = client.post(
            "/api/analyze", files={"file": ("notes.txt", b"hello", "text/plain")}
        )

        assert response.status_code == 415

    def test_rejects_empty_files(self, client):
        response = client.post("/api/analyze", files={"file": ("empty.csv", b"", "text/csv")})

        assert response.status_code == 400

    def test_sets_a_visitor_cookie(self, client, dirty_csv):
        response = client.post(
            "/api/analyze", files={"file": ("dirty.csv", dirty_csv, "text/csv")}
        )

        assert "dj_visitor" in response.cookies


class TestCleaning:
    """The cleaning endpoint and its summary."""

    def test_cleans_and_reports_the_summary(self, client, dirty_csv):
        job = _upload(client, dirty_csv)

        response = client.post(
            f"/api/jobs/{job['job_id']}/clean",
            json={"options": {"null_strategy": "fill", "trim_whitespace": True}},
        )

        assert response.status_code == 200
        summary = response.json()["summary"]
        assert summary["rows_before"] == 4
        assert summary["duplicates_removed"] == 1
        assert summary["whitespace_fixed"] == 2

    def test_removes_the_whitespace_from_the_cleaned_preview(self, client, dirty_csv):
        job = _upload(client, dirty_csv)

        response = client.post(
            f"/api/jobs/{job['job_id']}/clean",
            json={"options": {"trim_whitespace": True, "empty_as_null": True}},
        )

        preview = response.json()["preview"]
        names = [row[1] for row in preview["rows"]]
        assert "Luis Gómez" in names

    def test_rejects_a_job_from_another_visitor(self, client, dirty_csv):
        job = _upload(client, dirty_csv)

        other = TestClient(client.app)
        response = other.post(f"/api/jobs/{job['job_id']}/clean", json={"options": {}})

        assert response.status_code == 403

    def test_returns_404_for_an_unknown_job(self, client):
        response = client.post("/api/jobs/does-not-exist/clean", json={"options": {}})

        assert response.status_code == 404


class TestNullHandling:
    """How the empty values of a file are resolved."""

    def test_fills_the_empty_values_by_default(self, client, dirty_csv):
        job = _upload(client, dirty_csv)

        response = client.post(f"/api/jobs/{job['job_id']}/clean", json={})

        assert response.status_code == 200
        summary = response.json()["summary"]
        assert summary["nulls_removed"] > 0
        assert summary["nulls_remaining"] == 0
        # Only the duplicated row goes away: the empty values are filled.
        assert summary["rows_after"] == summary["rows_before"] - summary["duplicates_removed"]

    def test_the_cleaned_file_has_no_empty_values(self, client, dirty_csv):
        job = _upload(client, dirty_csv)

        response = client.post(f"/api/jobs/{job['job_id']}/clean", json={})
        preview = response.json()["preview"]

        empty = [
            (row_index, column)
            for row_index, row in enumerate(preview["rows"])
            for column, value in zip(preview["columns"], row, strict=True)
            if value is None or (isinstance(value, str) and not value.strip())
        ]
        assert empty == []

    def test_dropping_removes_the_rows_with_empty_values(self, client, dirty_csv):
        job = _upload(client, dirty_csv)

        response = client.post(
            f"/api/jobs/{job['job_id']}/clean",
            json={"options": {"null_strategy": "drop"}},
        )

        summary = response.json()["summary"]
        assert summary["rows_removed"] > 0
        assert summary["rows_after"] == summary["rows_before"] - summary["rows_removed"]

    def test_reports_the_values_that_could_not_be_filled(self, client):
        """A date that cannot be read is never invented, and it is reported."""
        content = b"name,when\nAna,2020-01-15\nLuis,not-a-date\nMarta,2021-07-10\n"
        job = _upload(client, content, name="dates.csv")

        response = client.post(f"/api/jobs/{job['job_id']}/clean", json={})

        summary = response.json()["summary"]
        assert summary["nulls_remaining"] == 1

    def test_uses_the_value_the_user_types(self, client, dirty_csv):
        job = _upload(client, dirty_csv)

        response = client.post(
            f"/api/jobs/{job['job_id']}/clean",
            json={"options": {"null_strategy": "fill", "fill_value": "Desconocido"}},
        )

        preview = response.json()["preview"]
        values = {value for row in preview["rows"] for value in row}
        assert "Desconocido" in values


class TestDetection:
    """The problems that the analysis reports."""

    def test_flags_the_cells_of_a_mixed_date_column(self, client, dirty_csv):
        analysis = _upload(client, dirty_csv)["analysis"]

        issue = next(i for i in analysis["issues"] if i["code"] == "mixed_dates")
        assert issue["cells"]
        assert all(cell["column"] == "hire_date" for cell in issue["cells"])

    def test_reports_the_values_that_do_not_fit_the_column_type(self, client):
        content = b"name,amount\nAna,100\nLuis,abc\nMarta,250.5\nPaco,300\n"
        analysis = _upload(client, content, name="amounts.csv")["analysis"]

        issue = next(i for i in analysis["issues"] if i["code"] == "type_mismatch")
        assert issue["column"] == "amount"
        assert issue["count"] == 1
        assert issue["examples"] == ["abc"]
        assert issue["cells"]


class TestPaywall:
    """The rules that block downloads behind the payment wall."""
    def test_free_visitor_can_download_csv(self, client, dirty_csv):
        job = _upload(client, dirty_csv)
        client.post(f"/api/jobs/{job['job_id']}/clean", json={"options": {}})

        response = client.get(
            f"/api/jobs/{job['job_id']}/download", params={"fmt": "csv"}
        )

        assert response.status_code == 200
        assert "text/csv" in response.headers["content-type"]

    def test_free_visitor_cannot_download_parquet(self, client, dirty_csv):
        job = _upload(client, dirty_csv)
        client.post(f"/api/jobs/{job['job_id']}/clean", json={"options": {}})

        response = client.get(
            f"/api/jobs/{job['job_id']}/download", params={"fmt": "parquet"}
        )

        assert response.status_code == 402
        assert "exclusivo del plan de pago" in response.json()["detail"]

    def test_free_visitor_runs_out_of_downloads(self, client, dirty_csv):
        job = _upload(client, dirty_csv)
        client.post(f"/api/jobs/{job['job_id']}/clean", json={"options": {}})

        for _ in range(3):
            response = client.get(
                f"/api/jobs/{job['job_id']}/download", params={"fmt": "csv"}
            )
            assert response.status_code == 200

        blocked = client.get(
            f"/api/jobs/{job['job_id']}/download", params={"fmt": "csv"}
        )

        assert blocked.status_code == 402
        assert "descargas gratuitas" in blocked.json()["detail"]

    def test_paid_visitor_can_download_every_format(self, client, dirty_csv, settings):
        job = _upload(client, dirty_csv)
        client.post(f"/api/jobs/{job['job_id']}/clean", json={"options": {}})

        client.get(
            "/api/billing/mock/checkout",
            params={
                "session_id": "mock_session",
                "plan": "lifetime",
                "visitor_id": client.cookies.get("dj_visitor"),
                "email": "ana@example.com",
            },
            follow_redirects=False,
        )

        for fmt in ("csv", "parquet", "report", "bundle"):
            response = client.get(
                f"/api/jobs/{job['job_id']}/download", params={"fmt": fmt}
            )
            assert response.status_code == 200, f"{fmt}: {response.text}"

    def test_status_reports_the_remaining_downloads(self, client):
        response = client.get("/api/billing/status")

        assert response.status_code == 200
        body = response.json()
        assert body["plan"] == "free"
        assert body["downloads_limit"] == 3
        assert body["downloads_remaining"] == 3
        assert body["formats"] == ["csv"]

    def test_the_mock_checkout_does_not_exist_with_a_real_provider(self, tmp_path):
        """The endpoint that grants a plan for free must not survive in production."""
        settings = Settings(
            data_dir=tmp_path / "data",
            app_url="http://testserver",
            mock_billing_enabled=True,
            stripe_secret_key="sk_test_dummy",
        )
        with TestClient(create_app(settings)) as client:
            response = client.get(
                "/api/billing/mock/checkout",
                params={
                    "session_id": "forged_session",
                    "plan": "lifetime",
                    "visitor_id": "attacker",
                    "email": "attacker@example.com",
                },
                follow_redirects=False,
            )

            assert response.status_code == 404
            store: EntitlementStore = client.app.state.store
            assert store.get_entitlement("attacker").is_paid is False


def test_a_public_deployment_cannot_start_with_the_mock_provider(tmp_path):
    """Without Stripe keys a public deployment must refuse to start."""
    settings = Settings(
        data_dir=tmp_path / "data",
        app_url="https://datajanitor.example.com",
        mock_billing_enabled=True,
        stripe_secret_key="",
    )

    with pytest.raises(RuntimeError, match="proveedor de pruebas"):
        create_app(settings)


class TestCheckout:
    """The checkout flow and the claim of a purchase."""

    def test_creates_a_checkout_session(self, client):
        response = client.post(
            "/api/billing/checkout", json={"email": "ana@example.com", "plan": "lifetime"}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["provider"] == "mock"
        assert body["url"].startswith("http://testserver/api/billing/mock/checkout")

    def test_rejects_an_invalid_email(self, client):
        response = client.post("/api/billing/checkout", json={"email": "not-an-email"})

        assert response.status_code == 422

    def test_claim_links_a_purchase_to_the_browser(self, client, settings):
        store: EntitlementStore = client.app.state.store
        store.grant("other-visitor", email="ana@example.com", plan="lifetime")

        response = client.post("/api/billing/claim", json={"email": "ana@example.com"})

        assert response.status_code == 200
        assert client.get("/api/billing/status").json()["is_paid"] is True

    def test_claim_reports_an_unknown_email(self, client):
        response = client.post("/api/billing/claim", json={"email": "nadie@example.com"})

        assert response.status_code == 404


class TestStorage:
    """The entitlement store."""

    def test_records_downloads_per_period(self, tmp_path):
        store = EntitlementStore(tmp_path / "entitlements.db")

        assert store.count_downloads("visitor", "2026-01") == 0
        store.record_download("visitor", "2026-01")
        store.record_download("visitor", "2026-01")

        assert store.count_downloads("visitor", "2026-01") == 2
        assert store.count_downloads("visitor", "2026-02") == 0

    def test_keeps_the_email_when_a_grant_has_none(self, tmp_path):
        store = EntitlementStore(tmp_path / "entitlements.db")
        store.grant("visitor", email="ana@example.com", plan="lifetime")

        store.grant("visitor", email=None, plan="lifetime")

        assert store.get_entitlement("visitor").email == "ana@example.com"

    def test_finds_an_entitlement_by_email(self, tmp_path):
        store = EntitlementStore(tmp_path / "entitlements.db")
        store.grant("visitor", email="ana@example.com", plan="monthly")

        found = store.find_by_email("ana@example.com")

        assert found is not None
        assert found.plan == "monthly"
