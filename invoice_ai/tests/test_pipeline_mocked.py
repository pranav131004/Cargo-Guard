
"""Mocked end-to-end tests for the Invoice AI pipeline.

No real OCR model, Gemini API, or internet connection is used.
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from invoice_ai.schemas import InvoiceData
from invoice_ai import invoice_service
from invoice_ai import gemini_service
from invoice_ai import ocr_service


def sample_ocr_result(text):
    return {
        "text": text,
        "items": [],
        "quality": {
            "recognized_regions": 5,
            "confidence_regions": 5,
            "mean_confidence": 0.95,
            "low_confidence_regions": 0,
        },
        "warnings": [],
    }


def sample_invoice():
    return InvoiceData(
        invoice_number="INV-1001",
        invoice_date="2026-12-01",
        vendor_name="ABC Traders",
        currency="INR",
        items=[
            {
                "item_name": "Laptop",
                "quantity": 2,
                "unit": "pcs",
                "unit_price": 25000,
                "amount": 50000,
                "price_basis": "line_amount",
            }
        ],
        subtotal=50000,
        tax_amount=0,
        discount_amount=0,
        fees=0,
        shipping_amount=0,
        total=50000,
    )


def create_file(tmp_path, filename="invoice.png"):
    path = tmp_path / filename
    path.write_bytes(b"mock invoice document")
    return str(path)


# ---------------------------------------------------------
# H1.1 Normal invoice processing
# ---------------------------------------------------------

def test_normal_invoice_pipeline(monkeypatch, tmp_path):
    path = create_file(tmp_path)

    ocr_text = """
    ABC Traders
    Invoice Number: INV-1001
    Laptop 2 25000 50000
    Subtotal: 50000
    Total: 50000
    """

    monkeypatch.setattr(
        invoice_service,
        "extract_document",
        lambda file_path: sample_ocr_result(ocr_text),
    )

    monkeypatch.setattr(
        invoice_service,
        "extract_invoice_data",
        lambda text: sample_invoice(),
    )

    result = invoice_service.process_invoice(path)

    assert result["success"] is True
    assert result["source_file"] == "invoice.png"
    assert result["ocr_text"] == ocr_text
    assert result["invoice_data"]["invoice_number"] == "INV-1001"
    assert result["invoice_data"]["vendor_name"] == "ABC Traders"
    assert result["invoice_data"]["items"][0]["item_name"] == "Laptop"
    assert "validation" in result


# ---------------------------------------------------------
# H1.2 Gemini 503 followed by fallback-model success
# ---------------------------------------------------------

def test_gemini_503_retries_then_uses_fallback_model(monkeypatch):
    successful_response = SimpleNamespace(
        parsed={"vendor_name": "ABC Traders"},
        text=None,
    )

    generate_content = Mock(
        side_effect=[
            RuntimeError("503 UNAVAILABLE"),
            RuntimeError("503 UNAVAILABLE"),
            successful_response,
        ]
    )

    fake_client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)
    )

    monkeypatch.setattr(gemini_service, "_get_client", lambda: fake_client)
    monkeypatch.setattr(
        gemini_service,
        "_get_model_names",
        lambda: ["primary-model", "fallback-model"],
    )
    monkeypatch.setattr(gemini_service.time, "sleep", lambda seconds: None)

    result = gemini_service.extract_invoice_data(
        "ABC Traders Invoice Number INV-1001"
    )

    assert result.vendor_name == "ABC Traders"

    calls = generate_content.call_args_list
    assert len(calls) == 3
    assert calls[0].kwargs["model"] == "primary-model"
    assert calls[1].kwargs["model"] == "primary-model"
    assert calls[2].kwargs["model"] == "fallback-model"


# ---------------------------------------------------------
# H1.3 Invalid Gemini JSON
# ---------------------------------------------------------

def test_invalid_gemini_json_raises_clear_error(monkeypatch):
    invalid_response = SimpleNamespace(
        parsed=None,
        text="{ invalid invoice json",
    )

    generate_content = Mock(return_value=invalid_response)

    fake_client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)
    )

    monkeypatch.setattr(gemini_service, "_get_client", lambda: fake_client)
    monkeypatch.setattr(
        gemini_service,
        "_get_model_names",
        lambda: ["primary-model"],
    )

    with pytest.raises(RuntimeError, match="Gemini extraction failed"):
        gemini_service.extract_invoice_data(
            "ABC Traders Invoice Number INV-1001"
        )

    assert generate_content.call_count == 1


# ---------------------------------------------------------
# H1.4 Empty OCR text
# ---------------------------------------------------------

def test_empty_ocr_text_stops_pipeline(monkeypatch, tmp_path):
    path = create_file(tmp_path)

    monkeypatch.setattr(
        invoice_service,
        "extract_document",
        lambda file_path: sample_ocr_result(""),
    )

    gemini_mock = Mock()
    monkeypatch.setattr(
        invoice_service,
        "extract_invoice_data",
        gemini_mock,
    )

    with pytest.raises(
        ValueError,
        match="Could not extract readable text",
    ):
        invoice_service.process_invoice(path)

    gemini_mock.assert_not_called()


# ---------------------------------------------------------
# H1.5 Non-invoice document
# ---------------------------------------------------------

def test_non_invoice_document_is_flagged_for_review(
    monkeypatch, tmp_path
):
    path = create_file(tmp_path)

    menu_text = """
    RESTAURANT MENU
    Breakfast
    Lunch
    Dinner
    Special dishes available today
    """

    monkeypatch.setattr(
        invoice_service,
        "extract_document",
        lambda file_path: sample_ocr_result(menu_text),
    )

    monkeypatch.setattr(
        invoice_service,
        "extract_invoice_data",
        lambda text: InvoiceData(items=[]),
    )

    result = invoice_service.process_invoice(path)

    assert result["success"] is True
    assert result["validation"]["overall_status"] == "review_required"

    quality = result["validation"]["quality_assessment"]

    assert quality["review_required"] is True
    assert any(
        flag["code"] == "missing_vendor"
        for flag in quality["flags"]
    )


# ---------------------------------------------------------
# H1.6 Two-page PDF processing
# ---------------------------------------------------------

def test_two_page_pdf_pipeline(monkeypatch, tmp_path):
    path = create_file(tmp_path, "two_page_invoice.pdf")

    page_one = """
    ABC Traders
    Invoice Number: INV-2001
    Customer: XYZ Company
    Product: Laptop
    Quantity: 2
    """

    page_two = """
    Invoice Continuation
    Subtotal: 50000
    Tax: 0
    Grand Total: 50000
    """

    class FakePage:
        def __init__(self, text):
            self.text = text

        def get_text(self, mode, sort=True):
            return self.text

    class FakeDocument:
        def __init__(self):
            self.pages = [
                FakePage(page_one),
                FakePage(page_two),
            ]

        def __iter__(self):
            return iter(self.pages)

        def close(self):
            pass

    monkeypatch.setattr(
        ocr_service.pymupdf,
        "open",
        lambda file_path: FakeDocument(),
    )

    monkeypatch.setattr(
        invoice_service,
        "extract_invoice_data",
        lambda text: sample_invoice(),
    )

    result = invoice_service.process_invoice(path)

    assert result["success"] is True
    assert result["source_file"] == "two_page_invoice.pdf"

    # Both PDF pages must reach Gemini as combined OCR text.
    assert page_one.strip() in result["ocr_text"]
    assert page_two.strip() in result["ocr_text"]

    assert result["invoice_data"]["invoice_number"] == "INV-1001"


# ---------------------------------------------------------
# H2.1 Invalid JSON from primary model, fallback succeeds
# ---------------------------------------------------------

def test_invalid_json_uses_fallback_model(monkeypatch):
    invalid_response = SimpleNamespace(
        parsed=None,
        text="{ invalid invoice json",
    )

    successful_response = SimpleNamespace(
        parsed={"vendor_name": "ABC Traders"},
        text=None,
    )

    generate_content = Mock(
        side_effect=[
            invalid_response,
            successful_response,
        ]
    )

    fake_client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)
    )

    monkeypatch.setattr(gemini_service, "_get_client", lambda: fake_client)
    monkeypatch.setattr(
        gemini_service,
        "_get_model_names",
        lambda: ["primary-model", "fallback-model"],
    )

    result = gemini_service.extract_invoice_data(
        "ABC Traders Invoice Number INV-1001"
    )

    assert result.vendor_name == "ABC Traders"
    assert generate_content.call_count == 2
    assert generate_content.call_args_list[0].kwargs["model"] == "primary-model"
    assert generate_content.call_args_list[1].kwargs["model"] == "fallback-model"


# ---------------------------------------------------------
# H2.2 Permanent primary error, fallback succeeds
# ---------------------------------------------------------

def test_permanent_error_uses_fallback_without_primary_retry(
    monkeypatch,
):
    successful_response = SimpleNamespace(
        parsed={"vendor_name": "ABC Traders"},
        text=None,
    )

    generate_content = Mock(
        side_effect=[
            ValueError("Invalid API request"),
            successful_response,
        ]
    )

    fake_client = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content)
    )

    monkeypatch.setattr(gemini_service, "_get_client", lambda: fake_client)
    monkeypatch.setattr(
        gemini_service,
        "_get_model_names",
        lambda: ["primary-model", "fallback-model"],
    )

    result = gemini_service.extract_invoice_data(
        "ABC Traders Invoice Number INV-1001"
    )

    assert result.vendor_name == "ABC Traders"
    assert generate_content.call_count == 2
    assert generate_content.call_args_list[0].kwargs["model"] == "primary-model"
    assert generate_content.call_args_list[1].kwargs["model"] == "fallback-model"
