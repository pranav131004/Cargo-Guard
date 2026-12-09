"""Optional Mistral invoice extraction service.

This service is not required by the default Gemini-based pipeline. It imports
and initializes the paid Mistral client only when explicitly called.
"""
import os
from dotenv import load_dotenv
from invoice_ai.schemas import InvoiceData

PROJECT_ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def extract_invoice_data(ocr_text: str) -> InvoiceData:
    if not ocr_text or not ocr_text.strip():
        raise ValueError("OCR text is empty.")

    api_key = os.getenv("MISTRAL_API_KEY")
    if not api_key:
        raise RuntimeError(
            "MISTRAL_API_KEY is not configured. Mistral is optional; "
            "the default invoice pipeline uses Gemini."
        )

    try:
        from mistralai import Mistral
    except ImportError as exc:
        raise RuntimeError(
            "Mistral SDK is not installed. Install it only if you intend to use Mistral."
        ) from exc

    prompt = f"""Extract invoice data from the OCR text.
Use only information explicitly present. Never guess missing values.
Return structured data matching InvoiceData. Keep each invoice line item separate.
Do not confuse PO numbers, account numbers or references with product IDs.

OCR TEXT:
{ocr_text}
"""
    client = Mistral(api_key=api_key)
    try:
        response = client.chat.parse(
            model=os.getenv("MISTRAL_MODEL", "mistral-small-latest"),
            messages=[
                {"role": "system", "content": "Extract invoice fields accurately. Never guess missing data."},
                {"role": "user", "content": prompt},
            ],
            response_format=InvoiceData,
        )
        parsed = response.choices[0].message.parsed
    except Exception as exc:
        raise RuntimeError(f"Mistral invoice extraction failed: {exc}") from exc

    if parsed is None:
        raise ValueError("Mistral did not return structured invoice data.")
    return parsed
