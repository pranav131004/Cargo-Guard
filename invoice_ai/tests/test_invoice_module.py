import unittest
from unittest.mock import patch

from invoice_ai.schemas import InvoiceData, InvoiceItem
from invoice_ai.validation_service import (
    validate_invoice,
    to_decimal,
    assess_invoice_quality,
)


class SchemaTests(unittest.TestCase):
    def test_invoice_defaults(self):
        invoice = InvoiceData()
        self.assertEqual(invoice.items, [])
        self.assertIsNone(invoice.total)

    def test_item_confidence_bounds(self):
        with self.assertRaises(Exception):
            InvoiceItem(item_name="Box", confidence=1.5)


class ValidationTests(unittest.TestCase):
    def test_line_amount_matches_quantity_times_unit_price(self):
        invoice = InvoiceData(
            items=[InvoiceItem(item_name="Box", quantity=2, unit_price=10, amount=20)],
            subtotal=20,
            tax_amount=0,
            discount_amount=0,
            fees=0,
            shipping_amount=0,
            total=20,
        )
        report = validate_invoice(invoice)
        self.assertEqual(report["overall_status"], "passed")
        self.assertEqual(report["summary"]["number_of_mismatches"], 0)

    def test_mismatch_requires_review(self):
        invoice = InvoiceData(
            items=[InvoiceItem(item_name="Box", quantity=2, unit_price=10, amount=25)],
            subtotal=25,
            tax_amount=0,
            discount_amount=0,
            fees=0,
            shipping_amount=0,
            total=25,
        )
        report = validate_invoice(invoice)
        self.assertEqual(report["overall_status"], "review_required")
        self.assertGreater(report["summary"]["number_of_mismatches"], 0)

    def test_missing_discount_is_partial_not_assumed_zero(self):
        invoice = InvoiceData(
            subtotal=100, tax_amount=10, total=110,
            items=[InvoiceItem(item_name="Box", quantity=1, amount=100)]
        )
        report = validate_invoice(invoice)
        total_check = next(
            c for c in report["checks"]
            if c["name"] == "grand_total_available_components"
        )
        self.assertEqual(total_check["status"], "passed")
        self.assertIn("discount", " ".join(report["warnings"]))
        self.assertEqual(report["overall_status"], "partial")

    def test_derived_values_are_not_written_back_as_extracted(self):
        invoice = InvoiceData(
            items=[InvoiceItem(item_name="Box", quantity=3, unit_price=4, amount=None)]
        )
        report = validate_invoice(invoice)
        self.assertEqual(report["derived_values"][0]["field"], "amount")
        self.assertIsNone(invoice.items[0].amount)

    def test_to_decimal_rejects_boolean(self):
        self.assertIsNone(to_decimal(True))

class InvoiceQualityTests(unittest.TestCase):

    def test_placeholder_text_requires_review(self):
        invoice = {"vendor_name": "ABC Company", "items": []}

        result = assess_invoice_quality(
            invoice, "Invoice Date: MM/DD/YYYY"
        )

        self.assertTrue(result["review_required"])
        self.assertIn(
            "placeholder_text",
            [flag["code"] for flag in result["flags"]]
        )

    def test_missing_vendor_requires_review(self):
        invoice = {"vendor_name": None, "items": []}

        result = assess_invoice_quality(invoice)

        self.assertTrue(result["review_required"])
        self.assertIn(
            "missing_vendor",
            [flag["code"] for flag in result["flags"]]
        )

    def test_generic_item_name_requires_review(self):
        invoice = {
            "vendor_name": "ABC Company",
            "items": [
                {"item_name": "Item 1", "amount": 100}
            ]
        }

        result = assess_invoice_quality(invoice)

        self.assertIn(
            "generic_item_description",
            [flag["code"] for flag in result["flags"]]
        )

    def test_repeated_generic_items_are_detected(self):
        invoice = {
            "vendor_name": "ABC Company",
            "items": [
                {"item_name": "Item 1", "amount": 0},
                {"item_name": "Item 2", "amount": 0},
            ]
        }

        result = assess_invoice_quality(invoice)

        codes = [flag["code"] for flag in result["flags"]]

        self.assertIn("repeated_generic_items", codes)
        self.assertIn("all_zero_line_amounts", codes)

    def test_zero_filled_placeholder_money_is_detected(self):
        invoice = {"vendor_name": "ABC Company", "items": []}

        result = assess_invoice_quality(
            invoice, "Grand Total: $00000.00"
        )

        self.assertIn(
            "placeholder_money",
            [flag["code"] for flag in result["flags"]]
        )

    def test_normal_invoice_passes_quality_assessment(self):
        invoice = {
            "vendor_name": "ABC Company",
            "invoice_number": "INV-1001",
            "items": [
                {"item_name": "Laptop", "amount": 50000}
            ]
        }

        result = assess_invoice_quality(
            invoice, "Invoice INV-1001 ABC Company Laptop"
        )

        self.assertFalse(result["review_required"])
        self.assertEqual(result["number_of_flags"], 0)
        self.assertEqual(result["status"], "passed")

if __name__ == "__main__":
    unittest.main()
