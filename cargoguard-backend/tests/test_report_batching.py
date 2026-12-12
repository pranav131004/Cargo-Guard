"""
Case lists (dashboard, inspection cases, container status) build every
shipment's report from one set of batched queries (BatchReportLookup).

- The batched reports must equal the single-shipment reports exactly.
- The number of queries must not grow with the number of shipments.
"""
import uuid

from sqlalchemy import text

from app.models.models import (
    CargoModelRun,
    InspectionHistory,
    Officer,
    RiskAssessment,
    ScanComparison,
    SensorEventAcknowledgement,
)
from app.services.inspection_report import BatchReportLookup, build_inspection_report
from app.services.inspection_stages import STAGE_BASELINE, STAGE_DESTINATION
from tests.test_inspection_cases import (  # noqa: F401 - env is a fixture
    ago,
    container,
    env,
    reading,
    scan,
    sensor_event,
    shipment,
)


def _risk(db, sc, level, score, minutes_ago):
    db.add(RiskAssessment(id=uuid.uuid4(), scan_id=sc.id, shipment_id=sc.shipment_id, risk_level=level, risk_score=score,
                          reasons=[], inconsistencies=[], created_at=ago(minutes=minutes_ago)))


def _ssim(db, sc, ref, similarity, minutes_ago):
    db.add(ScanComparison(id=uuid.uuid4(), scan_id=sc.id, reference_scan_id=ref.id,
                          reference_source="baseline_scan", status="success",
                          similarity_percentage=similarity, difference_regions=[],
                          created_at=ago(minutes=minutes_ago)))


def _varied_world(db):
    """Shipments covering every branch the report reads."""
    officer = Officer(id=uuid.uuid4(), full_name="O", email=f"{uuid.uuid4()}@x", password_hash="x")
    db.add(officer)
    c1 = container(db, "V1", device_seen=ago(seconds=5))
    c2 = container(db, "V2")                       # no device
    c3 = container(db, "V3", device_seen=ago(hours=2))

    # full lifecycle: two baselines (first one counts), two destinations (last one counts),
    # two risk rows and two SSIM rows (newest counts), Model 2 run, events with acks,
    # readings inside and outside the window, a decision
    s1 = shipment(db, "FULL", c1, invoice=True)
    b1 = scan(db, s1, STAGE_BASELINE, ago(hours=10), cont=c1, detections=[("Folding_Knife", .9, True)])
    scan(db, s1, STAGE_BASELINE, ago(hours=9), cont=c1, detections=[("Scissor", .4, True)])
    scan(db, s1, STAGE_DESTINATION, ago(hours=3), cont=c1)
    d1 = scan(db, s1, STAGE_DESTINATION, ago(hours=2), cont=c1, detections=[("Folding_Knife", .8, True)])
    scan(db, s1, STAGE_DESTINATION, ago(hours=1), status="failed", cont=c1)
    _risk(db, b1, "low", 10, 500)
    _risk(db, b1, "high", 50, 400)
    _risk(db, d1, "medium", 25, 100)
    _ssim(db, d1, b1, 95.0, 110)
    _ssim(db, d1, b1, 80.0, 100)
    db.add(CargoModelRun(id=uuid.uuid4(), scan_id=d1.id, status="completed", model_name="M2",
                         class_names=["Laptop"], categories=["laptop"], detections=[]))
    for hours in (11, 8, 5, 1):                    # 11 h and 1 h are outside the window
        reading(db, s1, c1, ago(hours=hours), source="real")
    reading(db, s1, c1, ago(hours=4), source="simulated")
    e1 = sensor_event(db, s1, c1, ago(hours=6), severity="ALERT", event_type="DOOR_OPEN")
    sensor_event(db, s1, c1, ago(hours=4), severity="REVIEW", event_type="HIGH_TILT")
    sensor_event(db, s1, c1, ago(minutes=30), severity="REVIEW", event_type="HIGH_TILT")
    db.add(SensorEventAcknowledgement(id=uuid.uuid4(), event_id=e1.id, officer_id=officer.id,
                                      action="AUTHORISED", remarks="planned check",
                                      created_at=ago(hours=5)))
    db.add(InspectionHistory(id=uuid.uuid4(), shipment_id=s1.id, officer_id=officer.id,
                             decision="CLEARED", decided_at=ago(minutes=20)))
    db.add(InspectionHistory(id=uuid.uuid4(), shipment_id=s1.id, officer_id=officer.id,
                             decision="HOLD", decided_at=ago(minutes=50)))

    # baseline only, readings after it, container without a device
    s2 = shipment(db, "BASE", c2, invoice=False)
    scan(db, s2, STAGE_BASELINE, ago(hours=4), cont=c2)
    reading(db, s2, c2, ago(hours=3))

    # baseline only, no readings, container with a stale device
    s3 = shipment(db, "QUIET", c3, invoice=True)
    b3 = scan(db, s3, STAGE_BASELINE, ago(hours=4), cont=c3, detections=[("Utility_Knife", .3, True)])
    _risk(db, b3, "low", 5, 200)

    # released assignment (falls back to the newest assignment), destination only
    s4 = shipment(db, "RELEASED", c3, invoice=True, active=False)
    scan(db, s4, STAGE_DESTINATION, ago(hours=1))

    # no container at all
    s5 = shipment(db, "NOCONT", invoice=True)
    scan(db, s5, STAGE_BASELINE, ago(hours=2))
    db.commit()
    return [s1, s2, s3, s4, s5]


