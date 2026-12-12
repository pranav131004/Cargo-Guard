"""
Tests for shipment lifecycle stages (BASELINE_INSPECTION / DESTINATION_INSPECTION).

Uses a small in-memory fake DB session that really applies the query
filters (==, !=, IS NULL) and order_by, so the tests prove that a
destination scan is compared with the FIRST baseline of the SAME shipment,
and never with another shipment's scan.
"""
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.sql import operators
from sqlalchemy.sql.elements import BindParameter, Null

from app.core.config import settings
from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import ContainerShipment, Scan, ScanComparison, Shipment
from app.routers import scans as scans_router
from app.services import scan_comparison_service as svc
from app.services.inspection_stages import (
    STAGE_BASELINE,
    STAGE_DESTINATION,
    ContainerNotLinkedError,
    InvalidStageError,
    find_baseline_scan,
    normalize_stage,
    resolve_container_id,
)

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# In-memory fake session
# ---------------------------------------------------------------------------

def _value(obj, column):
    return getattr(obj, column.key)


def _matches(obj, crit):
    left, right, op = crit.left, crit.right, crit.operator
    actual = _value(obj, left)
    if isinstance(right, Null) or op in (operators.is_, operators.is_not):
        return (actual is None) if op in (operators.is_, operators.eq) else (actual is not None)
    expected = right.value if isinstance(right, BindParameter) else right
    if op is operators.eq:
        return actual == expected
    if op is operators.ne:
        return actual != expected
    if op is operators.in_op:
        return actual in list(expected)
    compare = {operators.lt: lambda a, b: a < b, operators.le: lambda a, b: a <= b,
               operators.gt: lambda a, b: a > b, operators.ge: lambda a, b: a >= b}
    if op in compare:
        return actual is not None and compare[op](actual, expected)
    raise NotImplementedError(f"operator {op} not supported by FakeSession")


class FakeQuery:
    """
    Whole rows (query(Model)) or, for column queries (query(Model.col,
    func.count(Model.id))), tuples of values, optionally grouped (group_by).
    """

    def __init__(self, rows, entities=None):
        self.rows = list(rows)
        self.entities = entities
        self.group = None

    def options(self, *opts):  # loader options (defer...) change nothing here
        return self

    def group_by(self, *columns):
        self.group = columns
        return self

    def _project(self, rows):
        if self.entities is None:
            return list(rows)
        if self.group:
            groups = {}
            for r in rows:
                groups.setdefault(tuple(_value(r, c) for c in self.group), []).append(r)
            buckets = list(groups.values())
        else:
            buckets = [[r] for r in rows]
        out = []
        for bucket in buckets:
            out.append(tuple(
                len(bucket) if getattr(e, "name", None) == "count" else _value(bucket[0], e)
                for e in self.entities
            ))
        return out

    def filter(self, *criteria):
        for crit in criteria:
            self.rows = [r for r in self.rows if _matches(r, crit)]
        return self

    def order_by(self, *clauses):
        for clause in reversed(clauses):
            column = clause.element
            reverse = clause.modifier is operators.desc_op
            self.rows.sort(key=lambda r: _value(r, column), reverse=reverse)
        return self

    def first(self):
        rows = self._project(self.rows)
        return rows[0] if rows else None

    def all(self):
        return self._project(self.rows)


