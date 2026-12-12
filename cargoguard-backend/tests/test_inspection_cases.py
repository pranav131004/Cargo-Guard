"""
Inspection cases (GET /inspections/cases), container live status
(GET /containers?include_status=true) and the extended dashboard summary,
on a REAL SQLAlchemy session (in-memory SQLite).

Checks that:
  - every shipment becomes a case whose stage follows its real data;
  - the case verdict is the inspection report's verdict (one authority);
  - container status matches the Digital Twin's rules (ONLINE / STALE /
    OFFLINE / NO_DEVICE) and an old reading is not shown as live;
  - list queries stay batched (cost does not grow per container);
  - the dashboard counts come from the database.
SQLite has no JSONB, so JSONB columns are created as JSON for tests only.
"""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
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
    Detection,
    DigitalTwinState,
    InspectionHistory,
    IoTDevice,
    Officer,
    Scan,
    SensorEvent,
    SensorEventAcknowledgement,
    SensorReading,
    Shipment,
    ShipmentInvoice,
)
from app.routers import containers, dashboard, history, lifecycle
from app.services import inspection_cases as ic
from app.services.inspection_report import (
    STATUS_ARRIVED,
    STATUS_BASELINE_DONE,
    STATUS_DECIDED,
    STATUS_IN_TRANSIT,
    STATUS_REGISTERED,
)
from app.services.inspection_stages import STAGE_BASELINE, STAGE_DESTINATION


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element, compiler, **kw):  # test-only: SQLite has no JSONB
    return "JSON"


NOW = datetime.now(timezone.utc).replace(tzinfo=None)  # SQLite stores naive UTC


def ago(**kw):
    return NOW - timedelta(**kw)


@pytest.fixture
def env(monkeypatch):
    for name, value in {
        "device_online_seconds": 60,
        "device_offline_seconds": 300,
        "sensor_events_auto_process": False,
    }.items():
        monkeypatch.setattr(settings, name, value)

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    db = Session()

    app = FastAPI()
    for r in (containers, dashboard, history, lifecycle):
        app.include_router(r.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=None)
    client = TestClient(app)

    statements = []
    event.listen(engine, "before_cursor_execute",
                 lambda conn, cursor, stmt, *a: statements.append(stmt))

    yield SimpleNamespace(db=db, client=client, statements=statements)
    db.close()
    engine.dispose()


# --- builders ------------------------------------------------------------------

def container(db, number, device_seen=None):
    c = Container(id=uuid.uuid4(), container_number=number, monitoring_mode="real")
    db.add_all([c, DigitalTwinState(id=uuid.uuid4(), container_id=c.id, cargo_layout={})])
    if device_seen is not None:
        db.add(IoTDevice(id=uuid.uuid4(), device_id=f"ESP-{number}", container_id=c.id,
                         last_seen_at=device_seen))
    db.commit()
    return c


def shipment(db, ref, cont=None, invoice=False, active=True):
    s = Shipment(id=uuid.uuid4(), shipment_ref=ref, declared_contents="laptops", created_at=ago(days=2))
    db.add(s)
    if cont is not None:
        db.add(ContainerShipment(id=uuid.uuid4(), container_id=cont.id, shipment_id=s.id,
                                 assigned_at=ago(days=2),
                                 released_at=None if active else ago(days=1),
                                 assignment_status="active" if active else "completed"))
    if invoice:
        db.add(ShipmentInvoice(id=uuid.uuid4(), shipment_id=s.id, invoice_number="INV-1",
                               items=[{"name": "Laptop", "quantity": 2}], source="manual"))
    db.commit()
    return s


def scan(db, ship, stage, at, status="completed", cont=None, detections=()):
    sc = Scan(id=uuid.uuid4(), shipment_id=ship.id, image_path=f"{uuid.uuid4()}.jpg",
              status=status, uploaded_at=at, processed_at=at, inspection_stage=stage,
              container_id=cont.id if cont else None)
    db.add(sc)
    for label, conf, prohibited in detections:
        db.add(Detection(id=uuid.uuid4(), scan_id=sc.id, item_label=label, confidence=conf,
                         bbox_x=1, bbox_y=1, bbox_width=10, bbox_height=10,
                         is_prohibited=prohibited))
    db.commit()
    return sc


