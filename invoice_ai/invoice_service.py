"""Public invoice processing entry point; preserves the existing return contract."""
from pathlib import Path
import re
from invoice_ai.ocr_service import extract_document
from invoice_ai.gemini_service import extract_invoice_data
from invoice_ai.validation_service import validate_invoice


def _extract_explicit_total_from_ocr(ocr_text: str):
    """Conservative fallback: read a monetary value on a line explicitly labelled TOTAL."""
    money_pattern = re.compile(r"(?<![A-Za-z0-9])(?:\$\s*)?([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})|[0-9]+\.[0-9]{2})(?![0-9])")
    candidates = []
    for line in ocr_text.splitlines():
        if not re.search(r"\b(?:grand\s+)?total\b", line, flags=re.IGNORECASE):
            continue
        matches = money_pattern.findall(line)
        if matches:
            try:
                candidates.append(float(matches[-1].replace(",", "")))
            except ValueError:
                continue
    return candidates[-1] if candidates else None


def process_invoice(file_path: str) -> dict:
    if not file_path:
        raise ValueError("Invoice file path is required.")
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Invoice file not found: {path}")
    if not path.is_file():
        raise ValueError("Invoice path must point to a file.")
    if path.stat().st_size == 0:
        raise ValueError("Invoice file is empty.")

    ocr_result = extract_document(str(path))
    ocr_text = ocr_result["text"]
    if not ocr_text.strip():
        raise ValueError("Could not extract readable text from invoice.")

    invoice_data = extract_invoice_data(ocr_text)
    # If Gemini misses a clearly printed TOTAL, recover it only from a line explicitly
    # labelled TOTAL. This is still a source-extracted value, not a calculated total.
    if invoice_data.total is None:
        explicit_total = _extract_explicit_total_from_ocr(ocr_text)
        if explicit_total is not None:
            invoice_data.total = explicit_total
            invoice_data.extraction_warnings.append(
                "Grand total was recovered from an OCR line explicitly labelled TOTAL after structured extraction left it blank; verify against the source image."
            )
    # OCR warnings are carried into the invoice-level validation report.
    invoice_data.extraction_warnings.extend(ocr_result.get("warnings", []))
    validation_report = validate_invoice(invoice_data, ocr_text)
    return {
        "success": True,
        "source_file": path.name,
        "ocr_text": ocr_text,
        "ocr_quality": ocr_result.get("quality", {}),
        "ocr_warnings": ocr_result.get("warnings", []),
        "invoice_data": invoice_data.model_dump(mode="json"),
        "validation": validation_report,
    }
