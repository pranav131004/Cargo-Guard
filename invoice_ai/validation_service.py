
"""Invoice financial validation and source-data quality assessment."""

import re
import statistics
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


CENT = Decimal("0.01")

PLACEHOLDER_PATTERNS = [
    r"\blorem ipsum\b",
    r"\bplaceholder\b",
    r"\byour name\b",
    r"\byour logo\b",
    r"\bmm/dd/yyyy\b",
    r"\bto be filled\b",
    r"\bexample invoice\b",
]

GENERIC_ITEM_PATTERN = re.compile(
    r"^(item|good/service)\s*#?\s*\d+$",
    re.IGNORECASE,
)


def to_decimal(value):
    if value is None or isinstance(value, bool):
        return None

    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def money(value):
    return (
        value.quantize(CENT, rounding=ROUND_HALF_UP)
        if value is not None
        else None
    )


def _check(name, actual, expected, label):
    actual = money(actual)
    expected = money(expected)
    difference = money(actual - expected)

    passed = difference == Decimal("0.00")

    return {
        "name": name,
        "status": "passed" if passed else "failed",
        "actual": float(actual),
        "expected": float(expected),
        "difference": float(difference),
        "message": label,
    }


def _parse_invoice_date(value):
    """Parse common invoice date formats; return None if unrecognized."""
    if not value:
        return None

    value = str(value).strip()

    formats = (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%m-%d-%Y",
        "%b %d, %Y",
        "%B %d, %Y",
    )

    for date_format in formats:
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue

    return None


def _duplicate_item_key(item):
    """Create a normalized key to identify possible duplicate invoice lines."""
    product_id = str(item.get("product_id") or "").strip().lower()
    item_name = str(item.get("item_name") or "").strip().lower()
    description = str(item.get("description") or "").strip().lower()

    if product_id:
        return ("product_id", product_id)

    if item_name:
        return ("item_name", item_name, description)

    return None


