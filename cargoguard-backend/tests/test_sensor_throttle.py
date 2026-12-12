"""
Load fixes for one-reading-per-second devices:

- automatic event detection runs at most once per shipment every
  SENSOR_EVENTS_MIN_INTERVAL_SECONDS, except when a reading opens or closes
  the door (processed at once); skipped readings are included in the next run;
- reports count readings in the database instead of loading every row;
- the PostgreSQL connection pool stays below the Supabase pooler limit.
"""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import Base, get_db
from app.models.models import (
    Container,
    ContainerShipment,
    DigitalTwinState,
    IoTDevice,
    SensorEvent,
    SensorReading,
    Shipment,
)
from app.routers import containers, sensors
from app.services import sensor_event_store
from app.services.inspection_report import has_readings_since, reading_counts_in_window
from app.services.sensor_events import in_window

KEY = "throttle-test-key"
G = 9.80665


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kw):  # test-only: SQLite has no JSONB
    return "JSON"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def env(monkeypatch):
    for name, value in {
        "device_api_key": KEY,
        "sensor_events_auto_process": True,
        "sensor_events_min_interval_seconds": 30.0,
        "sensor_imu_rest_vector": "0,0,1",
        "sensor_imu_static_tolerance_ms2": 1.5,
        "sensor_imu_min_magnitude_ms2": 2.0,
        "sensor_imu_min_consecutive": 3,
        "sensor_vibration_max": 2.0,
        "sensor_tilt_max": 15.0,
        "sensor_data_gap_minutes": 30.0,
    }.items():
        monkeypatch.setattr(settings, name, value)

    clock = Clock()
    monkeypatch.setattr(sensor_event_store.time, "monotonic", clock)
    monkeypatch.setattr(sensor_event_store, "_last_auto_run", {})
    monkeypatch.setattr(sensor_event_store, "_auto_running", set())

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    db = Session()

    ship = Shipment(id=uuid.uuid4(), shipment_ref="SHP-THROTTLE")
    cont = Container(id=uuid.uuid4(), container_number="CONT-T1", monitoring_mode="real")
    db.add_all([
        ship, cont,
        ContainerShipment(id=uuid.uuid4(), container_id=cont.id, shipment_id=ship.id,
                          assignment_status="active"),
        IoTDevice(id=uuid.uuid4(), device_id="ESP32-01", container_id=cont.id),
        DigitalTwinState(id=uuid.uuid4(), container_id=cont.id, cargo_layout={}),
    ])
    db.commit()

    app = FastAPI()
    app.include_router(sensors.router)
    app.include_router(containers.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=None)
    client = TestClient(app)
    t0 = datetime.now(timezone.utc) - timedelta(minutes=10)
    step = {"i": 0}

    def post(**values):
        # one reading per second, like the ESP32
        recorded_at = t0 + timedelta(seconds=step["i"])
        step["i"] += 1
        body = {"device_id": "ESP32-01", "temperature": 28.3, "humidity": 63.2,
                "ax": 0.0, "ay": 0.0, "az": G, "gx": 0.0, "gy": 0.0, "gz": 0.0,
                "door_status": "CLOSED", "gps_valid": False,
                "latitude": None, "longitude": None,
                "recorded_at": recorded_at.isoformat(), **values}
        r = client.post("/sensors/device-readings", json=body, headers={"X-Device-Key": KEY})
        assert r.status_code == 201, r.text
        return r.json()

    def events(event_type):
        with Session() as s:
            return s.query(SensorEvent).filter(SensorEvent.event_type == event_type).all()

    yield SimpleNamespace(db=db, ship=ship, post=post, events=events, clock=clock,
                          Session=Session, t0=t0)
    db.close()
    engine.dispose()


BUMP = {"az": G + 4.0}  # 4 m/s^2 over 1 g: over the 2.0 vibration limit


def test_readings_inside_the_interval_are_not_processed_one_by_one(env, monkeypatch):
    runs = []
    real = sensor_event_store.process_shipment_events
    monkeypatch.setattr(sensor_event_store, "process_shipment_events",
                        lambda db, sid, *a, **k: runs.append(sid) or real(db, sid, *a, **k))

    for _ in range(10):  # 10 readings within the same 30 s
        env.post()
    assert len(runs) == 1  # only the first one ran the detection

    env.clock.now += 30
    env.post()
    assert len(runs) == 2  # the next reading after the interval runs it again


def test_skipped_readings_are_included_in_the_next_run(env):
    env.post()  # processed, starts the interval
    for _ in range(4):
        env.post(**BUMP)  # sustained vibration, all skipped
    assert env.events("HIGH_VIBRATION") == []

    env.clock.now += 31
    env.post()  # next run reads every stored reading
    [event] = env.events("HIGH_VIBRATION")
    assert len(event.reading_ids) == 4


