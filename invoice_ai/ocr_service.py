"""Layout-aware OCR for image and PDF invoices using PaddleOCR."""
from pathlib import Path
import json
import statistics
import tempfile
from typing import Any

import pymupdf
from paddleocr import PaddleOCR
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
_ocr_engine = None


def get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        _ocr_engine = PaddleOCR(
            lang="en",
            use_textline_orientation=True,
            enable_mkldnn=False
        )
    return _ocr_engine


def _json_data(result: Any) -> dict:
    data = getattr(result, "json", None)
    if callable(data):
        data = data()
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError:
            return {}
    if not isinstance(data, dict):
        return {}
    data = data.get("res", data)
    return data if isinstance(data, dict) else {}


def _box_coordinates(box):
    try:
        if box is None:
            return None
        if len(box) == 4 and not isinstance(box[0], (list, tuple)):
            x1, y1, x2, y2 = map(float, box)
            return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
        points = [(float(p[0]), float(p[1])) for p in box]
        if not points:
            return None
        xs, ys = zip(*points)
        return min(xs), min(ys), max(xs), max(ys)
    except (TypeError, ValueError, IndexError):
        return None


def run_paddle_ocr(image_path: str) -> list[dict]:
    """Return every recognized text item; missing geometry never drops text."""
    output = []
    for page_index, result in enumerate(get_ocr_engine().predict(input=image_path)):
        data = _json_data(result)
        texts = data.get("rec_texts") or []
        boxes = data.get("rec_boxes")
        if boxes is None:
            boxes = data.get("rec_polys")
        scores = data.get("rec_scores") or []
        for i, raw_text in enumerate(texts):
            text = str(raw_text).strip() if raw_text is not None else ""
            if not text:
                continue
            box = boxes[i] if isinstance(boxes, (list, tuple)) and i < len(boxes) else None
            score = scores[i] if isinstance(scores, (list, tuple)) and i < len(scores) else None
            try:
                score = float(score) if score is not None else None
            except (TypeError, ValueError):
                score = None
            output.append({"text": text, "box": _box_coordinates(box), "confidence": score, "page": page_index + 1})
    return output


def _group_items(items: list[dict]) -> list[str]:
    """Group by vertical overlap/center while retaining unlocated OCR text."""
    located, unlocated = [], []
    for item in items:
        if item.get("box") is None:
            unlocated.append(item)
            continue
        x1, y1, x2, y2 = item["box"]
        located.append({**item, "cx": (x1 + x2) / 2, "cy": (y1 + y2) / 2, "height": max(1.0, y2-y1)})

    if not located:
        return [x["text"] for x in items]

    median_h = statistics.median(x["height"] for x in located)
    tolerance = max(4.0, median_h * 0.55)
    located.sort(key=lambda x: (x["page"], x["cy"], x["cx"]))
    rows = []
    for item in located:
        candidates = [r for r in rows if r[0]["page"] == item["page"]]
        best = min(candidates, key=lambda r: abs(statistics.mean(x["cy"] for x in r)-item["cy"]), default=None)
        if best is not None and abs(statistics.mean(x["cy"] for x in best)-item["cy"]) <= tolerance:
            best.append(item)
        else:
            rows.append([item])
    lines = []
    for row in sorted(rows, key=lambda r: (r[0]["page"], statistics.mean(x["cy"] for x in r))):
        row.sort(key=lambda x: x["cx"])
        lines.append(" | ".join(x["text"] for x in row))
    # Keep any text with no valid geometry rather than silently discarding it.
    lines.extend(x["text"] for x in unlocated)
    return lines


def group_text_by_rows(texts, boxes):
    """Backward-compatible helper retained for existing callers/tests."""
    items = []
    for i, text in enumerate(texts or []):
        box = boxes[i] if boxes is not None and i < len(boxes) else None
        items.append({"text": str(text), "box": _box_coordinates(box), "confidence": None, "page": 1})
    return _group_items(items)


OCR_IMAGE_PADDING = 20


