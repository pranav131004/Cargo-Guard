# CargoGuard — Offline SHAP XAI for YOLOv8 Detections

Offline explainability module (`shap-xai/`) that uses the **`shap`** library (`shap.Explainer` + `shap.maskers.Image`) to explain **YOLOv8 Model 1 confidence scores** for detected sharp objects (`Folding_Knife`, `Multi-tool_Knife`, `Scissor`, `Straight_Knife`, `Utility_Knife`) and false positives.

> **Important distinction:** `cargoguard-backend/app/services/explanation_service.py` computes exact Shapley values over the **4 rule-based risk-engine points** (`shapley_over_rules`). This `shap-xai/` module is completely separate and explains **YOLOv8 image detections** by masking X-ray image regions and measuring how class confidence changes.

---

## Folder Structure

```text
shap-xai/
  examples/              # Saved SHAP heatmaps (PNGs are gitignored)
  explain_detection.py   # Offline SHAP image explainer for YOLOv8 .pt weights
  test_explain_detection.py # Automated offline pipeline test (synthetic detector)
  requirements.txt       # Separate dependencies (kept out of backend requirements)
  README.md
```

---

## Setup (Separate Virtual Environment)

```powershell
cd shap-xai
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

*(Or with `uv`: `uv venv --python 3.11 .venv` then `uv pip install -r requirements.txt`.)*

---

## How the Method Works

1. **Initial detection:** Runs YOLOv8 on the full X-ray image to locate detections and picks the target box (by `--target-class` and/or `--det-index`).
2. **Partition / superpixel masking:** `shap.maskers.Image("inpaint_telea", shape)` (or `"blur(32,32)"`) hierarchically hides and reveals regions of the X-ray image.
3. **Confidence wrapper:** For each masked variant, `predict_batch()` runs YOLOv8 with a low confidence floor (`0.01`) and records the highest confidence for the target class overlapping the original box (`IoU >= 0.25`).
4. **Shapley attribution heatmap:** `shap.Explainer` computes per-pixel/superpixel contributions:
   - **Red regions:** Visual features that **increase** YOLO confidence (e.g., blade edge, handle silhouette).
   - **Blue regions:** Context regions that **decrease** confidence when present.

---

## Usage (Once You Have OPIXray Weights & Images)

Explain the top detection:

```powershell
python explain_detection.py `
  --weights C:\path\to\opixray_best.pt `
  --image C:\path\to\opixray_knife.jpg `
  --output examples\knife_shap.png `
  --max-evals 300
```

Explain a specific class (e.g., `Scissor`) or a lower-ranked false positive (`--det-index 1`):

```powershell
python explain_detection.py `
  --weights C:\path\to\opixray_best.pt `
  --image C:\path\to\opixray_scissor.jpg `
  --target-class Scissor `
  --det-index 0 `
  --output examples\scissor_shap.png
```

---

## Automated Verification (Without `.pt` Weights)

```powershell
python test_explain_detection.py
```

Runs `explain_image()` end-to-end with real `shap.Explainer` + `shap.maskers.Image` against a deterministic synthetic detector to verify masking, IoU matching, Shapley calculations, and heatmap rendering before running on real OPIXray weights.

---

## Known Limitations

- **Runtime:** Even with `max_evals=250`, SHAP runs hundreds of YOLO forward passes per detection box (typically several seconds on CPU), which is why it runs **offline** rather than inside synchronous upload APIs.
- **Inpainting / blur assumptions:** Replacing hidden regions with `inpaint_telea` or blur only approximates "absence" of an object; in crowded X-rays, surrounding dense clutter can bleed into the inpainted patch.
- **No weights in repo:** Trained OPIXray `.pt` weights are excluded from Git (`YOLO_MODEL_PATH`), so real OPIXray Knife / Scissor / False-positive heatmaps must be generated locally with your `.pt` checkpoint.
