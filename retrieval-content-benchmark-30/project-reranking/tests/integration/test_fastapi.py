"""FastAPI integration tests."""

import asyncio
import logging
from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from src.application.dto.crawl_job import CrawlJob
from src.bootstrap import create_app
from src.core.config import AppSettings
from src.main import app as configured_app


def test_root_reports_running_service() -> None:
    app = create_app(AppSettings(app={"name": "test-service", "env": "test"}))

    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert response.json() == {
        "service": "test-service",
        "status": "running",
        "environment": "test",
    }


def test_liveness_endpoint_reports_ok() -> None:
    app = create_app(AppSettings())

    response = TestClient(app).get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_vbpl_crawl_api_defaults_to_vietnam_today(monkeypatch) -> None:
    class FakeJobStore:
        def __init__(self) -> None:
            self.job = CrawlJob(
                id=uuid4(),
                source_id="vbpl",
                crawl_date=date(2026, 11, 9),
                status="PENDING",
                result={},
                error_message=None,
                attempts=0,
                max_attempts=3,
                created_at=datetime.now(UTC),
                started_at=None,
                completed_at=None,
                updated_at=datetime.now(UTC),
            )

        async def create(self, source_id: str, crawl_date: date) -> CrawlJob:
            assert source_id == "vbpl"
            assert crawl_date == self.job.crawl_date
            return self.job

        async def get(self, job_id: UUID) -> CrawlJob | None:
            return self.job if job_id == self.job.id else None

    monkeypatch.setattr(
        "src.application.services.vbpl_crawl_service.current_vietnam_date",
        lambda: date(2026, 11, 9),
    )
    app = create_app(AppSettings())
    app.state.crawl_job_store = FakeJobStore()

    with TestClient(app) as client:
        created = client.post("/ingestion/vbpl/crawl")
        fetched = client.get(f"/ingestion/vbpl/jobs/{created.json()['id']}")

    assert created.status_code == 202
    assert created.json()["status"] == "PENDING"
    assert created.json()["crawl_date"] == "2026-11-09"
    assert fetched.status_code == 200
    assert fetched.json()["id"] == created.json()["id"]


def test_vbpl_crawl_api_requires_database_configuration() -> None:
    app = create_app(AppSettings())

    response = TestClient(app).post("/ingestion/vbpl/crawl", json={})

    assert response.status_code == 503


def test_request_context_is_logged_and_echoed(caplog) -> None:
    app = create_app(AppSettings())

    with caplog.at_level(logging.INFO, logger="tillegal.observability"):
        response = TestClient(app).get("/health/live", headers={"X-Request-ID": "backend-request-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "backend-request-123"
    events = [
        record.event_data
        for record in caplog.records
        if record.name == "tillegal.observability"
    ]
    assert [event["event"] for event in events] == ["request_started", "request_completed"]
    assert all(event["request_id"] == "backend-request-123" for event in events)
    assert events[-1]["route"] == "/health/live"


def test_invalid_request_id_is_replaced_with_generated_id() -> None:
    app = create_app(AppSettings())

    response = TestClient(app).get("/health/live", headers={"X-Request-ID": "bad id"})

    assert response.status_code == 200
    generated_id = response.headers["X-Request-ID"]
    assert generated_id != "bad id"
    assert len(generated_id) == 36


def test_unhandled_request_logs_error_category_without_exception_message(caplog) -> None:
    app = create_app(AppSettings())

    @app.get("/failure")
    def fail() -> None:
        raise RuntimeError("sensitive exception details")

    with caplog.at_level(logging.ERROR, logger="tillegal.observability"):
        response = TestClient(app, raise_server_exceptions=False).get(
            "/failure",
            headers={"X-Request-ID": "failed-request-1"},
        )

    assert response.status_code == 500
    event = next(
        record.event_data
        for record in caplog.records
        if record.name == "tillegal.observability" and record.event_data["event"] == "request_failed"
    )
    assert event["request_id"] == "failed-request-1"
    assert event["error_category"] == "RuntimeError"
    assert "sensitive exception details" not in str(event)


def test_app_initializes_supabase_client_when_configured(monkeypatch) -> None:
    expected_client = object()
    monkeypatch.setattr("src.bootstrap.create_supabase_client", lambda settings: expected_client)
    settings = AppSettings(
        supabase={
            "url": "https://example.supabase.co",
            "anon_key": "public-key",
        }
    )

    app = create_app(settings)

    assert app.state.supabase_client is expected_client


def test_app_runs_without_supabase_configuration() -> None:
    app = create_app(AppSettings())

    assert app.state.supabase_client is None


def test_app_runs_supabase_migrations_on_startup_when_enabled(monkeypatch) -> None:
    migration_calls: list[str] = []

    async def wait_for_shutdown(self, owner: str) -> None:
        await asyncio.Event().wait()

    async def fake_run_migrations(database_url) -> None:
        migration_calls.append(database_url.get_secret_value())

    monkeypatch.setattr("src.bootstrap.run_supabase_migrations", fake_run_migrations)
    monkeypatch.setattr("src.bootstrap.VbplCrawlWorker.run_forever", wait_for_shutdown)
    app = create_app(
        AppSettings(
            supabase={
                "auto_migrate": True,
                "database_url": "postgresql://user:password@db.example.supabase.co:5432/postgres",
            }
        )
    )

    with TestClient(app):
        pass

    assert migration_calls == ["postgresql://user:password@db.example.supabase.co:5432/postgres"]


def test_app_opens_and_closes_langgraph_checkpointer_when_enabled(monkeypatch) -> None:
    expected_saver = object()
    lifecycle_calls: list[str] = []

    class FakeCheckpointer:
        def __init__(self, database_url) -> None:
            assert database_url.get_secret_value() == "******db.example.supabase.co:5432/postgres"

        async def open(self):
            lifecycle_calls.append("open")
            return expected_saver

        async def close(self) -> None:
            lifecycle_calls.append("close")

    async def wait_for_shutdown(self, owner: str) -> None:
        await asyncio.Event().wait()

    monkeypatch.setattr("src.bootstrap.PostgresCheckpointer", FakeCheckpointer)
    monkeypatch.setattr("src.bootstrap.VbplCrawlWorker.run_forever", wait_for_shutdown)
    app = create_app(
        AppSettings(
            supabase={"database_url": "******db.example.supabase.co:5432/postgres"},
            langgraph={"checkpointer_enabled": True},
        )
    )

    with TestClient(app):
        assert app.state.langgraph_checkpointer is expected_saver

    assert lifecycle_calls == ["open", "close"]


def test_asgi_entry_point_loads_project_configuration() -> None:
    assert configured_app.title == "tillegal-ai"
