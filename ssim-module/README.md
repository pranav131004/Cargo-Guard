# CargoGuard — SSIM X-Ray Image Comparison Module

Independent **Structural Similarity Index Measure (SSIM)** module for **CargoGuard – AI-Driven Cargo Inspection System**.

It compares two cargo X-ray images, computes the global SSIM score and similarity percentage, generates an SSIM difference heatmap, highlights regions with significant structural changes using bounding boxes, and provides a standalone service (`app/services/ssim_service.py`) and FastAPI prototype (`POST /scans/compare-images`).

> **Scope note:** SSIM provides **supporting structural-difference evidence** only. It does not independently classify objects as prohibited or confirm cargo tampering.

---

## Folder Structure

```text
ssim-module/
  app/
    __init__.py
    main.py                     # Standalone FastAPI prototype app
    schemas.py                  # Pydantic response models
    routers/
      __init__.py
      ssim_router.py            # POST /scans/compare-images prototype router
    services/
      __init__.py
      ssim_service.py           # Independent compare_xray_images() service
  src/
    __init__.py
    ssim_comparator.py          # Core modular SSIM comparison pipeline
  test_images/                  # Synthetic cargo X-ray test images (Phase 4)
  outputs/                      # Saved difference maps, panels, and JSON reports
  requirements.txt
  verify_env.py                 # Phase 2 dependency verification
  run_comparison.py             # Phase 3 CLI comparison tool
  generate_test_images.py       # Phase 4 synthetic test image generator
  run_validation_suite.py       # Phase 4 6-case validation runner
  test_ssim_service.py          # Phase 5 independent service test runner
  test_api_compare.py           # Phase 6 FastAPI TestClient verification
  VALIDATION_REPORT.md          # Phase 4 recorded results & observations
  API_PROPOSAL.md               # Phase 6 POST /scans/compare-images spec
  SHAP_FEASIBILITY_REPORT.md    # Phase 7 SHAP feasibility & limitations report
```

---

## Installation (Windows PowerShell)

```powershell
cd ssim-module
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(If `uv` is installed: `uv venv --python 3.11 .venv` then `uv pip install -r requirements.txt`.)*

Verify all libraries import cleanly:

```powershell
python verify_env.py
```

---

## Execution Guide

### 1. Compare Two X-Ray Images via CLI

```powershell
python run_comparison.py `
  --image1 test_images/base_cargo.png `
  --image2 test_images/case3_added_object.png `
  --output-dir outputs/manual_run `
  --prefix added_check
```

Optional flags:
- `--threshold` (default `50`): difference intensity threshold (`0–255`) for bounding-box detection.
- `--min-area` (default `100`): minimum contour area in pixels.

Outputs written to `--output-dir`:
- `*_diff_map.png` — Inferno heatmap of structural differences
- `*_highlighted.png` — Image B annotated with numbered bounding boxes
- `*_comparison_panel.png` — 4-panel Matplotlib summary
- `*_result.json` — structured metrics and region coordinates

### 2. Run the 6-Case Validation Suite

```powershell
python generate_test_images.py
python run_validation_suite.py
```

Outputs and summary JSON are written under `outputs/validation/` (see [VALIDATION_REPORT.md](VALIDATION_REPORT.md) for recorded scores and analysis).

### 3. Test the Independent Service (`ssim_service.py`)

```powershell
python test_ssim_service.py
```

Directly calls `compare_xray_images(image1_path, image2_path)` from `app/services/ssim_service.py` on both valid pairs and error cases (missing/invalid files).

### 4. Test the FastAPI Prototype (`POST /scans/compare-images`)

Run automated `TestClient` checks:

```powershell
python test_api_compare.py
```

Or start the standalone prototype server on port `8000`:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open interactive Swagger docs at `http://127.0.0.1:8000/docs` or send a `multipart/form-data` request with `image1` and `image2` to `POST http://127.0.0.1:8000/scans/compare-images` (see [API_PROPOSAL.md](API_PROPOSAL.md)).
