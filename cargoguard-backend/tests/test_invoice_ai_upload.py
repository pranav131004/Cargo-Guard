"""
Gayatri's Invoice AI connected to the backend.

UNIT TESTS WITH A MOCK process_invoice(): no OCR and no Gemini call is
made. The fake result below has exactly the shape her process_invoice()
returns (success, source_file, ocr_text, ocr_quality, ocr_warnings,
invoice_data, validation).
"""
import uuid
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.deps import get_current_officer
from app.database import get_db
from app.models.models import Detection, Scan, ShipmentInvoice
from app.routers import scans, shipments
from app.schemas.invoice import InvoiceIn
from app.services import invoice_ai_adapter
from app.services.invoice_ai_adapter import InvoiceAINotAvailable, invoice_from_ai_result
from app.services.invoice_store import compare_scan_with_invoice
from tests.test_invoice_matching import _SHIPMENT, FakeDB, yolo

AI_RESULT = {
    "success": True,
    "source_file": "tmp123.png",
    "ocr_text": "INVOICE INV-77 ...",
    "ocr_quality": {"recognized_regions": 40, "confidence_regions": 40,
                    "mean_confidence": 0.94, "low_confidence_regions": 1},
    "ocr_warnings": [],
    "invoice_data": {
        "invoice_number": "INV-77", "invoice_date": "2026-11-30", "vendor_name": "Acme Exports",
        "currency": "USD", "total": 1530.0, "extraction_warnings": [],
        "items": [
            {"product_id": "LT-14", "item_name": "Laptop", "description": "14 inch, 8GB",
             "quantity": 2, "unit": "pcs", "unit_price": 700, "amount": 1400, "confidence": 0.93},
            {"product_id": None, "item_name": "Folding knife", "description": None,
             "quantity": 1, "unit": "pcs", "amount": 30, "confidence": 0.9},
            {"item_name": None, "description": "Cotton T-shirts size M",
             "quantity": 10, "unit": "pcs", "amount": 100, "confidence": 0.88},
            {"item_name": "Gift wrap", "quantity": -1, "unit": "pcs"},
            {"item_name": None, "description": None, "amount": 5},
        ],
    },
    "validation": {"overall_status": "partial", "summary": {"number_of_mismatches": 0},
                   "checks": [], "derived_values": {}, "warnings": ["Tax not printed"],
                   "quality_assessment": {"review_flags": []}},
}


def _client(monkeypatch, fake_result=AI_RESULT, error=None):
    db = FakeDB()
    db.rows[ShipmentInvoice] = []
    app = FastAPI()
    app.include_router(shipments.router)
    app.include_router(scans.router)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_officer] = lambda: MagicMock(id=uuid.uuid4())
    calls = {}

    def fake_run(data, ext):
        calls["ext"], calls["bytes"] = ext, data
        if error:
            raise error
        return fake_result

    monkeypatch.setattr(shipments, "run_invoice_ai", fake_run)
    monkeypatch.setattr(shipments, "upload_file", lambda data, name, content_type=None: f"xray-scans/{name}")
    return TestClient(app), db, calls


def _upload(client, name="invoice.png", data=b"\x89PNG-fake"):
    return client.post(f"/shipments/{_SHIPMENT.id}/invoice/upload",
                       files={"file": (name, data, "image/png")})


def test_item_name_is_used_for_matching():
    inv = InvoiceIn(items=[{"item_name": "Folding knife", "description": "steel", "quantity": 1},
                           {"item_name": "Model X-200", "description": "Mobile phone 128GB"}])
    r = compare_scan_with_invoice(inv, [yolo("Folding_Knife", 0.9)])
    assert r.lines[0].item == "Folding knife" and r.lines[0].status == "MATCHED"
    # unknown name, but the description says what it is
    assert r.lines[1].canonical_name == "phone"
    assert r.lines[1].reason_code == "NO_MODEL_FOR_CATEGORY"


def test_quantity_unit_is_not_a_weight_unit():
    inv = InvoiceIn(items=[{"item_name": "Laptop", "quantity": 2, "unit": "pcs", "weight": 3}])
    assert inv.items[0].weight_unit_or_default == "kg"
    inv2 = InvoiceIn(items=[{"item_name": "Rice", "weight": 500, "unit": "g"}])
    assert inv2.items[0].weight_unit_or_default == "g"


