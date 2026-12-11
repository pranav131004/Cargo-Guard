from invoice_ai.validation_service import assess_invoice_quality


def get_codes(invoice):
    result = assess_invoice_quality(invoice)
    return {flag["code"] for flag in result["flags"]}


def test_zero_quantity_is_flagged():
    invoice = {
        "items": [{"item_name": "Laptop", "quantity": 0}]
    }
    assert "non_positive_quantity" in get_codes(invoice)


def test_negative_quantity_is_flagged():
    invoice = {
        "items": [{"item_name": "Laptop", "quantity": -2}]
    }
    assert "non_positive_quantity" in get_codes(invoice)


def test_negative_unit_price_is_flagged():
    invoice = {
        "items": [{"item_name": "Laptop", "unit_price": -100}]
    }
    assert "negative_unit_price" in get_codes(invoice)


def test_negative_line_amount_is_flagged():
    invoice = {
        "items": [{"item_name": "Laptop", "amount": -200}]
    }
    assert "negative_line_amount" in get_codes(invoice)


def test_missing_item_description_is_flagged():
    invoice = {
        "items": [{"quantity": 2, "amount": 100}]
    }
    assert "missing_item_description" in get_codes(invoice)


def test_duplicate_product_id_is_flagged():
    invoice = {
        "items": [
            {"product_id": "P101", "item_name": "Laptop"},
            {"product_id": "P101", "item_name": "Laptop"},
        ]
    }
    assert "possible_duplicate_item" in get_codes(invoice)


def test_invalid_invoice_date_is_flagged():
    invoice = {
        "invoice_date": "not-a-date"
    }
    assert "invalid_or_unrecognized_date" in get_codes(invoice)


def test_due_date_before_invoice_date_is_flagged():
    invoice = {
        "invoice_date": "2026-12-10",
        "due_date": "2026-12-01",
    }
    assert "due_date_before_invoice_date" in get_codes(invoice)


def test_missing_currency_is_flagged():
    invoice = {
        "subtotal": 1000,
        "total": 1000,
    }
    assert "missing_currency" in get_codes(invoice)


def test_valid_invoice_has_no_new_validation_flags():
    invoice = {
        "vendor_name": "ABC Traders",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-15",
        "currency": "INR",
        "subtotal": 1000,
        "total": 1000,
        "items": [
            {
                "item_name": "Laptop",
                "description": "Dell Laptop",
                "quantity": 1,
                "unit_price": 1000,
                "amount": 1000,
            }
        ],
    }

    codes = get_codes(invoice)

    assert "non_positive_quantity" not in codes
    assert "negative_unit_price" not in codes
    assert "negative_line_amount" not in codes
    assert "missing_item_description" not in codes
    assert "invalid_or_unrecognized_date" not in codes
    assert "due_date_before_invoice_date" not in codes
    assert "missing_currency" not in codes