def reading(db, ship, cont, at, door=False, lat=None, lon=None, source="real"):
    db.add(SensorReading(id=uuid.uuid4(), shipment_id=ship.id, container_id=cont.id,
                         device_id=f"ESP-{cont.container_number}", temperature_c=28.0,
                         humidity_percent=63.5, door_open=door, latitude=lat, longitude=lon,
                         gps_valid=lat is not None, data_source=source, data_quality="partial",
                         recorded_at=at))
    db.commit()


def sensor_event(db, ship, cont, at, severity="ALERT", event_type="DOOR_OPEN"):
    e = SensorEvent(id=uuid.uuid4(), event_key=str(uuid.uuid4()), shipment_id=ship.id,
                    container_id=cont.id, anchor_reading_id=uuid.uuid4(), event_type=event_type,
                    severity=severity, started_at=at, message=f"{event_type} test",
                    details={}, reading_ids=[], readings=[])
    db.add(e)
    db.commit()
    return e


def cases_by_ref(env):
    r = env.client.get("/inspections/cases")
    assert r.status_code == 200, r.text
    return {c["shipment_ref"]: c for c in r.json()}


# --- stage mapping (pure) --------------------------------------------------------

@pytest.mark.parametrize("status,invoice,verdict,stage", [
    (STATUS_REGISTERED, False, None, ic.INVOICE_PENDING),
    (STATUS_REGISTERED, True, None, ic.REFERENCE_SCAN_PENDING),
    (STATUS_BASELINE_DONE, True, "MANUAL_INSPECTION", ic.FINAL_SCAN_PENDING),
    (STATUS_IN_TRANSIT, True, "MANUAL_INSPECTION", ic.IN_TRANSIT),
    (STATUS_ARRIVED, True, "SAFE", ic.DECISION_PENDING),
    (STATUS_ARRIVED, True, "SUSPICIOUS", ic.MANUAL_REVIEW_REQUIRED),
    (STATUS_ARRIVED, True, "MANUAL_INSPECTION", ic.MANUAL_REVIEW_REQUIRED),
    (STATUS_ARRIVED, False, None, ic.MANUAL_REVIEW_REQUIRED),  # no verdict is never "safe"
    (STATUS_DECIDED, True, "SUSPICIOUS", ic.COMPLETED),
])
def test_case_stage_mapping(status, invoice, verdict, stage):
    assert ic.case_stage(status, invoice, verdict) == stage


# --- GET /inspections/cases ---------------------------------------------------------

def test_cases_follow_real_shipment_data(env):
    db = env.db
    c1 = container(db, "C1", device_seen=ago(seconds=5))
    c2 = container(db, "C2", device_seen=ago(seconds=5))
    c3 = container(db, "C3")
    c4 = container(db, "C4")

    shipment(db, "S-NOINV", c1)                                   # nothing yet
    shipment(db, "S-INV", invoice=True)                           # invoice, no container
    s3 = shipment(db, "S-BASE", c2, invoice=True)
    scan(db, s3, STAGE_BASELINE, ago(hours=5), cont=c2)
    s4 = shipment(db, "S-TRANSIT", c3, invoice=True)
    scan(db, s4, STAGE_BASELINE, ago(hours=5), cont=c3)
    reading(db, s4, c3, ago(hours=4))
    s5 = shipment(db, "S-ARRIVED", c4, invoice=True)
    scan(db, s5, STAGE_BASELINE, ago(hours=5), cont=c4)
    scan(db, s5, STAGE_DESTINATION, ago(hours=1), cont=c4,
         detections=[("Folding_Knife", 0.93, True)])
    scan(db, s5, STAGE_DESTINATION, ago(minutes=30), status="failed", cont=c4)  # ignored
    s6 = shipment(db, "S-DONE", invoice=True)
    scan(db, s6, STAGE_BASELINE, ago(hours=6))
    scan(db, s6, STAGE_DESTINATION, ago(hours=2))
    db.add(InspectionHistory(id=uuid.uuid4(), shipment_id=s6.id, decision="cleared",
                             notes="ok", decided_at=ago(hours=1)))
    db.commit()

    cases = cases_by_ref(env)
    assert set(cases) == {"S-NOINV", "S-INV", "S-BASE", "S-TRANSIT", "S-ARRIVED", "S-DONE"}

    assert cases["S-NOINV"]["stage"] == ic.INVOICE_PENDING
    assert cases["S-NOINV"]["container"]["container_number"] == "C1"
    assert cases["S-NOINV"]["assignment_active"] is True
    assert cases["S-INV"]["stage"] == ic.REFERENCE_SCAN_PENDING
    assert cases["S-INV"]["container"] is None
    assert cases["S-BASE"]["stage"] == ic.FINAL_SCAN_PENDING
    assert cases["S-BASE"]["baseline_scan"] is not None and cases["S-BASE"]["destination_scan"] is None
    assert cases["S-TRANSIT"]["stage"] == ic.IN_TRANSIT
    assert cases["S-TRANSIT"]["transit_reading_count"] == 1
    arrived = cases["S-ARRIVED"]
    assert arrived["verdict"] == "SUSPICIOUS"                    # prohibited item at destination
    assert arrived["stage"] == ic.MANUAL_REVIEW_REQUIRED
    assert arrived["destination_scan"]["uploaded_at"].startswith(ago(hours=1).isoformat()[:16])
    assert cases["S-DONE"]["stage"] == ic.COMPLETED
    assert cases["S-DONE"]["latest_decision"]["decision"] == "cleared"


