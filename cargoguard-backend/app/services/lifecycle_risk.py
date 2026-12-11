"""
Combined lifecycle risk assessment (Step 3).

Combines all evidence about ONE shipment into one explainable verdict:
SAFE, SUSPICIOUS or MANUAL_INSPECTION.

Evidence used (only what exists for the shipment):
  - YOLO detections on the current scan (destination, else baseline)
  - invoice comparison for that scan (undeclared objects, discrepancies)
  - baseline vs destination detection difference
  - baseline vs destination SSIM comparison
  - stored sensor events in the transit window (with officer review status)

No double counting
------------------
Evidence is grouped into FACTORS. One physical object class is ONE factor:
a knife that is detected, undeclared and newly detected is a single
PROHIBITED_OBJECT factor with three supporting facts, not three scores.
Door openings form one factor, environment events one, handling events one,
tracking events one. SSIM is image-level evidence and is its own factor.

Factor levels
-------------
  HIGH    confident prohibited object that is not declared
  MEDIUM  low-confidence or declared prohibited object, prohibited object no
          longer detected, unauthorised door opening
  LOW     X-ray changed (SSIM), environment / handling / tracking events,
          invoice discrepancies
  INFO    shown for context, never changes the verdict (authorised door
          openings, items the model cannot verify, no sensor data when the
          container has no registered sensor device)
  INCOMPLETE  required evidence missing (no invoice, baseline, destination
              scan or SSIM result, or no sensor readings in the transit
              window although the container has a registered sensor device:
              "SENSOR DATA UNAVAILABLE - MANUAL REVIEW REQUIRED")

Missing sensor data is missing EVIDENCE, not a detected anomaly: it can lead
to MANUAL_INSPECTION (rule 3) but never to SUSPICIOUS on its own, and it is
never shown as normal sensor conditions. Short gaps while readings still
arrive (e.g. Wi-Fi dropouts) are DATA_GAP events, which stay LOW.

Verdict rules (first match wins)
--------------------------------
  1. Any HIGH factor                                       -> SUSPICIOUS
  2. Unauthorised door opening AND an X-ray change
     (SSIM below threshold, or an object newly / no longer
     detected)                                             -> SUSPICIOUS
  3. Any MEDIUM, LOW or INCOMPLETE factor                  -> MANUAL_INSPECTION
  4. Otherwise                                             -> SAFE

The verdict is a recommendation. The officer records the final decision.
The per-scan verdict (POST /scans/upload) is unchanged.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.services.detection_diff import NEWLY_DETECTED, NO_LONGER_DETECTED, PERSISTENT
from app.services.risk_engine import (
    VERDICT_MANUAL_INSPECTION,
    VERDICT_SAFE,
    VERDICT_SUSPICIOUS,
)

HIGH = "HIGH"
MEDIUM = "MEDIUM"
LOW = "LOW"
INFO = "INFO"
INCOMPLETE = "INCOMPLETE"
LEVEL_ORDER = {HIGH: 0, MEDIUM: 1, INCOMPLETE: 2, LOW: 3, INFO: 4}

# Check statuses for the dashboard table
OK = "OK"
REVIEW = "REVIEW"
ALERT = "ALERT"
NOT_AVAILABLE = "NOT_AVAILABLE"

DOOR_OPEN = "DOOR_OPEN"
ENVIRONMENT_EVENTS = ("TEMPERATURE_ALERT", "HUMIDITY_ALERT")
HANDLING_EVENTS = ("HIGH_TILT", "HIGH_VIBRATION")
TRACKING_EVENTS = ("DATA_GAP", "LONG_STOP")
SENSOR_DATA_UNAVAILABLE = "SENSOR DATA UNAVAILABLE - MANUAL REVIEW REQUIRED"

LIMITATIONS = [
    "YOLO (OPIXray) only recognises 5 knife/scissor classes. It cannot confirm the "
    "presence or quantity of laptops, phones, cameras or other goods; those invoice "
    "lines are 'not verified', never 'missing'.",
    "Detection differences compare model predictions on two X-rays, not physical "
    "additions or removals. Scan angle, alignment and detection errors can cause them.",
    "SSIM shows that two X-ray images differ, not what was added, removed or moved.",
    "Sensor events are evidence, not proof of tampering. A door opening may be authorised.",
    "This is a recommendation. The authorised officer records the final decision.",
]


@dataclass
class LifecycleEvidence:
    """Plain inputs, so the assessment can be tested without a database."""
    has_invoice: bool = False
    invoice_comparison: Optional[Any] = None       # InvoiceComparisonOut for the current scan
    baseline_detections: Optional[List[Dict[str, Any]]] = None     # None = no baseline scan
    destination_detections: Optional[List[Dict[str, Any]]] = None  # None = no destination scan
    ssim: Optional[Any] = None                     # ScanComparisonOut of the destination scan
    diff_rows: List[Dict[str, Any]] = field(default_factory=list)
    sensor_reading_count: int = 0
    sensor_sources: Dict[str, int] = field(default_factory=dict)   # data_source -> count
    sensor_events: List[Dict[str, Any]] = field(default_factory=list)  # in transit window
    # True if the shipment's container has a registered IoT sensor device, so
    # sensor readings were expected during transit.
    has_registered_device: bool = False
    suspicious_confidence: float = 0.5
    ssim_review_below: float = 90.0


def _g(obj: Any, name: str, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _factor(factor_id, kind, level, title, facts, modules, **extra):
    return {
        "factor_id": factor_id,
        "kind": kind,
        "level": level,
        "title": title,
        "facts": facts,
        "modules": modules,
        **extra,
    }


def _check(name, status, result, **extra):
    return {"check": name, "status": status, "result": result, **extra}


def _pct(x) -> str:
    return f"{float(x) * 100:.0f}%"


def _invoice_status_for(label: str, comparison) -> Optional[str]:
    """UNDECLARED / POSSIBLE_UNDECLARED / DECLARED / None (unknown)."""
    if comparison is None or _g(comparison, "status") != "success":
        return None
    for u in _g(comparison, "undeclared", []) or []:
        if _g(_g(u, "detected"), "name") == label:
            return _g(u, "status")
    for line in _g(comparison, "lines", []) or []:
        for ev in _g(line, "evidence", []) or []:
            if _g(ev, "name") == label and _g(line, "status") in ("MATCHED", "POSSIBLE_MATCH"):
                return "DECLARED"
    return None


def _group_prohibited(detections) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"count": 0, "max_confidence": 0.0})
    for d in detections or []:
        if not _g(d, "is_prohibited"):
            continue
        entry = out[_g(d, "item_label")]
        entry["count"] += 1
        entry["max_confidence"] = max(entry["max_confidence"], float(_g(d, "confidence")))
    return out


def assess_lifecycle(ev: LifecycleEvidence) -> Dict[str, Any]:
    factors: List[Dict[str, Any]] = []
    checks: List[Dict[str, Any]] = []

    has_base = ev.baseline_detections is not None
    has_dest = ev.destination_detections is not None
    if has_dest and has_base:
        stage = "COMPLETE"
    elif has_dest:
        stage = "DESTINATION_ONLY"
    elif has_base:
        stage = "BASELINE_ONLY"
    else:
        stage = "NO_SCANS"
    current_name = "destination" if has_dest else "baseline"
    current = ev.destination_detections if has_dest else ev.baseline_detections
    diff_by_label = {r["item_label"]: r for r in ev.diff_rows}

    # ---- Completeness ---------------------------------------------------
    if not ev.has_invoice:
        factors.append(_factor(
            "missing_invoice", "MISSING_EVIDENCE", INCOMPLETE,
            "No invoice: declared inventory is unknown",
            ["Upload the commercial invoice to compare declared goods with the X-ray."],
            ["invoice"]))
    if not has_base:
        factors.append(_factor(
            "missing_baseline", "MISSING_EVIDENCE", INCOMPLETE,
            "No baseline X-ray (BASELINE_INSPECTION)",
            ["Without a baseline, changes during transport cannot be checked."],
            ["scans"]))
    if not has_dest:
        factors.append(_factor(
            "missing_destination", "MISSING_EVIDENCE", INCOMPLETE,
            "No destination X-ray (DESTINATION_INSPECTION) yet",
            ["The assessment is provisional until the container is scanned on arrival."],
            ["scans"]))

    # ---- Prohibited objects (one factor per class) ------------------------
    prohibited_now = _group_prohibited(current)
    undeclared_prohibited = 0
    yolo_status = OK if current is not None else NOT_AVAILABLE
    for label, info in sorted(prohibited_now.items()):
        conf = info["max_confidence"]
        confident = conf >= ev.suspicious_confidence
        facts = [
            f"YOLO detected {info['count']} x {label} in the {current_name} scan "
            f"(highest confidence {_pct(conf)})"
        ]
        modules = ["yolo"]
        inv = _invoice_status_for(label, ev.invoice_comparison)
        if inv == "UNDECLARED":
            facts.append("Not declared in the invoice (UNDECLARED)")
            modules.append("invoice")
            undeclared_prohibited += 1
        elif inv == "POSSIBLE_UNDECLARED":
            facts.append("Possibly not declared in the invoice")
            modules.append("invoice")
        elif inv == "DECLARED":
            facts.append("Declared in the invoice")
            modules.append("invoice")
        elif not ev.has_invoice:
            facts.append("No invoice to compare with")
        row = diff_by_label.get(label)
        if row is not None and has_base and has_dest:
            modules.append("detection_diff")
            if row["status"] == NEWLY_DETECTED:
                facts.append("Not detected in the baseline scan (newly detected)")
            elif row["status"] == PERSISTENT:
                if row["count_change"] > 0:
                    facts.append(
                        f"Also in the baseline scan, but count rose from "
                        f"{row['baseline_count']} to {row['destination_count']}"
                    )
                else:
                    facts.append("Also detected in the baseline scan (persistent)")

        if confident and inv != "DECLARED":
            level = HIGH
        else:
            level = MEDIUM
            if not confident:
                facts.append(
                    f"Confidence below {_pct(ev.suspicious_confidence)}: an officer should check it"
                )
        yolo_status = ALERT if level == HIGH else (REVIEW if yolo_status != ALERT else yolo_status)
        factors.append(_factor(
            f"object:{label}", "PROHIBITED_OBJECT", level,
            f"Prohibited object: {label}", facts, modules,
            item_label=label, confidence=round(conf, 3),
        ))

    checks.append(_check(
        "YOLO detection", yolo_status,
        "No X-ray scan yet" if current is None else (
            ", ".join(f"{l} ({_pct(i['max_confidence'])})" for l, i in sorted(prohibited_now.items()))
            or "No supported prohibited object detected (5 OPIXray knife/scissor classes)"
        ),
        scan=current_name if current is not None else None,
    ))

    # ---- Objects no longer detected -------------------------------------
    gone = [r for r in ev.diff_rows if r["status"] == NO_LONGER_DETECTED and r["is_prohibited"]]
    for r in gone:
        factors.append(_factor(
            f"gone:{r['item_label']}", "OBJECT_NO_LONGER_DETECTED", MEDIUM,
            f"{r['item_label']} seen in baseline but not at destination",
            [
                f"Baseline: {r['baseline_count']} (confidence up to "
                f"{_pct(r['baseline_max_confidence'])}); destination: 0",
                "Could be a removal or a missed detection; check physically.",
            ],
            ["detection_diff"], item_label=r["item_label"],
        ))

    changed_rows = [r for r in ev.diff_rows if r["status"] in (NEWLY_DETECTED, NO_LONGER_DETECTED)]
    if has_base and has_dest:
        checks.append(_check(
            "Detection difference",
            REVIEW if changed_rows else OK,
            "; ".join(
                f"{r['item_label']}: {r['baseline_count']} -> {r['destination_count']} ({r['status']})"
                for r in ev.diff_rows
            ) or "No supported objects in either scan",
        ))
    else:
        checks.append(_check("Detection difference", NOT_AVAILABLE, "Needs both baseline and destination scans"))

    # ---- Invoice ----------------------------------------------------------
    comp = ev.invoice_comparison
    if not ev.has_invoice:
        checks.append(_check("Invoice verification", NOT_AVAILABLE, "No invoice uploaded"))
    elif comp is None or _g(comp, "status") != "success":
        checks.append(_check("Invoice verification", NOT_AVAILABLE,
                             "Invoice comparison not available (no scan yet or comparison failed)"))
        if current is not None:
            factors.append(_factor(
                "invoice_comparison_failed", "MISSING_EVIDENCE", INCOMPLETE,
                "Invoice comparison could not be made",
                list(_g(comp, "notes", []) or []) or ["Comparison result missing"], ["invoice"]))
    else:
        summary = _g(comp, "summary")
        not_verified = [
            _g(l, "item") for l in (_g(comp, "lines", []) or [])
            if _g(l, "status") == "NEEDS_VERIFICATION"
        ]
        discrepancies = list(_g(comp, "discrepancies", []) or [])
        other_undeclared = [
            u for u in (_g(comp, "undeclared", []) or [])
            if _g(_g(u, "detected"), "name") not in prohibited_now
        ]
        if not_verified:
            factors.append(_factor(
                "invoice_not_verified", "NOT_VERIFIED", INFO,
                f"{len(not_verified)} declared item(s) not verified by the current model",
                [f"{name}: not assessed by current YOLO (not verified)" for name in not_verified],
                ["invoice"]))
        if discrepancies:
            factors.append(_factor(
                "invoice_discrepancy", "INVOICE_DISCREPANCY", LOW,
                "Invoice discrepancy", [_g(d, "message") for d in discrepancies], ["invoice"]))
        if other_undeclared:
            factors.append(_factor(
                "invoice_other_undeclared", "UNDECLARED_ITEM", LOW,
                "Undeclared item(s) detected",
                [_g(u, "reason") for u in other_undeclared], ["invoice", "yolo"]))
        parts = []
        if undeclared_prohibited:
            parts.append(f"{undeclared_prohibited} undeclared prohibited object(s)")
        if _g(summary, "matched", 0):
            parts.append(f"{_g(summary, 'matched')} matched")
        if not_verified:
            parts.append(f"{len(not_verified)} not verified by current model")
        if discrepancies:
            parts.append(f"{len(discrepancies)} discrepancy(ies)")
        status = (
            ALERT if undeclared_prohibited
            else REVIEW if (discrepancies or other_undeclared)
            else INFO if not_verified
            else OK
        )
        checks.append(_check("Invoice verification", status, "; ".join(parts) or "All declared items matched"))

    # ---- SSIM ---------------------------------------------------------------
    ssim_changed = False
    ssim_status = _g(ev.ssim, "status")
    if has_base and has_dest:
        if ssim_status == "success":
            sim = float(_g(ev.ssim, "similarity_percentage"))
            regions = _g(ev.ssim, "changed_region_count") or 0
            source = _g(ev.ssim, "reference_source")
            ref_text = "baseline scan" if source == "baseline_scan" else f"{source} reference"
            if sim < ev.ssim_review_below:
                ssim_changed = True
                factors.append(_factor(
                    "ssim_change", "IMAGE_CHANGED", LOW,
                    "Destination X-ray differs from the baseline",
                    [
                        f"SSIM similarity {sim:.1f}% (review below {ev.ssim_review_below:g}%) "
                        f"against the {ref_text}",
                        f"{regions} changed region(s)",
                        "SSIM cannot say what was added, removed or moved.",
                    ],
                    ["ssim"]))
            checks.append(_check(
                "SSIM comparison", REVIEW if ssim_changed else OK,
                f"{sim:.1f}% similarity, {regions} changed region(s) vs {ref_text}"))
        else:
            factors.append(_factor(
                "ssim_missing", "MISSING_EVIDENCE", INCOMPLETE,
                "Baseline vs destination SSIM comparison not available",
                [_g(ev.ssim, "message") or "No SSIM result stored for the destination scan"],
                ["ssim"]))
            checks.append(_check("SSIM comparison", NOT_AVAILABLE,
                                 _g(ev.ssim, "message") or "No SSIM result"))
    else:
        checks.append(_check("SSIM comparison", NOT_AVAILABLE, "Needs both baseline and destination scans"))

    # ---- Sensor events (one factor per group) ------------------------------
    by_type: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in ev.sensor_events:
        by_type[e["event_type"]].append(e)
    doors = by_type.get(DOOR_OPEN, [])
    unauthorised = [e for e in doors if e.get("review_status") != "AUTHORISED"]
    authorised = [e for e in doors if e.get("review_status") == "AUTHORISED"]
    no_sensor = ev.sensor_reading_count == 0 and not ev.sensor_events

    def _event_fact(e):
        where = ""
        if e.get("latitude") is not None and e.get("longitude") is not None:
            where = f" at {float(e['latitude']):.4f}, {float(e['longitude']):.4f}"
        when = e["started_at"]
        when = when.isoformat() if hasattr(when, "isoformat") else str(when)
        return f"{when}{where}: {e['message']}"

    if unauthorised:
        factors.append(_factor(
            "door_unauthorised", "UNAUTHORISED_DOOR_OPENING", MEDIUM,
            f"{len(unauthorised)} unexpected container door opening(s) during transit",
            [_event_fact(e) for e in unauthorised], ["sensors"],
            event_ids=[str(e["id"]) for e in unauthorised if e.get("id")]))
    if authorised:
        factors.append(_factor(
            "door_authorised", "AUTHORISED_DOOR_OPENING", INFO,
            f"{len(authorised)} door opening(s) marked AUTHORISED by an officer",
            [_event_fact(e) for e in authorised], ["sensors"],
            event_ids=[str(e["id"]) for e in authorised if e.get("id")]))

    for group_id, kind, title, types in (
        ("environment", "ENVIRONMENT_EVENT", "Temperature / humidity outside limits", ENVIRONMENT_EVENTS),
        ("handling", "HANDLING_EVENT", "High tilt / vibration", HANDLING_EVENTS),
        ("tracking", "TRACKING_EVENT", "GPS / data gaps or long stops", TRACKING_EVENTS),
    ):
        group = [e for t in types for e in by_type.get(t, [])]
        if group:
            factors.append(_factor(
                group_id, kind, LOW, f"{title} ({len(group)} event(s))",
                [_event_fact(e) for e in group], ["sensors"],
                event_ids=[str(e["id"]) for e in group if e.get("id")]))

    if no_sensor and ev.has_registered_device:
        factors.append(_factor(
            "sensor_data_unavailable", "MISSING_EVIDENCE", INCOMPLETE,
            SENSOR_DATA_UNAVAILABLE,
            ["The container has a registered sensor device, but no sensor readings "
             "were stored for the transit period.",
             "This is missing evidence, not a detected anomaly: it does not make the "
             "shipment suspicious, and it must not be read as normal sensor conditions."],
            ["sensors"]))
    elif no_sensor:
        factors.append(_factor(
            "no_sensor_data", "NO_SENSOR_DATA", INFO,
            "No sensor readings for the transit period",
            ["In-transit monitoring is not evidenced for this shipment."], ["sensors"]))

    sources = ", ".join(f"{n} {s}" for s, n in sorted(ev.sensor_sources.items())) or "none"
    source_note = f"Readings in window: {ev.sensor_reading_count} ({sources})"

    def _sensor_check(name, types):
        if no_sensor:
            return _check(name, NOT_AVAILABLE, "No sensor readings", data_sources=source_note)
        group = [e for t in types for e in by_type.get(t, [])]
        if not group:
            return _check(name, OK, "No events", data_sources=source_note)
        return _check(name, REVIEW, f"{len(group)} event(s)", data_sources=source_note)

    if no_sensor:
        checks.append(_check("Door monitoring", NOT_AVAILABLE, "No sensor readings", data_sources=source_note))
    elif unauthorised:
        checks.append(_check("Door monitoring", ALERT,
                             f"{len(unauthorised)} unexpected opening(s)"
                             + (f", {len(authorised)} authorised" if authorised else ""),
                             data_sources=source_note))
    elif authorised:
        checks.append(_check("Door monitoring", INFO, f"{len(authorised)} authorised opening(s)",
                             data_sources=source_note))
    else:
        checks.append(_check("Door monitoring", OK, "No door opening recorded", data_sources=source_note))
    checks.append(_sensor_check("GPS / tracking", TRACKING_EVENTS))
    checks.append(_sensor_check("Temperature / humidity", ENVIRONMENT_EVENTS))
    checks.append(_sensor_check("Tilt / vibration", HANDLING_EVENTS))

    # ---- Verdict ------------------------------------------------------------
    factors.sort(key=lambda f: (LEVEL_ORDER[f["level"]], f["factor_id"]))
    levels = {f["level"] for f in factors}
    xray_change = ssim_changed or bool(changed_rows)

    if HIGH in levels:
        verdict = VERDICT_SUSPICIOUS
        rule = "1: a confident, undeclared prohibited object was detected"
    elif unauthorised and xray_change:
        verdict = VERDICT_SUSPICIOUS
        rule = "2: an unexpected door opening plus a change between the baseline and destination X-rays"
    elif levels & {MEDIUM, LOW, INCOMPLETE}:
        verdict = VERDICT_MANUAL_INSPECTION
        rule = "3: evidence needs review or is incomplete"
    else:
        verdict = VERDICT_SAFE
        rule = "4: no significant issue found in the available checks"

    reasons = [
        f["title"] for f in factors if f["level"] in (HIGH, MEDIUM, LOW, INCOMPLETE)
    ] or ["No significant issue found in the available checks"]

    action = {
        VERDICT_SAFE: "Proceed to normal clearance (officer decision required)",
        VERDICT_SUSPICIOUS: "Hold for investigation - manual inspection required",
        VERDICT_MANUAL_INSPECTION: "Physical inspection recommended - evidence incomplete or uncertain",
    }[verdict]

    return {
        "verdict": verdict,
        "suggested_action": action,
        "decision_rule": rule,
        "assessment_stage": stage,
        "reasons": reasons,
        "factors": factors,
        "checks": checks,
        "limitations": LIMITATIONS,
    }
