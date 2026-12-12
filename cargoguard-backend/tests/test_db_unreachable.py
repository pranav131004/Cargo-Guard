"""
Behaviour when the database (Supabase) cannot be reached, e.g. no internet:

- the API still starts (no crash at import time);
- API calls answer 503 with a plain-language reason the browser can read
  (CORS headers present), instead of a 500 that shows as "cannot reach server";
- GET /health reports the database status;
- the frontend on this computer works from any port or from 127.0.0.1;
- the database connection attempt is time-limited.
"""
import importlib
import sys

import psycopg2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core import db_errors
from app.core.config import settings


def _op_error(message):
    return OperationalError("SELECT 1", {}, psycopg2.OperationalError(message))


DNS = 'could not translate host name "aws-0-ap-southeast-1.pooler.supabase.com" to address: No such host is known.'
FULL = "FATAL:  (EMAXCONNSESSION) max clients reached in session mode - max clients are limited to pool_size: 15"


@pytest.fixture
def offline_app(monkeypatch):
    """Import app.main while every database connection fails like a lost internet link."""
    import app.database as database

    def no_network(*a, **k):
        raise _op_error(DNS)

    monkeypatch.setattr(database.Base.metadata, "create_all", no_network)
    sys.modules.pop("app.main", None)
    main = importlib.import_module("app.main")
    monkeypatch.setattr(main.engine, "connect", no_network)
    yield main
    sys.modules.pop("app.main", None)


def test_api_starts_without_database(offline_app, capsys):
    client = TestClient(offline_app.app)
    assert client.get("/").json()["status"] == "ok"


def test_health_reports_unreachable_database(offline_app):
    r = TestClient(offline_app.app).get("/health")
    assert r.status_code == 503
    body = r.json()
    assert body["api"] == "ok" and body["database"] == "unreachable"
    assert "internet" in body["detail"]
    assert "pooler.supabase.com" not in body["detail"]


def test_connection_error_handler_returns_503_json(offline_app):
    app = offline_app.app

    @app.get("/_test_db_down")
    def down():
        raise _op_error(FULL)

    r = TestClient(app).get("/_test_db_down", headers={"Origin": "http://localhost:5174"})
    assert r.status_code == 503
    assert "connection limit" in r.json()["detail"]
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5174"


def test_other_database_errors_are_not_hidden(offline_app):
    app = offline_app.app

    @app.get("/_test_db_bug")
    def bug():
        raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    r = TestClient(app, raise_server_exceptions=False).get("/_test_db_bug")
    assert r.status_code == 500


@pytest.mark.parametrize("origin,allowed", [
    ("http://localhost:5173", True),
    ("http://localhost:5174", True),
    ("http://127.0.0.1:5173", True),
    ("http://evil.example.com", False),
    ("http://localhost.evil.com", False),
])
def test_cors_allows_this_computer_only(offline_app, origin, allowed):
    r = TestClient(offline_app.app).options(
        "/", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
    assert (r.headers.get("access-control-allow-origin") == origin) is allowed


@pytest.mark.parametrize("message,words", [
    (DNS, "internet"),
    (FULL, "connection limit"),
    ("connection to server timed out", "timed out"),
    ("FATAL: password authentication failed for user postgres", "DATABASE_URL"),
    ("server closed the connection unexpectedly", "refused or dropped"),
    ("something else", "Database unavailable"),
])
def test_reasons_are_plain_and_hide_connection_details(message, words):
    text = db_errors.describe(_op_error(message))
    assert words in text
    assert "postgres" not in text and "supabase.com" not in text


def test_connect_timeout_is_passed_to_the_driver(monkeypatch):
    from app.database import engine
    seen = {}

    def fake_connect(*a, **k):
        seen.update(k)
        raise psycopg2.OperationalError("no network in tests")

    monkeypatch.setattr(psycopg2, "connect", fake_connect)
    with pytest.raises(OperationalError):
        engine.connect()
    assert seen.get("connect_timeout") == settings.db_connect_timeout_seconds == 10