def test_door_opening_and_closing_are_processed_at_once(env):
    env.post()  # processed, starts the interval
    env.post()  # skipped
    env.post(door_status="OPEN")  # door change: processed although inside the interval
    [door] = env.events("DOOR_OPEN")
    assert door.ended_at is None

    env.post(door_status="OPEN")  # still open, no change: skipped
    env.post(door_status="CLOSED")  # door change: processed, the event gets its end
    [door] = env.events("DOOR_OPEN")
    assert door.ended_at is not None


def test_each_shipment_has_its_own_interval(env):
    other = uuid.uuid4()
    assert sensor_event_store._claim_auto_run(env.ship.id, force=False) is True
    assert sensor_event_store._claim_auto_run(env.ship.id, force=False) is False
    assert sensor_event_store._claim_auto_run(other, force=False) is True


def test_interval_zero_processes_every_reading(env, monkeypatch):
    monkeypatch.setattr(settings, "sensor_events_min_interval_seconds", 0.0)
    for _ in range(4):
        env.post(**BUMP)
    assert len(env.events("HIGH_VIBRATION")) == 1


def test_processing_errors_never_fail_the_reading(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("database busy")
    monkeypatch.setattr(sensor_event_store, "process_shipment_events", boom)
    env.post()  # still 201


# --- counting readings in the database -------------------------------------------

def _add_readings(env, offsets_and_sources):
    for seconds, source in offsets_and_sources:
        env.db.add(SensorReading(id=uuid.uuid4(), shipment_id=env.ship.id,
                                 recorded_at=env.t0 + timedelta(seconds=seconds),
                                 data_source=source))
    env.db.commit()


def test_window_counts_match_the_old_python_window(env):
    _add_readings(env, [(0, "real"), (10, "real"), (20, None), (30, "simulated"),
                        (40, "real"), (50, "real")])
    start, end = env.t0 + timedelta(seconds=10), env.t0 + timedelta(seconds=40)

    counts = reading_counts_in_window(env.db, env.ship.id, start, end)
    assert counts == {"real": 2, "legacy": 1, "simulated": 1}  # both ends included

    # SQLite returns naive times; PostgreSQL (timestamptz) returns UTC-aware ones
    rows = [SimpleNamespace(recorded_at=r.recorded_at.replace(tzinfo=timezone.utc))
            for r in env.db.query(SensorReading).filter(SensorReading.shipment_id == env.ship.id)]
    for s, e in [(start, end), (start, None), (None, end), (None, None)]:
        expected = len(in_window(rows, s, e))
        assert sum(reading_counts_in_window(env.db, env.ship.id, s, e).values()) == expected


def test_counts_only_this_shipment_and_empty_window(env):
    other = Shipment(id=uuid.uuid4(), shipment_ref="OTHER")
    env.db.add(other)
    env.db.add(SensorReading(id=uuid.uuid4(), shipment_id=other.id,
                             recorded_at=env.t0, data_source="real"))
    env.db.commit()
    assert reading_counts_in_window(env.db, env.ship.id, None, None) == {}
    assert has_readings_since(env.db, env.ship.id, None) is False
    assert has_readings_since(env.db, other.id, env.t0) is True
    assert has_readings_since(env.db, other.id, env.t0 + timedelta(seconds=1)) is False


# --- connection pool -------------------------------------------------------------

def test_postgres_pool_stays_below_the_supabase_limit():
    from app.database import engine
    pool = engine.pool
    assert pool.size() == settings.db_pool_size == 5
    assert pool._max_overflow == settings.db_max_overflow == 5
    assert settings.db_pool_size + settings.db_max_overflow < 15


# --- long events and overlapping runs ---------------------------------------------

def test_extending_a_long_event_is_fast_and_unchanged():
    import time as _time
    from types import SimpleNamespace as NS
    ids = [str(uuid.uuid4()) for _ in range(40000)]  # ~11 h of one-per-second readings
    row = NS(reading_ids=ids[:39990], readings=[], ended_at=None, details={},
             peak_value=None, message="", started_at=None)
    ev = {"reading_ids": ids, "readings": [], "ended_at": None, "peak_value": None,
          "details": {}, "message": "still stopped"}
    t = _time.perf_counter()
    assert sensor_event_store._extend(row, ev) is True
    assert _time.perf_counter() - t < 1.0          # was quadratic: minutes at this size
    assert row.reading_ids == ids                  # same ids, same order, no duplicates


def test_no_second_automatic_run_while_one_is_running(env):
    sid = env.ship.id
    assert sensor_event_store._claim_auto_run(sid, force=False) is True
    env.clock.now += 120                           # interval passed, but still running
    assert sensor_event_store._claim_auto_run(sid, force=False) is False
    assert sensor_event_store._claim_auto_run(sid, force=True) is True   # door change
    sensor_event_store._auto_running.discard(sid)
    env.clock.now += 120
    assert sensor_event_store._claim_auto_run(sid, force=False) is True


def test_running_flag_is_cleared_even_when_processing_fails(env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("database busy")
    monkeypatch.setattr(sensor_event_store, "process_shipment_events", boom)
    env.post()
    assert env.ship.id not in sensor_event_store._auto_running