def _preprocess(image_path: str) -> str:
    with Image.open(image_path) as source:
        image = ImageOps.grayscale(source)
        image = ImageOps.autocontrast(image)
        image = ImageEnhance.Contrast(image).enhance(1.35)

        # Add a white border so text near image edges has some space.
        image = ImageOps.expand(
            image,
            border=OCR_IMAGE_PADDING,
            fill=255
        )

        image = image.resize(
            (image.width * 2, image.height * 2),
            Image.Resampling.LANCZOS
        )
        image = image.filter(ImageFilter.SHARPEN)

        temp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        path = temp.name
        temp.close()

        image.save(path)
        return path

def _image_result(path: str) -> dict:
    primary = run_paddle_ocr(path)
    text = "\n".join(_group_items(primary)).strip()
    # Retry on weak/short output, but never replace a more complete result blindly.
    if len(text) < 100 or len(primary) < 8:
        enhanced_path = None
        try:
            enhanced_path = _preprocess(path)
            secondary = run_paddle_ocr(enhanced_path)
            secondary_text = "\n".join(_group_items(secondary)).strip()
            if len(secondary_text) > len(text) and len(secondary) >= len(primary):
                primary, text = secondary, secondary_text
        finally:
            if enhanced_path:
                Path(enhanced_path).unlink(missing_ok=True)
    scores = [x["confidence"] for x in primary if x.get("confidence") is not None]
    low = sum(1 for s in scores if s < 0.70)
    warnings = []
    if not scores:
        warnings.append("OCR engine did not provide recognition confidence scores.")
    elif low:
        warnings.append(f"{low} OCR text region(s) have confidence below 0.70; verify them against the source document.")
    return {"text": text, "items": primary, "quality": {"recognized_regions": len(primary), "confidence_regions": len(scores), "mean_confidence": round(statistics.mean(scores), 4) if scores else None, "low_confidence_regions": low}, "warnings": warnings}


def extract_document(file_path: str) -> dict:
    path = Path(file_path)
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported invoice file type: {path.suffix}")
    if not path.exists():
        raise FileNotFoundError(path)
    if not path.is_file():
        raise ValueError("Invoice path must point to a file.")
    if path.stat().st_size == 0:
        raise ValueError("Invoice file is empty.")

    if path.suffix.lower() != ".pdf":
        result = _image_result(str(path))
        if not result["text"]:
            raise ValueError("No readable text found in the invoice image.")
        return result

    pages_text, all_items, warnings = [], [], []
    document = pymupdf.open(str(path))
    try:
        for page_number, page in enumerate(document, start=1):
            digital_text = page.get_text("text", sort=True).strip()
            # Embedded text is used only when it contains a meaningful amount of text.
            if len(digital_text) >= 40:
                pages_text.append(digital_text)
                all_items.append({"text": digital_text, "box": None, "confidence": None, "page": page_number, "source": "pdf_text"})
            else:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                temp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
                temp_path = temp.name
                temp.close()
                try:
                    pix.save(temp_path)
                    result = _image_result(temp_path)
                    pages_text.append(result["text"])
                    all_items.extend({**x, "page": page_number, "source": "ocr"} for x in result["items"])
                    warnings.extend(result["warnings"])
                finally:
                    Path(temp_path).unlink(missing_ok=True)
    finally:
        document.close()
    text = "\n\n".join(x for x in pages_text if x).strip()
    if not text:
        raise ValueError("No readable text found in the PDF invoice.")
    scores = [
        float(item["confidence"])
        for item in all_items
        if item.get("confidence") is not None
    ]
    low = sum(score < 0.70 for score in scores)
    if not scores:
        warnings.append("PDF OCR did not provide confidence scores; digitally embedded PDF text has no OCR confidence.")
    elif low:
        warnings.append(f"{low} OCR text region(s) have confidence below 0.70; verify them against the source document.")
    return {
        "text": text,
        "items": all_items,
        "quality": {
            "recognized_regions": len(all_items),
            "confidence_regions": len(scores),
            "mean_confidence": round(statistics.mean(scores), 4) if scores else None,
            "low_confidence_regions": low,
        },
        "warnings": warnings,
    }


def extract_text(file_path: str) -> str:
    """Backward-compatible text-only extraction function."""
    return extract_document(file_path)["text"]
