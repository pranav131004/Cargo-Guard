"""
Baseline vs destination detection difference.

Compares the YOLO detections of a shipment's baseline scan with those of
its destination scan, per class:

  NEWLY_DETECTED      found at destination, not in baseline
  PERSISTENT          found in both scans (count may differ)
  NO_LONGER_DETECTED  found in baseline, not at destination

These are differences between MODEL PREDICTIONS, not proof that an object
was physically added or removed. A different scan angle, alignment or a
detection error can create a false difference.
"""
from collections import defaultdict
from typing import Any, Dict, Iterable, List

NEWLY_DETECTED = "NEWLY_DETECTED"
PERSISTENT = "PERSISTENT"
NO_LONGER_DETECTED = "NO_LONGER_DETECTED"

DIFF_NOTE = (
    "These are differences between YOLO predictions on two X-rays, not proof "
    "that an object was added or removed. Scan angle, image alignment and "
    "detection errors can create false differences. The current model only "
    "knows 5 knife/scissor classes."
)


def _get(det: Any, name: str) -> Any:
    if isinstance(det, dict):
        return det[name]
    return getattr(det, name)


def _summarise(detections: Iterable[Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "max_confidence": 0.0, "is_prohibited": False}
    )
    for det in detections:
        label = str(_get(det, "item_label"))
        entry = out[label]
        entry["count"] += 1
        entry["max_confidence"] = max(entry["max_confidence"], float(_get(det, "confidence")))
        entry["is_prohibited"] = entry["is_prohibited"] or bool(_get(det, "is_prohibited"))
    return out


def compute_detection_diff(
    baseline_detections: Iterable[Any],
    destination_detections: Iterable[Any],
) -> List[Dict[str, Any]]:
    """
    One row per class seen in either scan, sorted: newly detected first,
    then persistent, then no longer detected; prohibited classes first
    inside each group. Works with detection dicts and Detection DB rows.
    """
    base = _summarise(baseline_detections)
    dest = _summarise(destination_detections)
    rows = []
    for label in sorted(set(base) | set(dest)):
        b = base.get(label)
        d = dest.get(label)
        if b and d:
            status = PERSISTENT
        elif d:
            status = NEWLY_DETECTED
        else:
            status = NO_LONGER_DETECTED
        b_count = b["count"] if b else 0
        d_count = d["count"] if d else 0
        rows.append({
            "item_label": label,
            "baseline_count": b_count,
            "destination_count": d_count,
            "count_change": d_count - b_count,
            "status": status,
            "baseline_max_confidence": round(b["max_confidence"], 3) if b else None,
            "destination_max_confidence": round(d["max_confidence"], 3) if d else None,
            "is_prohibited": bool((b and b["is_prohibited"]) or (d and d["is_prohibited"])),
        })
    order = {NEWLY_DETECTED: 0, PERSISTENT: 1, NO_LONGER_DETECTED: 2}
    rows.sort(key=lambda r: (order[r["status"]], not r["is_prohibited"], r["item_label"]))
    return rows
