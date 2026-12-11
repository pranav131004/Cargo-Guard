
"""Dedicated edge-case tests for Invoice AI vs X-ray matching."""

from app.services.detection_merge import merge_detections, yolo_to_items
from app.services.invoice_matching_service import compare_invoice
from app.schemas.invoice import InvoiceIn

THRESHOLD = 0.5


def yolo(label, confidence):
    return {
        "item_label": label,
        "confidence": confidence,
        "bbox_x": 0.1,
        "bbox_y": 0.1,
        "bbox_width": 0.2,
        "bbox_height": 0.2,
        "is_prohibited": True,
    }


def compare(items, detections=()):
    invoice = InvoiceIn(items=items)
    converted = yolo_to_items(list(detections), THRESHOLD)
    merged = merge_detections(converted, [])
    return compare_invoice(invoice, merged, ["YOLO"])


def get_line(result, item_name):
    return next(line for line in result.lines if line.item == item_name)


def test_declared_knife_detected_by_yolo_is_matched():
    result = compare(
        [{"name": "Folding Knife", "quantity": 1}],
        [yolo("Folding_Knife", 0.91)],
    )

    line = get_line(result, "Folding Knife")

    assert line.status == "MATCHED"
    assert line.reason_code == "DETECTED_BY_YOLO"
    assert line.seen_count == 1
    assert result.undeclared == []


def test_undeclared_detected_knife_is_flagged():
    result = compare(
        [{"name": "Laptop", "quantity": 1}],
        [yolo("Folding_Knife", 0.90)],
    )

    assert len(result.undeclared) == 1
    assert result.undeclared[0].status == "UNDECLARED"
    assert result.undeclared[0].detected.name == "Folding_Knife"


def test_declared_laptop_without_detection_needs_verification():
    result = compare(
        [{"name": "Laptop", "quantity": 1}],
        [],
    )

    line = get_line(result, "Laptop")

    assert line.status == "NEEDS_VERIFICATION"
    assert line.reason_code == "NO_MODEL_FOR_CATEGORY"
    assert result.undeclared == []


def test_fewer_detected_scissors_than_declared_is_not_discrepancy():
    result = compare(
        [{"name": "Scissors", "quantity": 2}],
        [yolo("Scissor", 0.90)],
    )

    line = get_line(result, "Scissors")

    assert line.status == "MATCHED"
    assert line.seen_count == 1
    assert not any(
        discrepancy.kind == "quantity"
        and discrepancy.item == "scissors"
        for discrepancy in result.discrepancies
    )


def test_low_confidence_knife_is_review_only():
    result = compare(
        [{"name": "Knife", "quantity": 1}],
        [yolo("Folding_Knife", 0.30)],
    )

    line = get_line(result, "Knife")

    assert line.status == "NEEDS_VERIFICATION"
    assert line.reason_code == "ONLY_LOW_CONFIDENCE_DETECTION"
    assert result.undeclared == []
    assert len(result.low_confidence) == 1
    assert result.low_confidence[0].above_threshold is False
