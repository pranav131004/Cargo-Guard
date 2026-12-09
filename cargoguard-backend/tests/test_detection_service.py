"""
Unit tests for the YOLO detection service.

They check box conversion, label mapping and error handling without the real
weights. An optional test runs the real model when YOLO_TEST_WEIGHTS is set:
    set YOLO_TEST_WEIGHTS=C:\\CargoGuard_models\\yolo_copy.pt
    set YOLO_TEST_IMAGE=C:\\path\\to\\opixray_test_image.jpg
    python -m pytest tests -v
"""
import os

import cv2
import numpy as np
import pytest

from app.core.config import settings
from app.services import detection_service as ds


# ---------- helpers: a tiny stand-in for Ultralytics' Results ----------

class _Boxes:
    def __init__(self, xyxy, conf, cls):
        self.xyxy = np.array(xyxy, dtype=float).reshape(-1, 4)
        self.conf = np.array(conf, dtype=float)
        self.cls = np.array(cls, dtype=float)

    def __len__(self):
        return len(self.conf)


class _Result:
    def __init__(self, boxes, names):
        self.boxes = boxes
        self.names = names


NAMES = {0: "Folding_Knife", 1: "Multi-tool_Knife", 2: "Scissor", 3: "Straight_Knife", 4: "Utility_Knife"}


def _png_bytes(w=200, h=100):
    ok, buf = cv2.imencode(".png", np.zeros((h, w, 3), dtype=np.uint8))
    assert ok
    return buf.tobytes()


@pytest.fixture(autouse=True)
def _reset_model():
    ds.reset_model_cache()
    yield
    ds.reset_model_cache()


# ---------- box format ----------

def test_box_is_top_left_normalized():
    # 200x100 image, box from (50,20) to (150,60)
    box = ds._box_to_top_left_normalized(50, 20, 150, 60, 200, 100)
    assert box == {"bbox_x": 0.25, "bbox_y": 0.2, "bbox_width": 0.5, "bbox_height": 0.4}


def test_center_xywh_converts_to_top_left():
    # centre (0.5, 0.4), size 0.5 x 0.4  ->  top-left (0.25, 0.2)
    box = ds.center_xywh_to_top_left(0.5, 0.4, 0.5, 0.4)
    assert box == {"bbox_x": 0.25, "bbox_y": 0.2, "bbox_width": 0.5, "bbox_height": 0.4}


def test_box_is_clipped_to_image():
    box = ds._box_to_top_left_normalized(-10, -5, 250, 120, 200, 100)
    assert box == {"bbox_x": 0.0, "bbox_y": 0.0, "bbox_width": 1.0, "bbox_height": 1.0}


# ---------- result conversion and labels ----------

def test_results_to_detections_shape_and_labels():
    result = _Result(_Boxes([[50, 20, 150, 60], [0, 0, 20, 10]], [0.6, 0.9], [2, 0]), NAMES)
    dets = ds.results_to_detections(result, 200, 100)

    assert [d["item_label"] for d in dets] == ["Folding_Knife", "Scissor"]  # sorted by confidence
    assert set(dets[0].keys()) == {
        "item_label", "confidence", "bbox_x", "bbox_y", "bbox_width", "bbox_height", "is_prohibited",
    }
    assert all(d["is_prohibited"] for d in dets)
    scissor = dets[1]
    assert scissor["bbox_x"] == 0.25 and scissor["bbox_width"] == 0.5
    assert scissor["confidence"] == 0.6


def test_no_boxes_returns_empty_list():
    result = _Result(_Boxes([], [], []), NAMES)
    assert ds.results_to_detections(result, 200, 100) == []


@pytest.mark.parametrize("raw,expected", [
    ("Folding_Knife", "Folding_Knife"),
    ("folding knife", "Folding_Knife"),
    ("Multi_tool_Knife", "Multi-tool_Knife"),
    ("scissors", "Scissor"),
    ("utility-knife", "Utility_Knife"),
    ("laptop", "laptop"),
])
def test_map_class_name(raw, expected):
    assert ds.map_class_name(raw) == expected


def test_unknown_class_is_not_prohibited():
    result = _Result(_Boxes([[0, 0, 10, 10]], [0.8], [0]), {0: "laptop"})
    (det,) = ds.results_to_detections(result, 100, 100)
    assert det["item_label"] == "laptop"
    assert det["is_prohibited"] is False


# ---------- errors ----------

def test_invalid_image_raises():
    with pytest.raises(ds.InvalidImageError):
        ds.run_detection(b"this is not an image")
    with pytest.raises(ds.InvalidImageError):
        ds.run_detection(b"")


def test_missing_weights_path_gives_clear_error(monkeypatch):
    monkeypatch.setattr(settings, "yolo_model_path", "")
    with pytest.raises(ds.ModelNotAvailableError, match="YOLO_MODEL_PATH is not set"):
        ds.run_detection(_png_bytes())


def test_weights_file_not_found_gives_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "yolo_model_path", str(tmp_path / "missing.pt"))
    with pytest.raises(ds.ModelNotAvailableError, match="not found"):
        ds.run_detection(_png_bytes())


def test_risk_engine_accepts_yolo_output():
    from app.services.risk_engine import assess_risk

    result = _Result(_Boxes([[50, 20, 150, 60]], [0.9], [3]), NAMES)
    dets = ds.results_to_detections(result, 200, 100)
    level, score, reasons, _ = assess_risk(dets, "Electronics", 10.0)
    assert score >= 40
    assert "Straight_Knife" in reasons[0]


# ---------- optional: real weights ----------

@pytest.mark.skipif(not os.environ.get("YOLO_TEST_WEIGHTS"), reason="set YOLO_TEST_WEIGHTS to run with real weights")
def test_real_model_runs(monkeypatch):
    monkeypatch.setattr(settings, "yolo_model_path", os.environ["YOLO_TEST_WEIGHTS"])
    image_path = os.environ.get("YOLO_TEST_IMAGE")
    data = open(image_path, "rb").read() if image_path else _png_bytes(640, 640)

    dets = ds.run_detection(data)
    print(f"\n{len(dets)} detection(s):")
    for d in dets:
        print(f"  {d['item_label']:<18} conf={d['confidence']:.2f} "
              f"x={d['bbox_x']} y={d['bbox_y']} w={d['bbox_width']} h={d['bbox_height']}")
        assert 0 <= d["bbox_x"] <= 1 and 0 <= d["bbox_y"] <= 1
        assert d["bbox_x"] + d["bbox_width"] <= 1.0001
        assert d["bbox_y"] + d["bbox_height"] <= 1.0001