def test_case_verdict_is_the_inspection_report_verdict(env):
    db = env.db
    c = container(db, "C1", device_seen=ago(seconds=5))
    s = shipment(db, "S-1", c, invoice=True)
    scan(db, s, STAGE_BASELINE, ago(hours=5), cont=c, detections=[("Laptop", 0.9, False)])
    reading(db, s, c, ago(hours=3), door=True)
    sensor_event(db, s, c, ago(hours=3))
    scan(db, s, STAGE_DESTINATION, ago(hours=1), cont=c, detections=[("Laptop", 0.9, False)])

    report = env.client.get(f"/shipments/{s.id}/inspection-report").json()
    case = cases_by_ref(env)["S-1"]
    assert case["verdict"] == report["assessment"]["verdict"]
    assert case["lifecycle_status"] == report["lifecycle_status"]
    assert case["transit_event_count"] == 1
    assert case["stage"] == ic.case_stage(report["lifecycle_status"], True, report["assessment"]["verdict"])


def test_no_cases_when_no_shipments(env):
    assert env.client.get("/inspections/cases").json() == []


# --- GET /containers?include_status=true ----------------------------------------------

def test_container_live_status(env):
    db = env.db
    online = container(db, "ONLINE-1", device_seen=ago(seconds=10))
    stale = container(db, "STALE-1", device_seen=ago(seconds=200))
    offline = container(db, "OFFLINE-1", device_seen=ago(hours=1))
    nodev = container(db, "NODEV-1")

    s = shipment(db, "S-ON", online, invoice=True)
    reading(db, s, online, ago(seconds=10), door=True, lat=18.5, lon=73.8)
    online.current_latitude, online.current_longitude = 18.5, 73.8
    s_off = shipment(db, "S-OFF", offline)
    reading(db, s_off, offline, ago(hours=1), door=False)   # old reading
    db.commit()

    plain = env.client.get("/containers").json()
    assert all(c["live"] is None for c in plain)            # unchanged without the flag

    rows = {c["container_number"]: c for c in env.client.get("/containers?include_status=true").json()}
    on = rows["ONLINE-1"]["live"]
    assert on["device_status"] == "ONLINE"
    assert on["sensor_data_status"] == "AVAILABLE"
    assert on["door_status"] == "OPEN"
    assert on["temperature_c"] == 28.0
    assert on["last_known_location"]["latitude"] == 18.5
    assert on["last_known_location"]["data_source"] == "real"
    assert on["active_shipment"]["shipment_ref"] == "S-ON"
    assert on["inspection_stage"] == ic.REFERENCE_SCAN_PENDING

    assert rows["STALE-1"]["live"]["device_status"] == "STALE"
    off = rows["OFFLINE-1"]["live"]
    assert off["device_status"] == "OFFLINE"
    assert off["sensor_data_status"] == "UNAVAILABLE"        # old reading is not live
    assert off["inspection_stage"] == ic.INVOICE_PENDING
    nd = rows["NODEV-1"]["live"]
    assert nd["device_status"] == "NO_DEVICE" and nd["sensor_data_status"] == "NO_DEVICE"
    assert nd["active_shipment"] is None and nd["last_known_location"] is None

    # same answer as the Digital Twin for every container
    for c in (online, stale, offline, nodev):
        twin = env.client.get(f"/containers/{c.id}/digital-twin").json()
        assert twin["device_status"] == rows[c.container_number]["live"]["device_status"]