def assess_invoice_quality(invoice, ocr_text=""):
    """Flag suspicious source data without changing extracted values."""

    if hasattr(invoice, "model_dump"):
        invoice = invoice.model_dump()
    elif not isinstance(invoice, dict):
        invoice = vars(invoice)

    warnings = []
    review_flags = []

    source_text = str(ocr_text or "")
    searchable_text = source_text.lower()

    # Check placeholder text in the original OCR output.
    for pattern in PLACEHOLDER_PATTERNS:
        if re.search(pattern, searchable_text, re.IGNORECASE):
            review_flags.append({
                "code": "placeholder_text",
                "severity": "warning",
                "message": f"Possible template placeholder detected: {pattern}",
            })

    # Check missing vendor.
    if not invoice.get("vendor_name"):
        review_flags.append({
            "code": "missing_vendor",
            "severity": "warning",
            "message": "Vendor name was not extracted.",
        })

    # Check placeholder invoice fields.
    for field in ("invoice_number", "invoice_date", "due_date"):
        value = invoice.get(field)

        if value and re.search(
            r"^(mm/dd/yyyy|yyyy-mm-dd|dd/mm/yyyy)$",
            str(value).strip(),
            re.IGNORECASE,
        ):
            review_flags.append({
                "code": "placeholder_field",
                "severity": "warning",
                "message": f"{field} contains a template placeholder.",
            })

    items = invoice.get("items") or []
    generic_items = []
    seen_items = set()

    # Validate invoice dates.
    invoice_date = _parse_invoice_date(invoice.get("invoice_date"))
    due_date = _parse_invoice_date(invoice.get("due_date"))

    for field in ("invoice_date", "due_date"):
        value = invoice.get(field)

        if value and _parse_invoice_date(value) is None:
            review_flags.append({
                "code": "invalid_or_unrecognized_date",
                "severity": "warning",
                "message": (
                    f"{field} has an invalid or unsupported date format: "
                    f"{value}."
                ),
            })

    if invoice_date and due_date and due_date < invoice_date:
        review_flags.append({
            "code": "due_date_before_invoice_date",
            "severity": "warning",
            "message": "Due date is earlier than invoice date.",
        })

    # Check missing currency when financial values are present.
    financial_fields = (
        "subtotal",
        "tax_amount",
        "discount_amount",
        "fees",
        "shipping_amount",
        "total",
    )

    has_financial_values = any(
        invoice.get(field) is not None
        for field in financial_fields
    )

    if has_financial_values and not invoice.get("currency"):
        review_flags.append({
            "code": "missing_currency",
            "severity": "warning",
            "message": (
                "Financial values are present, but invoice currency "
                "was not extracted."
            ),
        })

    # Validate invoice items.
    for index, item in enumerate(items, start=1):
        name = str(item.get("item_name") or "").strip()
        description = str(item.get("description") or "").strip()

        # Check missing item descriptions.
        if not name and not description:
            review_flags.append({
                "code": "missing_item_description",
                "severity": "warning",
                "message": (
                    f"Item {index} has no item name or description."
                ),
            })

        # Check possible duplicate items.
        duplicate_key = _duplicate_item_key(item)

        if duplicate_key:
            if duplicate_key in seen_items:
                review_flags.append({
                    "code": "possible_duplicate_item",
                    "severity": "warning",
                    "message": (
                        f"Item {index} may duplicate an earlier invoice line."
                    ),
                })
            else:
                seen_items.add(duplicate_key)

        # Check quantity and price values.
        quantity = to_decimal(item.get("quantity"))
        unit_price = to_decimal(item.get("unit_price"))
        amount = to_decimal(item.get("amount"))

        if quantity is not None and quantity <= 0:
            review_flags.append({
                "code": "non_positive_quantity",
                "severity": "warning",
                "message": (
                    f"Item {index} has a zero or negative quantity."
                ),
            })

        if unit_price is not None and unit_price < 0:
            review_flags.append({
                "code": "negative_unit_price",
                "severity": "warning",
                "message": f"Item {index} has a negative unit price.",
            })

        if amount is not None and amount < 0:
            review_flags.append({
                "code": "negative_line_amount",
                "severity": "warning",
                "message": (
                    f"Item {index} has a negative line amount; "
                    "verify whether it is a credit or adjustment."
                ),
            })

        # Check generic item descriptions.
        if GENERIC_ITEM_PATTERN.fullmatch(name):
            generic_items.append(name)

            review_flags.append({
                "code": "generic_item_description",
                "severity": "warning",
                "message": (
                    f"Item {index} has a generic description: {name}."
                ),
            })

    # Check repeated generic item descriptions.
    if len(generic_items) > 1:
        review_flags.append({
            "code": "repeated_generic_items",
            "severity": "warning",
            "message": "Multiple generic item descriptions were detected.",
        })

    # Check whether all extracted line amounts are zero.
    amounts = [
        to_decimal(item.get("amount"))
        for item in items
    ]

    if items and all(
        amount == Decimal("0")
        for amount in amounts
    ):
        review_flags.append({
            "code": "all_zero_line_amounts",
            "severity": "warning",
            "message": (
                "All extracted line amounts are zero. "
                "Verify whether these are genuine free items "
                "or template placeholders."
            ),
        })

    # Check zero-filled placeholder money in OCR text.
    if re.search(r"\$\s*0{3,}(?:\.0{2})?", source_text):
        review_flags.append({
            "code": "placeholder_money",
            "severity": "warning",
            "message": (
                "Possible zero-filled placeholder amount detected "
                "in source text."
            ),
        })

    if review_flags:
        warnings.append(
            "Invoice source-data quality requires review; "
            "financial arithmetic checks alone do not establish authenticity."
        )

    return {
        "status": "review_required" if review_flags else "passed",
        "review_required": bool(review_flags),
        "number_of_flags": len(review_flags),
        "flags": review_flags,
        "warnings": warnings,
    }