class FakeSession:
    def __init__(self, *rows):
        self.rows = list(rows)
        self.clock = T0 + timedelta(days=1)

    def query(self, *entities):
        first = entities[0]
        if isinstance(first, type):  # query(Model): whole rows
            return FakeQuery(r for r in self.rows if isinstance(r, first))
        model = first.class_  # query(Model.col, ...): columns of that model
        return FakeQuery((r for r in self.rows if isinstance(r, model)), entities)

    def add(self, obj):
        # Like the real DB: a new row gets its uuid default when saved
        if hasattr(type(obj), "id") and getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if obj not in self.rows:
            self.rows.append(obj)

    def commit(self):
        pass

    def flush(self):
        # The real Session.flush() sends pending rows to the DB inside the
        # transaction. Here add() already stores rows and gives them their
        # ids, so there is nothing left to send. scans.upload_scan calls
        # db.flush() before its final commit.
        pass

    def rollback(self):
        pass

    def refresh(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        for name in ("uploaded_at", "created_at"):
            if hasattr(type(obj), name) and getattr(obj, name, None) is None:
                self.clock += timedelta(minutes=1)
                setattr(obj, name, self.clock)

    def of(self, model):
        return [r for r in self.rows if isinstance(r, model)]


def _png(add_box: bool = False) -> bytes:
    img = np.full((200, 200), 90, dtype=np.uint8)
    cv2.rectangle(img, (20, 20), (80, 80), 160, -1)
    if add_box:
        cv2.rectangle(img, (120, 120), (170, 170), 250, -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def _scan(shipment_id, stage=None, minutes=0, status="completed", path=None):
    return Scan(
        id=uuid.uuid4(),
        shipment_id=shipment_id,
        image_path=path or f"xray-scans/{uuid.uuid4()}.png",
        status=status,
        inspection_stage=stage,
        uploaded_at=T0 + timedelta(minutes=minutes),
    )


@pytest.fixture
def ssim_on(monkeypatch):
    monkeypatch.setattr(settings, "ssim_enabled", True)
    monkeypatch.setattr(svc, "upload_file", lambda data, name, content_type=None: f"xray-scans/{name}")


# ---------------------------------------------------------------------------
# normalize_stage
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", [None, "", "   "])
def test_empty_stage_means_old_behaviour(value):
    assert normalize_stage(value) is None


def test_stage_is_case_insensitive():
    assert normalize_stage(" baseline_inspection ") == STAGE_BASELINE
    assert normalize_stage("Destination_Inspection") == STAGE_DESTINATION


@pytest.mark.parametrize("value", ["IN_TRANSIT_MONITORING", "baseline", "origin"])
def test_unknown_stage_is_rejected(value):
    with pytest.raises(InvalidStageError):
        normalize_stage(value)


# ---------------------------------------------------------------------------
# find_baseline_scan
# ---------------------------------------------------------------------------

def test_first_baseline_is_the_reference_even_if_another_baseline_follows():
    ship = uuid.uuid4()
    first = _scan(ship, STAGE_BASELINE, minutes=10)
    second = _scan(ship, STAGE_BASELINE, minutes=20)
    db = FakeSession(second, first)
    assert find_baseline_scan(db, ship) is first


def test_baseline_lookup_ignores_other_shipments_and_other_scans():
    ship, other = uuid.uuid4(), uuid.uuid4()
    db = FakeSession(
        _scan(other, STAGE_BASELINE, minutes=0),             # other shipment, earlier
        _scan(ship, None, minutes=1),                        # no stage
        _scan(ship, STAGE_DESTINATION, minutes=2),           # destination
        _scan(ship, STAGE_BASELINE, minutes=3, status="processing"),  # not finished
    )
    assert find_baseline_scan(db, ship) is None
    good = _scan(ship, STAGE_BASELINE, minutes=5)
    db.add(good)
    assert find_baseline_scan(db, ship) is good


# ---------------------------------------------------------------------------
# SSIM reference selection
# ---------------------------------------------------------------------------

def test_destination_compares_with_first_baseline_of_same_shipment(ssim_on, monkeypatch):
    ship, other = uuid.uuid4(), uuid.uuid4()
    other_baseline = _scan(other, STAGE_BASELINE, minutes=0, path="xray-scans/other.png")
    first = _scan(ship, STAGE_BASELINE, minutes=10, path="xray-scans/first.png")
    later = _scan(ship, STAGE_BASELINE, minutes=20, path="xray-scans/later.png")
    images = {
        "xray-scans/first.png": _png(),
        "xray-scans/later.png": _png(add_box=True),
        "xray-scans/other.png": _png(add_box=True),
    }
    downloaded = []

    def fake_download(path):
        downloaded.append(path)
        return images[path]

    monkeypatch.setattr(svc, "download_file", fake_download)
    db = FakeSession(other_baseline, later, first)
    dest = _scan(ship, STAGE_DESTINATION, minutes=60, status="processing")

    out = svc.run_scan_comparison(db, dest, _png(add_box=True))

    assert downloaded == ["xray-scans/first.png"]
    assert out.status == "success"
    assert out.reference_source == "baseline_scan"
    assert out.reference_scan_id == first.id
    assert out.changed_region_count >= 1  # the added box
    saved = db.of(ScanComparison)
    assert len(saved) == 1
    assert saved[0].scan_id == dest.id and saved[0].reference_scan_id == first.id


def test_destination_without_baseline_is_skipped(ssim_on, monkeypatch):
    ship, other = uuid.uuid4(), uuid.uuid4()
    monkeypatch.setattr(svc, "download_file", lambda p: pytest.fail("must not download"))
    db = FakeSession(
        _scan(other, STAGE_BASELINE, minutes=0),  # another shipment's baseline
        _scan(ship, None, minutes=1),             # unstaged scan of this shipment
    )
    dest = _scan(ship, STAGE_DESTINATION, minutes=60, status="processing")

    out = svc.run_scan_comparison(db, dest, _png())

    assert out.status == "skipped"
    assert "No baseline scan" in out.message
    assert db.of(ScanComparison) == []


def test_baseline_scan_itself_is_not_compared(ssim_on):
    ship = uuid.uuid4()
    db = FakeSession()
    base = _scan(ship, STAGE_BASELINE, status="processing")
    db.add(base)
    out = svc.run_scan_comparison(db, base, _png())
    assert out.status == "skipped"
    assert out.message.startswith("Baseline scan saved")
    assert db.of(ScanComparison) == []


def test_extra_baseline_says_first_one_stays_reference(ssim_on):
    ship = uuid.uuid4()
    first = _scan(ship, STAGE_BASELINE, minutes=10)
    db = FakeSession(first)
    extra = _scan(ship, STAGE_BASELINE, minutes=30, status="processing")
    out = svc.run_scan_comparison(db, extra, _png())
    assert out.status == "skipped"
    assert str(first.id) in out.message


def test_uploaded_reference_still_wins_for_destination(ssim_on, monkeypatch):
    ship = uuid.uuid4()
    monkeypatch.setattr(svc, "download_file", lambda p: pytest.fail("must not download"))
    db = FakeSession(_scan(ship, STAGE_BASELINE, minutes=0))
    dest = _scan(ship, STAGE_DESTINATION, minutes=60, status="processing")
    out = svc.run_scan_comparison(db, dest, _png(), reference_bytes=_png())
    assert out.status == "success"
    assert out.reference_source == "uploaded"
    assert out.reference_scan_id is None


def test_scan_without_stage_keeps_old_rule(ssim_on, monkeypatch):
    ship, other = uuid.uuid4(), uuid.uuid4()
    earliest = _scan(ship, None, minutes=5, path="xray-scans/early.png")
    monkeypatch.setattr(svc, "download_file", lambda p: _png())
    db = FakeSession(_scan(other, None, minutes=0), earliest, _scan(ship, STAGE_BASELINE, minutes=9))
    new = _scan(ship, None, minutes=60, status="processing")
    out = svc.run_scan_comparison(db, new, _png())
    assert out.reference_source == "previous_scan"
    assert out.reference_scan_id == earliest.id


# ---------------------------------------------------------------------------
# Container link
# ---------------------------------------------------------------------------

def _assign(ship, container, minutes, released=False):
    return ContainerShipment(
        id=uuid.uuid4(),
        shipment_id=ship,
        container_id=container,
        assigned_at=T0 + timedelta(minutes=minutes),
        released_at=(T0 + timedelta(minutes=minutes + 1)) if released else None,
        assignment_status="completed" if released else "active",
    )


def test_container_from_active_assignment():
    ship, c_old, c_now = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    db = FakeSession(_assign(ship, c_old, 0, released=True), _assign(ship, c_now, 10))
    assert resolve_container_id(db, ship) == c_now


def test_container_falls_back_to_latest_released_assignment():
    ship, c1, c2 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    db = FakeSession(_assign(ship, c1, 0, released=True), _assign(ship, c2, 10, released=True))
    assert resolve_container_id(db, ship) == c2


def test_no_container_gives_none():
    other = uuid.uuid4()
    db = FakeSession(_assign(other, uuid.uuid4(), 0))
    assert resolve_container_id(db, uuid.uuid4()) is None


def test_requested_container_must_belong_to_shipment():
    ship, other, c_other = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    db = FakeSession(_assign(other, c_other, 0))
    with pytest.raises(ContainerNotLinkedError):
        resolve_container_id(db, ship, c_other)
    c_mine = uuid.uuid4()
    db.add(_assign(ship, c_mine, 5, released=True))
    assert resolve_container_id(db, ship, c_mine) == c_mine


# ---------------------------------------------------------------------------
# Upload route, end to end with the fake session
# ---------------------------------------------------------------------------

KNIFE = {
    "item_label": "Folding_Knife", "confidence": 0.91,
    "bbox_x": 0.6, "bbox_y": 0.6, "bbox_width": 0.2, "bbox_height": 0.2,
    "is_prohibited": True,
}


@pytest.fixture
def world(monkeypatch, ssim_on):
    storage = {}

    def fake_upload(data, name, content_type=None):
        path = f"xray-scans/{name}"
        storage[path] = data
        return path

    monkeypatch.setattr(scans_router, "upload_file", fake_upload)
    monkeypatch.setattr(svc, "upload_file", fake_upload)
    monkeypatch.setattr(svc, "download_file", lambda p: storage[p])

    ship_a = Shipment(id=uuid.uuid4(), shipment_ref="SHP-1001", created_at=T0)
    ship_b = Shipment(id=uuid.uuid4(), shipment_ref="SHP-2002", created_at=T0)
    cont_a, cont_b = uuid.uuid4(), uuid.uuid4()
    db = FakeSession(ship_a, ship_b, _assign(ship_a.id, cont_a, 0), _assign(ship_b.id, cont_b, 0))

    app = FastAPI()
    app.include_router(scans_router.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: SimpleNamespace(id=uuid.uuid4())
    client = TestClient(app, raise_server_exceptions=True)
    return SimpleNamespace(
        db=db, client=client, ship_a=ship_a, ship_b=ship_b, cont_a=cont_a, cont_b=cont_b
    )


def _upload(w, shipment, image, stage=None, detections=(), monkeypatch=None, **extra):
    monkeypatch.setattr(scans_router, "run_detection", lambda b: [dict(d) for d in detections])
    data = {"shipment_id": str(shipment.id), **extra}
    if stage is not None:
        data["inspection_stage"] = stage
    return w.client.post("/scans/upload", data=data, files={"image": ("x.png", image, "image/png")})


def test_full_baseline_then_destination_flow(world, monkeypatch):
    w = world
    # Shipment B gets a baseline first, with a very different image.
    r = _upload(w, w.ship_b, _png(add_box=True), STAGE_BASELINE, monkeypatch=monkeypatch)
    assert r.status_code == 201

    r = _upload(w, w.ship_a, _png(), STAGE_BASELINE, monkeypatch=monkeypatch)
    assert r.status_code == 201, r.text
    base = r.json()
    assert base["scan"]["inspection_stage"] == STAGE_BASELINE
    assert base["scan"]["container_id"] == str(w.cont_a)
    assert base["ssim_comparison"]["status"] == "skipped"

    r = _upload(w, w.ship_a, _png(add_box=True), STAGE_DESTINATION, [KNIFE], monkeypatch=monkeypatch)
    assert r.status_code == 201, r.text
    dest = r.json()
    assert dest["scan"]["inspection_stage"] == STAGE_DESTINATION
    assert dest["scan"]["container_id"] == str(w.cont_a)
    ssim = dest["ssim_comparison"]
    assert ssim["status"] == "success"
    assert ssim["reference_source"] == "baseline_scan"
    assert ssim["reference_scan_id"] == base["scan"]["id"]
    assert ssim["changed_region_count"] >= 1
    # Unchanged parts of the response still work
    assert dest["verdict"] == "SUSPICIOUS"
    assert dest["detections"][0]["item_label"] == "Folding_Knife"


def test_destination_upload_without_baseline_still_succeeds(world, monkeypatch):
    w = world
    _upload(w, w.ship_b, _png(), STAGE_BASELINE, monkeypatch=monkeypatch)  # other shipment only
    r = _upload(w, w.ship_a, _png(), STAGE_DESTINATION, monkeypatch=monkeypatch)
    assert r.status_code == 201
    body = r.json()
    assert body["ssim_comparison"]["status"] == "skipped"
    assert "No baseline scan" in body["ssim_comparison"]["message"]


def test_upload_without_stage_is_unchanged(world, monkeypatch):
    r = _upload(world, world.ship_a, _png(), monkeypatch=monkeypatch)
    assert r.status_code == 201
    scan = r.json()["scan"]
    assert scan["inspection_stage"] is None
    assert scan["container_id"] == str(world.cont_a)


def test_invalid_stage_returns_422_and_saves_nothing(world, monkeypatch):
    called = []
    monkeypatch.setattr(scans_router, "run_detection", lambda b: called.append(1) or [])
    r = world.client.post(
        "/scans/upload",
        data={"shipment_id": str(world.ship_a.id), "inspection_stage": "IN_TRANSIT_MONITORING"},
        files={"image": ("x.png", _png(), "image/png")},
    )
    assert r.status_code == 422
    assert called == []
    assert world.db.of(Scan) == []


def test_other_shipments_container_returns_409(world, monkeypatch):
    r = _upload(
        world, world.ship_a, _png(), STAGE_BASELINE,
        monkeypatch=monkeypatch, container_id=str(world.cont_b),
    )
    assert r.status_code == 409
    assert world.db.of(Scan) == []