def test_container_status_queries_are_batched(env):
    db = env.db

    def count_for(n):
        for i in range(n):
            c = container(db, f"B{n}-{i}", device_seen=ago(seconds=5))
            s = Shipment(id=uuid.uuid4(), shipment_ref=f"B{n}-{i}")
            db.add(s)
            db.commit()
            reading(db, s, c, ago(seconds=5))
        env.statements.clear()
        assert env.client.get("/containers?include_status=true").status_code == 200
        return len(env.statements)

    small = count_for(2)
    large = count_for(8)       # 10 containers in total now
    assert large == small      # no per-container queries


# --- GET /dashboard/summary ------------------------------------------------------------

def test_dashboard_summary_from_database(env):
    db = env.db
    c1 = container(db, "C1", device_seen=ago(seconds=5))
    container(db, "C2", device_seen=ago(seconds=120))
    container(db, "C3", device_seen=ago(hours=2))
    c4 = container(db, "C4")
    s1 = shipment(db, "S-1", c1, invoice=True)
    s2 = shipment(db, "S-2", c4, invoice=True)
    scan(db, s2, STAGE_BASELINE, ago(hours=5), cont=c4)
    scan(db, s2, STAGE_DESTINATION, ago(hours=1), cont=c4, detections=[("Scissor", 0.95, True)])
    alert = sensor_event(db, s1, c1, ago(minutes=10))
    reviewed = sensor_event(db, s1, c1, ago(minutes=5))
    sensor_event(db, s1, c1, ago(minutes=1), severity="REVIEW", event_type="HIGH_VIBRATION")
    officer = Officer(id=uuid.uuid4(), full_name="T", email="t@example.com", password_hash="x")
    db.add(officer)
    db.add(SensorEventAcknowledgement(id=uuid.uuid4(), event_id=reviewed.id, officer_id=officer.id,
                                      action="ACKNOWLEDGED", remarks="checked"))
    db.commit()

    d = env.client.get("/dashboard/summary").json()
    # existing fields still there
    assert {"total_shipments", "total_scans_today", "high_risk_count",
            "pending_review_count", "risk_breakdown"} <= set(d)
    assert d["containers_total"] == 4
    assert d["devices"] == {"total": 3, "ONLINE": 1, "STALE": 1, "OFFLINE": 1}
    assert d["inspection_stages"][ic.REFERENCE_SCAN_PENDING] == 1
    assert d["inspection_stages"][ic.MANUAL_REVIEW_REQUIRED] == 1
    assert sum(d["inspection_stages"].values()) == 2
    assert d["verdicts"]["SUSPICIOUS"] == 1
    assert d["unreviewed_alerts"] == 1                        # the acknowledged one is not counted
    assert [e["event_type"] for e in d["recent_events"]] == ["HIGH_VIBRATION", "DOOR_OPEN", "DOOR_OPEN"]
    assert d["recent_events"][0]["container_number"] == "C1"
    assert d["recent_events"][2]["id"] == str(alert.id)


def test_dashboard_empty_database(env):
    d = env.client.get("/dashboard/summary").json()
    assert d["containers_total"] == 0
    assert d["devices"] == {"total": 0, "ONLINE": 0, "STALE": 0, "OFFLINE": 0}
    assert sum(d["inspection_stages"].values()) == 0
    assert d["recent_events"] == [] and d["unreviewed_alerts"] == 0