def validate_invoice(invoice_data, ocr_text=""):
    """Validate invoice arithmetic and assess source-data quality."""

    invoice = (
        invoice_data.model_dump(mode="json")
        if hasattr(invoice_data, "model_dump")
        else invoice_data
    )

    checks = []
    warnings = []
    derived_values = []

    mismatches = 0
    items = invoice.get("items") or []
    amounts = []
    all_amounts_present = bool(items)

    # Validate individual invoice line items.
    for index, item in enumerate(items, start=1):
        quantity = to_decimal(item.get("quantity"))
        unit_price = to_decimal(item.get("unit_price"))
        amount = to_decimal(item.get("amount"))

        if amount is not None:
            amounts.append(amount)
        else:
            all_amounts_present = False

            warnings.append(
                f"Item {index}: line amount is not explicitly available; "
                "subtotal comparison may be incomplete."
            )

        if (
            quantity is not None
            and unit_price is not None
            and amount is not None
        ):
            check = _check(
                f"item_{index}_quantity_price",
                amount,
                quantity * unit_price,
                "Quantity multiplied by unit price compared with extracted line amount.",
            )

            checks.append(check)

            if check["status"] == "failed":
                mismatches += 1

                warnings.append(
                    f"Item {index}: quantity multiplied by unit price "
                    "does not match the extracted line amount."
                )

        elif (
            quantity is not None
            and unit_price is not None
            and amount is None
        ):
            derived_values.append({
                "item_index": index,
                "field": "amount",
                "value": float(money(quantity * unit_price)),
                "basis": "quantity multiplied by extracted unit price",
                "is_derived": True,
            })

            warnings.append(
                f"Item {index}: calculated line amount is a derived value, "
                "not an extracted invoice value."
            )

        elif (
            quantity not in (None, Decimal("0"))
            and amount is not None
            and item.get("price_basis") == "line_amount"
            and unit_price is None
        ):
            derived_values.append({
                "item_index": index,
                "field": "unit_price",
                "value": float(money(amount / quantity)),
                "basis": "line amount divided by quantity",
                "is_derived": True,
            })

    # Reconcile line items with subtotal.
    subtotal = to_decimal(invoice.get("subtotal"))

    if all_amounts_present and subtotal is not None:
        check = _check(
            "line_items_vs_subtotal",
            sum(amounts, Decimal("0")),
            subtotal,
            "Sum of extracted line amounts compared with extracted subtotal.",
        )

        checks.append(check)

        if check["status"] == "failed":
            mismatches += 1

            warnings.append(
                "Sum of line amounts does not match invoice subtotal."
            )

    else:
        warnings.append(
            "Line-item subtotal reconciliation skipped because "
            "the subtotal or one or more line amounts are missing."
        )

    # Reconcile grand total.
    tax = to_decimal(invoice.get("tax_amount"))
    fees = to_decimal(invoice.get("fees"))
    shipping = to_decimal(invoice.get("shipping_amount"))
    discount = to_decimal(invoice.get("discount_amount"))
    total = to_decimal(invoice.get("total"))

    if subtotal is not None and tax is not None and total is not None:
        known_sum = subtotal + tax
        missing_components = []

        if discount is not None:
            known_sum -= discount
        else:
            missing_components.append("discount")

        if fees is not None:
            known_sum += fees
        else:
            missing_components.append("fees")

        if shipping is not None:
            known_sum += shipping
        else:
            missing_components.append("shipping")

        complete_components = not missing_components

        check = _check(
            (
                "grand_total_reconciliation"
                if complete_components
                else "grand_total_available_components"
            ),
            total,
            known_sum,
            (
                "Subtotal + tax + fees + shipping - discount compared "
                "with extracted total."
                if complete_components
                else "Compared total with explicitly available "
                "financial components only."
            ),
        )

        checks.append(check)

        if check["status"] == "failed":
            mismatches += 1

            warnings.append(
                "Available financial components do not reconcile "
                "with the extracted grand total."
            )

        if missing_components:
            warnings.append(
                "Full grand-total reconciliation is unverified because "
                "these components were not extracted: "
                + ", ".join(missing_components)
                + "."
            )

    else:
        missing = [
            name
            for name, value in (
                ("subtotal", subtotal),
                ("tax", tax),
                ("total", total),
            )
            if value is None
        ]

        warnings.append(
            "Grand-total reconciliation skipped; required explicit "
            "components are missing: "
            + ", ".join(missing)
            + "."
        )

    # Include extraction warnings.
    warnings.extend(
        str(x)
        for x in (invoice.get("extraction_warnings") or [])
    )

    # Assess source-data quality when OCR text is available.
    if ocr_text and ocr_text.strip():
        quality = assess_invoice_quality(invoice_data, ocr_text)
    else:
        quality = {
            "review_required": False,
            "number_of_flags": 0,
            "flags": [],
            "warnings": [],
        }

    line_done = any(
        check["name"] == "line_items_vs_subtotal"
        for check in checks
    )

    total_done = any(
        check["name"] == "grand_total_reconciliation"
        for check in checks
    )

    complete = line_done and total_done

    if mismatches or quality["review_required"]:
        status = "review_required"
    else:
        status = "passed" if complete else "partial"

    passed_count = sum(
        check["status"] == "passed"
        for check in checks
    )

    failed_count = sum(
        check["status"] == "failed"
        for check in checks
    )

    warnings.extend(quality["warnings"])

    summary = {
        "number_of_checks": len(checks),
        "number_of_mismatches": mismatches,
        "number_of_warnings": (
            len(warnings) + quality["number_of_flags"]
        ),
        "total_checks": len(checks),
        "passed_checks": passed_count,
        "failed_checks": failed_count,
        "mismatches": mismatches,
        "warnings_count": (
            len(warnings) + quality["number_of_flags"]
        ),
        "complete_reconciliation": complete,
    }

    return {
        "overall_status": status,
        "summary": summary,
        "checks": checks,
        "derived_values": derived_values,
        "warnings": warnings,
        "quality_assessment": quality,
    }
