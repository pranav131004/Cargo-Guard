
import time
import json
from pathlib import Path
from invoice_ai.invoice_service import process_invoice

SAMPLE_DIR = Path("sample_invoices")
RESULTS_FILE = Path("invoice_benchmark_results.json")

results = []

for invoice_path in sorted(SAMPLE_DIR.iterdir()):
    if invoice_path.suffix.lower() not in {
        ".png", ".jpg", ".jpeg", ".pdf", ".tif", ".tiff", ".bmp"
    }:
        continue

    print(f"\nProcessing: {invoice_path.name}")
    start_time = time.perf_counter()

    try:
        result = process_invoice(str(invoice_path))
        elapsed = round(time.perf_counter() - start_time, 2)

        invoice_data = result.get("invoice_data", {})
        validation = result.get("validation", {})

        record = {
            "file": invoice_path.name,
            "success": result.get("success", False),
            "processing_time_seconds": elapsed,
            "vendor_name": invoice_data.get("vendor_name"),
            "invoice_number": invoice_data.get("invoice_number"),
            "item_count": len(invoice_data.get("items", [])),
            "total": invoice_data.get("total"),
            "ocr_quality": result.get("ocr_quality"),
            "warnings": result.get("ocr_warnings", []),
            "validation": validation,
        }

        results.append(record)
        print(f"Success: {record['success']}")
        print(f"Time: {elapsed} seconds")
        print(f"Items: {record['item_count']}")
        print(f"Total: {record['total']}")

    except Exception as exc:
        elapsed = round(time.perf_counter() - start_time, 2)
        results.append({
            "file": invoice_path.name,
            "success": False,
            "processing_time_seconds": elapsed,
            "error": str(exc),
        })
        print(f"Failed after {elapsed} seconds: {exc}")

with RESULTS_FILE.open("w", encoding="utf-8") as file:
    json.dump(results, file, indent=4, ensure_ascii=False)

successful = [r for r in results if r["success"]]
average = (
    sum(r["processing_time_seconds"] for r in successful)
    / len(successful)
    if successful else 0
)

print("\n========== BENCHMARK SUMMARY ==========")
print(f"Total invoices: {len(results)}")
print(f"Successful: {len(successful)}")
print(f"Failed: {len(results) - len(successful)}")
print(f"Average successful processing time: {average:.2f} seconds")
print(f"Results saved to: {RESULTS_FILE}")
