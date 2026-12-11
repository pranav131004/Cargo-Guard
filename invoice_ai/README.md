# CargoGuard Invoice AI

Invoice AI extracts declared invoice information from image and PDF documents.

The default pipeline uses **PaddleOCR + Gemini + Pydantic validation**. Mistral is available as an optional alternative and is not required for the default flow.

## 1. Processing Flow

1. Validate the input file type, path and file size.
2. Extract text from images and PDFs using PaddleOCR or embedded PDF text.
3. Apply image preprocessing, including contrast enhancement, padding and resizing when needed.
4. Extract structured invoice information using Gemini.
5. Retry temporary Gemini errors and use the configured fallback model when necessary.
6. Validate invoice fields, line-item arithmetic and available financial totals.
7. Return OCR text, OCR quality, structured invoice data and validation results.

## 2. Project Structure

```text
invoice_ai/
  __init__.py
  ocr_service.py
  gemini_service.py
  mistral_service.py
  invoice_service.py
  schemas.py
  validation_service.py
  requirements.txt
  README.md
  tests/
    test_invoice_module.py
    test_pipeline_mocked.py
    test_ocr_service.py
    test_validation_edge_cases.py

benchmark_invoices.py
sample_invoices/
```

The backend also contains invoice-matching tests under:

```text
cargoguard-backend/tests/
  test_invoice_ai_matching_cases.py
```

## 3. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Main implementation language |
| PaddleOCR | Invoice text extraction |
| PyMuPDF | PDF text extraction and page rendering |
| Pillow | Image preprocessing |
| Google Gemini | Structured invoice information extraction |
| Pydantic | Data schema and validation |
| pytest | Automated testing |

## 4. Setup (Windows PowerShell)

Create and activate a virtual environment from the repository root:

```powershell
py -m venv invoice_env
.\invoice_env\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r invoice_ai/requirements.txt
```

### Pinned Dependencies

The tested dependency versions are:

| Package | Version |
|---|---:|
| PaddleOCR | 3.8.0 |
| PaddlePaddle | 3.2.0 |
| NumPy | 2.3.5 |
| Google GenAI | 3.7.0 |
| PyMuPDF | 2.2 |
| Pillow | 13.0.0 |
| Pydantic | 2.14.4 |
| python-dotenv | 1.2.4 |

NumPy 2.3.5 is retained because NumPy 1.26.4 caused compatibility problems with the PaddleOCR environment used during development.

## 5. Gemini Configuration

Set the Gemini key in the project-root `.env` file:

```env
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-3.5-flash-lite

# Optional fallback model
# GEMINI_FALLBACK_MODEL=another-supported-model

# Optional request timeout in seconds
# GEMINI_TIMEOUT_SECONDS=60
```

Do not commit `.env` or share API keys.

The Gemini service supports retries for temporary errors and fallback model handling when the primary model fails.

Mistral is optional. The default `process_invoice()` pipeline does not call Mistral.

## 6. Run Invoice Processing Independently

From the repository root:

```powershell
python -c "from invoice_ai.invoice_service import process_invoice; import json; print(json.dumps(process_invoice('sample_invoices/sample_invoice.png'), indent=2))"
```

The `process_invoice(file_path)` function returns:

- `success`
- `source_file`
- `ocr_text`
- `ocr_quality`
- `ocr_warnings`
- `invoice_data`
- `validation`

## 7. Run Automated Tests

Run the invoice AI test suite:

```powershell
.\invoice_env\Scripts\python.exe -m pytest -q invoice_ai/tests
```

Latest recorded result:

**32 tests passed in 6.05 seconds.**

The tests cover:

- Invoice schema defaults and confidence bounds.
- Financial arithmetic and reconciliation.
- Invoice validation edge cases.
- OCR image preprocessing and padding.
- Mocked end-to-end invoice processing.
- Gemini temporary errors, retries and fallback behaviour.

The mocked pipeline tests do not require real Gemini API calls.

Invoice-matching edge-case tests are maintained separately in the backend test suite.

## 8. Five-Invoice Performance Benchmark

A real processing benchmark was conducted using five sample invoices through the existing OCR + Gemini + validation pipeline.

### Benchmark Results

| Invoice | Processing time | Extracted items | Extracted total |
|---|---:|---:|---:|
| invoice_commercial.png | 110.54 s | 5 | 3531.25 |
| invoice_retail.png | 64.25 s | 2 | 152.57 |
| invoice_standard.png | 57.78 s | 3 | Not extracted |
| sample_invoice.pdf | 104.08 s | 6 | 0.00 |
| sample_invoice.png | 170.22 s | 6 | 0.00 |

### Performance Summary

| Metric | Result |
|---|---:|
| Total invoices processed | 5 |
| Successful pipeline executions | 5 |
| Failed executions | 0 |
| Average processing time | 101.37 seconds |
| Fastest processing time | 57.78 seconds |
| Slowest processing time | 170.22 seconds |

### Benchmark Observations

- All five invoices completed the processing pipeline.
- One invoice encountered a temporary Gemini HTTP 503 error, retried and ultimately succeeded.
- The retail invoice passed its source-data quality assessment.
- Other invoices required manual review because of missing fields, placeholder text or zero-valued amounts.
- Successful processing does not guarantee complete or accurate extraction of every invoice field.

These results represent one benchmark run on the development environment. Processing times may vary with network conditions and Gemini service availability.

## 9. Integration Contract for FastAPI

The existing backend should call:

```python
process_invoice(saved_file_path)
```

from its invoice upload workflow.

The invoice module does not independently create FastAPI routes, database tables or frontend pages.

It returns structured invoice information and validation results for use by the backend.

## 10. Important Limitations

- OCR and LLM extraction can miss or misread invoice information.
- Human review is required when warnings or incomplete validation results are returned.
- A model-estimated item confidence is not a calibrated probability.
- Financial validation checks arithmetic consistency; it does not prove invoice authenticity.
- Missing financial components can prevent complete reconciliation.
- Placeholder values and zero-filled amounts require verification against the original invoice.
- The module does not independently compare invoice items with X-ray detections. That is a separate integration responsibility.
- Processing time depends on OCR workload, network conditions and external AI service availability.

## 11. Security

- Keep API keys in environment variables.
- Never commit `.env` files.
- Do not expose API keys in logs, screenshots or reports.
- Retain original invoice documents for manual verification when required.
