"""
Every request closes its database session and returns its connection to
the pool, also when the endpoint fails. (A session left open shows in
Supabase as "idle in transaction" and keeps one of the 15 pooler slots.)
"""
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

import app.database as database
from app.core.deps import get_current_officer
from app.database import Base, get_db
from app.routers import containers, dashboard, history, lifecycle


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kw):  # test-only: SQLite has no JSONB
    return "JSON"


class TrackedSession(Session):
    opened = 0
    closed = 0

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        TrackedSession.opened += 1

    def close(self):
        TrackedSession.closed += 1
        super().close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path}/s.db", poolclass=QueuePool,
                           pool_size=2, max_overflow=0, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "SessionLocal",
                        sessionmaker(bind=engine, class_=TrackedSession, autoflush=False))
    TrackedSession.opened = TrackedSession.closed = 0

    app = FastAPI()
    for r in (containers, dashboard, history, lifecycle):
        app.include_router(r.router)
    # the real get_db (SessionLocal + close in finally); only the login is skipped
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=None)
    yield SimpleNamespace(client=TestClient(app, raise_server_exceptions=False), engine=engine)
    engine.dispose()


def test_every_request_closes_its_session(client):
    urls = ["/dashboard/summary", "/containers?include_status=true", "/inspections/cases",
            "/history", "/containers/devices"]
    for _ in range(5):  # more requests than the pool (2) holds
        for url in urls:
            assert client.client.get(url).status_code == 200, url
    assert TrackedSession.opened == TrackedSession.closed == 5 * len(urls)
    assert client.engine.pool.checkedout() == 0


def test_session_closes_when_the_endpoint_fails(client, monkeypatch):
    def boom(db):
        db.execute(text("SELECT 1"))  # opens a transaction, then the endpoint fails
        raise RuntimeError("report failed")
    monkeypatch.setattr(dashboard, "list_cases", boom)
    for _ in range(3):
        assert client.client.get("/dashboard/summary").status_code == 500
    assert client.client.get("/shipments/00000000-0000-0000-0000-000000000000/inspection-report").status_code == 404
    assert TrackedSession.opened == TrackedSession.closed == 4
    assert client.engine.pool.checkedout() == 0


def test_get_db_closes_on_error_inside_the_request():
    with pytest.MonkeyPatch.context() as mp:
        closed = []
        fake = SimpleNamespace(close=lambda: closed.append(True))
        mp.setattr(database, "SessionLocal", lambda: fake)
        gen = get_db()
        assert next(gen) is fake
        with pytest.raises(RuntimeError):
            gen.throw(RuntimeError("endpoint failed"))
        assert closed == [True]