def _plain(value):
    """Database rows as (table, id, every column value); everything else as values."""
    if hasattr(value, "__table__"):
        return (value.__tablename__,) + tuple(
            (c.key, _plain(getattr(value, c.key))) for c in value.__table__.columns)
    if hasattr(value, "model_dump"):
        return _plain(value.model_dump())
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _comparable(report):
    out = dict(report)
    out.pop("generated_at")
    return _plain(out)


def test_batched_reports_equal_single_shipment_reports(env):
    db = env.db
    shipments = _varied_world(db)
    single = {s.id: _comparable(build_inspection_report(db, s)) for s in shipments}

    lookup = BatchReportLookup(db, shipments)
    for s in shipments:
        assert _comparable(build_inspection_report(db, s, lookup)) == single[s.id], s.shipment_ref


def test_batched_report_values_are_the_right_rows(env):
    db = env.db
    s1 = _varied_world(db)[0]
    report = build_inspection_report(db, s1, BatchReportLookup(db, [s1]))
    assert report["baseline"]["detections"][0]["item_label"] == "Folding_Knife"   # first baseline
    assert report["destination"]["risk_level"] == "medium"
    assert report["baseline"]["risk_level"] == "high"                           # newest risk row
    assert float(report["destination"]["ssim_comparison"].similarity_percentage) == 80.0
    assert report["sensors"]["data_sources"] == {"real": 2, "simulated": 1}     # window only
    assert report["decisions"][0].decision == "CLEARED"                         # newest first
    events = report["sensors"]["events"]
    assert [e["in_transit_window"] for e in events] == [True, True, False]
    assert events[0]["review_status"] == "AUTHORISED"


def test_case_list_queries_do_not_grow_with_shipments(env):
    db = env.db

    def queries_for_cases():
        env.statements.clear()
        assert env.client.get("/inspections/cases").status_code == 200
        return len(env.statements)

    _varied_world(db)
    small = queries_for_cases()
    for i in range(10):                            # 10 more inspected shipments
        c = container(db, f"G{i}", device_seen=ago(seconds=5))
        s = shipment(db, f"GROW{i}", c, invoice=True)
        b = scan(db, s, STAGE_BASELINE, ago(hours=3), cont=c, detections=[("Scissor", .7, True)])
        scan(db, s, STAGE_DESTINATION, ago(hours=1), cont=c)
        _risk(db, b, "medium", 25, 100)
        sensor_event(db, s, c, ago(hours=2), severity="REVIEW", event_type="HIGH_TILT")
        reading(db, s, c, ago(hours=2))
    db.commit()
    large = queries_for_cases()
    total = db.execute(text("select count(*) from shipments")).scalar()
    assert total == 15
    assert large == small, (small, large)
    assert large < 30


def test_dashboard_and_container_status_use_few_queries(env):
    db = env.db
    _varied_world(db)
    for url, limit in (("/dashboard/summary", 40), ("/containers?include_status=true", 40)):
        env.statements.clear()
        assert env.client.get(url).status_code == 200
        assert len(env.statements) < limit, (url, len(env.statements))


def test_event_lists_skip_the_evidence_columns(env):
    db = env.db
    _varied_world(db)
    for url in ("/inspections/cases", "/dashboard/summary"):
        env.statements.clear()
        assert env.client.get(url).status_code == 200
        event_selects = [s for s in env.statements if "FROM sensor_events" in s]
        assert event_selects, url
        assert not any("reading_ids" in s or "sensor_events.readings" in s for s in event_selects), url
