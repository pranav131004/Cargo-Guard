"""
Bridge to Gayatri's Invoice AI module (invoice_ai/ at the repo root).

- invoice_ai is imported only when an invoice file is uploaded, so the
  backend starts and its tests run without PaddleOCR / Gemini installed.
- process_invoice() is called exactly as Gayatri wrote it; her code and
  output format are not changed.
- Her items (item_name, description, quantity, unit, prices...) are turned
  into our InvoiceIn for storage and invoice matching.
"""
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.core.config import settings
from app.schemas.invoice import InvoiceIn

REPO_ROOT = Path(__file__).resolve().parents[3]  # .../Cargo Guard
SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


class InvoiceAINotAvailable(RuntimeError):
    """invoice_ai or its packages (paddleocr, google-genai) are not installed,
    or GEMINI_API_KEY is not set."""


_import_error = None  # set once if importing invoice_ai failed


def _import_process_invoice():
    global _import_error
    if _import_error is not None:
        # A failed import can leave PaddleOCR half-initialised; trying again
        # in the same process gives a confusing error, so repeat the first one.
        raise InvoiceAINotAvailable(_import_error)
    if str(REPO_ROOT) not in sys.path and (REPO_ROOT / "invoice_ai").is_dir():
        sys.path.insert(0, str(REPO_ROOT))
    # Gayatri's gemini_service reads GEMINI_API_KEY from os.environ (or the
    # repo-root .env). Also allow it in the backend .env via settings.
    if settings.gemini_api_key and not os.environ.get("GEMINI_API_KEY"):
        os.environ["GEMINI_API_KEY"] = settings.gemini_api_key
    if settings.gemini_model and not os.environ.get("GEMINI_MODEL"):
        os.environ["GEMINI_MODEL"] = settings.gemini_model
    try:
        from invoice_ai.invoice_service import process_invoice
    except Exception as exc:  # ImportError, or a broken package (e.g. numpy mismatch)
        _import_error = (
            f"Invoice AI could not be loaded ({type(exc).__name__}: {exc}). "
            "Install it with: pip install -r ../invoice_ai/requirements.txt, "
            "then restart the backend."
        )
        raise InvoiceAINotAvailable(_import_error) from exc
    return process_invoice


def run_invoice_ai(file_bytes: bytes, extension: str) -> Dict[str, Any]:
    """Write the upload to a temp file, run process_invoice, delete the file."""
    process_invoice = _import_process_invoice()
    fd, tmp_path = tempfile.mkstemp(suffix=extension)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(file_bytes)
        try:
            return process_invoice(tmp_path)
        except RuntimeError as exc:
            if "GEMINI_API_KEY" in str(exc):
                raise InvoiceAINotAvailable(str(exc)) from exc
            raise
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def _num(value):
    """Keep a non-negative number; anything else becomes None."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v >= 0 else None


def invoice_from_ai_result(result: Dict[str, Any]) -> Tuple[InvoiceIn, List[str]]:
    """
    Gayatri's process_invoice() output -> InvoiceIn. Lines with no name
    are skipped and negative or unreadable numbers are dropped; each
    such change is reported in the returned warnings.
    """
    data = result.get("invoice_data") or {}
    items, warnings = [], []
    for n, raw in enumerate(data.get("items") or [], start=1):
        if not isinstance(raw, dict):
            warnings.append(f"Line {n} skipped: not an object.")
            continue
        item = {k: v for k, v in raw.items() if v is not None}
        if not any(str(item.get(k) or "").strip() for k in ("item_name", "name", "description")):
            warnings.append(f"Line {n} skipped: no item name or description.")
            continue
        for key in ("quantity", "weight"):
            if key in item and _num(item[key]) is None:
                warnings.append(f"Line {n}: {key} '{item[key]}' is not a valid number and was ignored.")
                item.pop(key)
            elif key in item:
                item[key] = _num(item[key])
        for key, limit in (("item_name", 300), ("name", 300), ("description", 1000), ("unit", 30)):
            if key in item:
                item[key] = str(item[key])[:limit]
        items.append(item)

    invoice = InvoiceIn(
        invoice_number=data.get("invoice_number"),
        invoice_date=data.get("invoice_date"),
        items=items,
        source="ocr",
    )
    return invoice, warnings