def test_ai_result_to_invoice_cleans_bad_lines():
    invoice, warnings = invoice_from_ai_result(AI_RESULT)
    assert invoice.source == "ocr" and invoice.invoice_number == "INV-77"
    assert [i.label for i in invoice.items] == ["Laptop", "Folding knife",
                                                "Cotton T-shirts size M", "Gift wrap"]
    assert invoice.items[3].quantity is None          # -1 dropped
    assert invoice.items[0].model_extra["unit_price"] == 700   # extra fields kept
    assert any("Line 4: quantity" in w for w in warnings)
    assert any("Line 5 skipped" in w for w in warnings)


def test_upload_saves_invoice_and_returns_validation(monkeypatch):
    client, db, calls = _client(monkeypatch)
    res = _upload(client)
    assert res.status_code == 200, res.text
    body = res.json()
    assert calls["ext"] == ".png" and calls["bytes"] == b"\x89PNG-fake"
    assert body["extraction"]["validation"]["overall_status"] == "partial"
    assert body["extraction"]["invoice_data"]["vendor_name"] == "Acme Exports"
    assert body["invoice"]["source"] == "ocr" and len(body["invoice"]["items"]) == 4
    assert body["document_path"].startswith("xray-scans/invoice-")
    assert _SHIPMENT.document_path == body["document_path"]
    assert len(body["item_warnings"]) == 2

    # Same storage as PUT /invoice: GET returns it and the scan comparison uses it
    assert client.get(f"/shipments/{_SHIPMENT.id}/invoice").json()["invoice_number"] == "INV-77"
    scan = Scan(id=uuid.uuid4(), shipment_id=_SHIPMENT.id, image_path="x.jpg", status="completed")
    db.rows[Scan] = [scan]
    db.rows[Detection] = [Detection(id=uuid.uuid4(), scan_id=scan.id, **yolo("Folding_Knife", 0.9))]
    comp = client.get(f"/scans/{scan.id}/comparison").json()
    status = {l["item"]: l["status"] for l in comp["lines"]}
    assert status["Folding knife"] == "MATCHED"
    assert status["Laptop"] == "NEEDS_VERIFICATION"
    assert status["Cotton T-shirts size M"] == "NEEDS_VERIFICATION"
    assert comp["undeclared"] == []


def test_upload_rejects_unsupported_file_type(monkeypatch):
    client, _, calls = _client(monkeypatch)
    res = _upload(client, name="invoice.docx")
    assert res.status_code == 400 and calls == {}


def test_upload_rejects_empty_file(monkeypatch):
    client, _, calls = _client(monkeypatch)
    assert _upload(client, data=b"").status_code == 400 and calls == {}


def test_upload_unreadable_invoice_saves_nothing(monkeypatch):
    client, db, _ = _client(monkeypatch, error=ValueError("Could not extract readable text from invoice."))
    res = _upload(client)
    assert res.status_code == 422 and "readable text" in res.json()["detail"]
    assert db.rows[ShipmentInvoice] == []


def test_upload_without_gemini_key_is_503(monkeypatch):
    client, db, _ = _client(monkeypatch, error=InvoiceAINotAvailable("GEMINI_API_KEY is not configured."))
    res = _upload(client)
    assert res.status_code == 503 and db.rows[ShipmentInvoice] == []


def test_missing_invoice_ai_packages_give_clear_error(monkeypatch):
    """Real import path: when paddleocr is not installed, the error says how to install it."""
    def no_module():
        raise InvoiceAINotAvailable("Invoice AI is not installed (No module named 'paddleocr').")
    monkeypatch.setattr(invoice_ai_adapter, "_import_process_invoice", no_module)
    try:
        invoice_ai_adapter.run_invoice_ai(b"x", ".png")
        assert False, "should raise"
    except InvoiceAINotAvailable as exc:
        assert "not installed" in str(exc)


def test_failed_import_is_remembered(monkeypatch):
    """After a failed import, later uploads get the same clear message (restart needed)."""
    monkeypatch.setattr(invoice_ai_adapter, "_import_error", "Invoice AI could not be loaded (x). ... then restart the backend.")
    try:
        invoice_ai_adapter.run_invoice_ai(b"x", ".png")
        assert False, "should raise"
    except InvoiceAINotAvailable as exc:
        assert "restart the backend" in str(exc)


def test_clothing_words_from_real_sample_invoice():
    from app.services.item_categories import canonical_category
    assert canonical_category("Classic Tee - Black (M)") == "clothing"
    assert canonical_category("Slim Jeans - Blue (32)") == "clothing"
