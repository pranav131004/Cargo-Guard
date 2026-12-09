# CargoGuard Invoice AI

Invoice AI extracts declared invoice information from image and PDF documents.
The default pipeline uses PaddleOCR + Gemini + Pydantic validation. Mistral is
available as an optional alternative and is not required to run the default flow.

## Processing flow

1. Validate the input file type and path.
2. Extract text from images/PDFs using PaddleOCR or embedded PDF text.
3. Extract structured invoice fields using Gemini.
4. Validate line-item arithmetic and available invoice totals.
5. Return OCR text, OCR quality, structured invoice data and validation results.

## Project structure

```text
invoice_ai/
  __init__.py
  ocr_service.py
  gemini_service.py
  mistral_service.py       # optional
  invoice_service.py
  schemas.py
  validation_service.py
  requirements.txt
  tests/
    test_invoice_module.py
```

## Setup (Windows PowerShell)

```powershell
py -m venv invoice_env
.\invoice_env\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r invoice_ai/requirements.txt
```

Set the Gemini key in the project-root `.env` file:

```env
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
# Optional fallback model:
# GEMINI_FALLBACK_MODEL=another-supported-model
```

Do not commit `.env` or share API keys. The model name can be changed through
`GEMINI_MODEL` without editing source code.

Mistral is optional. If you intentionally use it, install the Mistral SDK and set:

```env
MISTRAL_API_KEY=your_key_here
MISTRAL_MODEL=mistral-small-latest
```

Mistral calls may incur charges. The default `process_invoice` pipeline does not
call Mistral.

## Run independently

From the directory containing the `invoice_ai` package:

```powershell
python -c "from invoice_ai.invoice_service import process_invoice; import json; print(json.dumps(process_invoice('sample_invoice.png'), indent=2))"
```

The returned dictionary contains:

- `success`
- `source_file`
- `ocr_text`
- `ocr_quality`
- `ocr_warnings`
- `invoice_data`
- `validation`

## Run unit tests

```powershell
python -m unittest discover -s invoice_ai/tests -v
```

The included tests cover schema defaults, confidence bounds, arithmetic checks,
mismatch reporting, partial financial reconciliation and derived-value handling.
They do not call external AI APIs or run PaddleOCR.

## Integration contract for FastAPI

The existing backend should call `process_invoice(saved_file_path)` from its
invoice upload endpoint. The module itself does not create FastAPI routes,
database tables or frontend pages.

Expected result shape:

```json
{
  "success": true,
  "source_file": "invoice.pdf",
  "ocr_text": "...",
  "ocr_quality": {
    "recognized_regions": 0,
    "confidence_regions": 0,
    "mean_confidence": null,
    "low_confidence_regions": 0
  },
  "ocr_warnings": [],
  "invoice_data": {
    "invoice_number": null,
    "items": [],
    "total": null,
    "extraction_warnings": []
  },
  "validation": {
    "overall_status": "partial",
    "summary": {},
    "checks": [],
    "derived_values": [],
    "warnings": []
  }
}
```

The example is illustrative; actual fields depend on what is present in the invoice.

## Important limitations

- OCR and LLM extraction can miss or misread text. Always retain the source invoice
  and allow a human to review warnings and low-confidence results.
- A model-estimated item confidence is not a calibrated probability.
- Financial validation checks arithmetic consistency; it does not prove invoice
  authenticity or detect cargo contents.
- The module does not compare invoice items with X-ray detections. That is a
  separate integration responsibility.
