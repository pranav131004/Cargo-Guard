# CargoGuard SSIM API Proposal (`POST /scans/compare-images`)

## 1. Endpoint Overview

- **Method & Path:** `POST /scans/compare-images`
- **Router:** `scans` (`prefix="/scans"`, matching `cargoguard-backend/app/routers/scans.py`)
- **Authentication (when integrated into main backend):** `Depends(get_current_officer)`
- **Content-Type:** `multipart/form-data`
- **Purpose:** Compare two uploaded cargo X-ray images using SSIM and return structural similarity metrics, changed bounding boxes, and the generated difference-map location as supporting inspection evidence.

---

## 2. Request Specification

| Field | Location | Type | Required | Default | Description |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `image1` | `form-data` (File) | `UploadFile` | Yes | — | Original / baseline X-ray scan image. |
| `image2` | `form-data` (File) | `UploadFile` | Yes | — | Second / compared X-ray scan image. |
| `diff_threshold` | `form-data` (int) | `int` (`1..254`) | No | `50` | Difference intensity cutoff for region extraction. |
| `min_area` | `form-data` (int) | `int` (`>= 1`) | No | `100` | Minimum contour area in pixels to report as a changed region. |

### Example `curl` Request

```bash
curl -X POST "http://localhost:8000/scans/compare-images" \
  -F "image1=@test_images/base_cargo.png" \
  -F "image2=@test_images/case3_added_object.png"
```

---

## 3. Response Specification

### `200 OK` — Successful Comparison

```json
{
  "ssim_score": 0.984919,
  "similarity_percentage": 98.49,
  "difference_map_path": "outputs/api_diffs/ssim_20261206_071900_ab12cd34_diff_map.png",
  "highlighted_image_path": "outputs/api_diffs/ssim_20261206_071900_ab12cd34_highlighted.png",
  "comparison_panel_path": "outputs/api_diffs/ssim_20261206_071900_ab12cd34_panel.png",
  "comparison_status": "success",
  "error_message": null,
  "was_resized": false,
  "original_dimensions": {
    "image1": { "width": 640, "height": 480 },
    "image2": { "width": 640, "height": 480 }
  },
  "compared_dimensions": { "width": 640, "height": 480 },
  "changed_region_count": 1,
  "difference_regions": [
    {
      "x": 127,
      "y": 302,
      "width": 97,
      "height": 97,
      "area": 5316.5,
      "mean_diff": 122.53,
      "max_diff": 255
    }
  ],
  "inspection_note": "SSIM provides supporting evidence of structural differences and does not independently classify cargo as prohibited or confirm tampering."
}
```

### Error Responses

- **`400 Bad Request`**: Empty upload, unreadable/corrupt image file, or image smaller than `7x7` pixels (`{"detail": "Could not decode valid image file: ..."}`).
- **`422 Unprocessable Entity`**: Missing `image1` or `image2` multipart field, or out-of-range query/form parameters.

---

## 4. Future Integration Steps into `cargoguard-backend` (When Approved)

1. Add `scikit-image` and `matplotlib` to `cargoguard-backend/requirements.txt`.
2. Copy `ssim-module/app/services/ssim_service.py` to `cargoguard-backend/app/services/ssim_service.py`.
3. Add `SSIMComparisonResponse` (from `ssim-module/app/schemas.py`) to `cargoguard-backend/app/schemas/schemas.py`.
4. Add `@router.post("/compare-images", ...)` from `ssim-module/app/routers/ssim_router.py` into `cargoguard-backend/app/routers/scans.py` (with `Depends(get_current_officer)` and optional `storage_service.upload_file(...)` if uploading difference maps to Supabase Storage).
