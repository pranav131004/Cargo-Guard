"""Structured invoice extraction with Gemini and conservative fallbacks."""

import logging
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import ValidationError

from invoice_ai.schemas import InvoiceData

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

RETRIES_PER_MODEL = 2
DEFAULT_TIMEOUT_SECONDS = 60
def _get_client():
    """Create the Gemini client only when extraction is requested."""
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. "
            "Add it to the project root .env file."
        )

    try:
        timeout_seconds = int(
            os.getenv(
                "GEMINI_TIMEOUT_SECONDS",
                str(DEFAULT_TIMEOUT_SECONDS),
            )
        )

        if timeout_seconds <= 0:
            raise ValueError("Timeout must be greater than zero.")

    except ValueError as exc:
        raise RuntimeError(
            "GEMINI_TIMEOUT_SECONDS must be a positive integer."
        ) from exc

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=timeout_seconds * 1000
        ),
    )
def _get_model_names():
    primary = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "").strip()
    return [primary] + ([fallback] if fallback and fallback != primary else [])
RETRIES_PER_MODEL = 2


def is_temporary_error(error):
    """Identify API errors that may succeed when retried."""
    status_code = (
        getattr(error, "status_code", None)
        or getattr(error, "code", None)
    )

    if status_code is not None:
        try:
            if int(status_code) in (429, 500, 502, 503, 504):
                return True
        except (TypeError, ValueError):
            pass

    value = str(error).upper()

    temporary_indicators = (
        "429",
        "RESOURCE_EXHAUSTED",
        "500",
        "INTERNAL",
        "502",
        "503",
        "UNAVAILABLE",
        "504",
        "DEADLINE_EXCEEDED",
        "TIMEOUT",
        "TIMED OUT",
        "CONNECTION RESET",
        "CONNECTION ERROR",
    )

    return any(code in value for code in temporary_indicators)



def build_invoice_prompt(ocr_text: str) -> str:
    return f"""You are a careful document-understanding and invoice extraction system.
Extract the invoice represented by the OCR text below. Layouts vary; use labels, reading order, repeated row patterns and nearby values. Do not assume a fixed table format.

NON-NEGOTIABLE ACCURACY RULES
- Use only evidence present in the OCR text. Never invent, complete, or guess a value.
- A missing, unreadable, or ambiguous value must be null (for lists use an empty list only when no line items are present).
- Ignore template placeholders such as MM/DD/YYYY, [Your logo], and generic placeholder labels.
- Do not mistake PO numbers, account numbers, phone numbers, barcode digits, or customer references for invoice numbers. A clearly labeled transaction/receipt number may be the invoice_number.
- Preserve identifiers exactly, including leading zeros and letter case.
- Extract every item row. Do not omit product IDs, descriptions, model numbers, sizes, country of origin, quantities or prices just because they appear on separate OCR lines. Associate continuation lines with the correct item only when the layout/order supports it.
- Keep product_id separate from item_name and description. Keep country_of_origin separate.
- Do not turn purchase-order references (e.g. PO...) into product IDs or product descriptions.
- For receipt tables where PRICE is the extended row amount, set price_basis='line_amount', displayed_price and amount to that value. Do not calculate unit_price unless the document explicitly shows it or it is unambiguously derivable and the schema supports a clearly labeled derived value (prefer null).
- For tables with Price Per Unit and Extended Price, set unit_price and amount separately; displayed_price should represent the printed unit price.
- A quantity multiplied by unit price may be used as a consistency check, not as a replacement for a missing printed amount.
- Distinguish subtotal, tax, discount, fees, shipping and total. Explicitly printed zero is 0. Do not treat an absent component as zero.
- Extract total only if a total is explicitly printed. Never derive a missing total.
- Dates: normalize to YYYY-MM-DD only when unambiguous. Ignore date placeholders.
- Currency: infer from an explicit currency code or unmistakable symbol/context; otherwise null.
- Confidence is a model-estimated score from 0 to 1, not a calibrated probability. Use lower confidence for unclear associations; add warnings.
- Do not claim authenticity, fraud status, or document verification.

BILL TO AND SHIP TO SEPARATION RULES
- Treat Bill To (Sold To) and Ship To as two independent sections.
- Extract bill_to only from the Bill To or Sold To section.
- Extract ship_to only from the Ship To section.
- Never copy a company name, person name, or address from Bill To into Ship To.
- Never copy a company name, person name, or address from Ship To into Bill To.
- If the Ship To section contains an address but no clearly identifiable company or person name, set ship_to to null and extract only ship_to_address.
- If the Bill To section contains an address but no clearly identifiable company or person name, set bill_to to null and extract only bill_to_address.
- For side-by-side columns, associate each value with its correct heading and column. Do not assume that a value belongs to both sections.
- Do not infer a missing recipient name from the vendor name, another recipient, or nearby text.
- If the OCR layout makes the association ambiguous, use null rather than guessing.

Return only data matching the provided InvoiceData schema.

OCR TEXT (reading order may contain layout separators):
{ocr_text}
"""



def parse_gemini_response(response):
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, InvoiceData):
        return parsed
    if isinstance(parsed, dict):
        return InvoiceData.model_validate(parsed)
    text = getattr(response, "text", None)
    if not text:
        raise ValueError("Gemini returned an empty response.")
    return InvoiceData.model_validate_json(text)



def extract_invoice_data(ocr_text: str) -> InvoiceData:
    """Extract invoice data with retries and configured model fallback."""
    if not ocr_text or not ocr_text.strip():
        raise ValueError("OCR text is empty.")

    prompt = build_invoice_prompt(ocr_text)
    model_names = _get_model_names()

    if not model_names:
        raise RuntimeError("No Gemini model is configured.")

    client = _get_client()
    last_error = None

    for model_name in model_names:
        logger.info("Trying Gemini model: %s", model_name)

        for attempt in range(RETRIES_PER_MODEL):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": InvoiceData,
                        "temperature": 0.1,
                    },
                )

                try:
                    invoice_data = parse_gemini_response(response)
                except (ValidationError, ValueError, TypeError) as exc:
                    last_error = exc
                    logger.warning(
                        "Invalid structured response from Gemini model %s: %s",
                        model_name,
                        exc,
                    )
                    # Invalid output is not a transient API failure.
                    # Try the configured fallback model instead.
                    break

                logger.info(
                    "Invoice extraction successful using model: %s",
                    model_name,
                )
                return invoice_data

            except Exception as exc:
                last_error = exc

                if is_temporary_error(exc):
                    if attempt < RETRIES_PER_MODEL - 1:
                        wait_seconds = 2 ** (attempt + 1)

                        logger.warning(
                            "Temporary Gemini error using %s. "
                            "Retry %s/%s in %s seconds: %s",
                            model_name,
                            attempt + 1,
                            RETRIES_PER_MODEL - 1,
                            wait_seconds,
                            exc,
                        )
                        time.sleep(wait_seconds)
                    else:
                        logger.warning(
                            "Gemini model %s failed after %s attempts: %s",
                            model_name,
                            RETRIES_PER_MODEL,
                            exc,
                        )
                    continue

                logger.error(
                    "Permanent Gemini error using model %s: %s",
                    model_name,
                    exc,
                )
                # Do not retry a permanent error on the same model.
                break

    model_list = ", ".join(model_names)

    logger.error(
        "Invoice extraction failed for all configured models: %s",
        model_list,
    )

    raise RuntimeError(
        f"Gemini extraction failed for all configured models. "
        f"Last error: {last_error}"
    ) from last_error
