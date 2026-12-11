# CargoGuard — SHAP Feasibility & Architecture Report

> **Current Implementation Status (Updated):**
> 1. **Rule-level risk explanation (`cargoguard-backend/app/services/explanation_service.py`):** Implemented by Pranav using exact Shapley values (`shapley_over_rules`) over the 4 deterministic risk-engine rules. This explains *risk score points*, **not** YOLOv8 image detections.
> 2. **Offline YOLO detection SHAP (`shap-xai/explain_detection.py`):** Implemented offline using the `shap` library (`shap.Explainer` + `shap.maskers.Image`) to explain **YOLOv8 Model 1 confidence** for a selected detection box. Kept separate from the backend due to inference latency; generating real OPIXray Knife / Scissor / False-positive heatmaps requires local `.pt` weights (`YOLO_MODEL_PATH`) and OPIXray test images.
> 3. **Tabular TreeSHAP on risk model & Backend SHAP endpoint (Task R7):** **Not implemented** (deferred; applicable only if/when an ML risk model replaces the rule-based risk engine).

---

## 1. What is SHAP?

**SHAP (SHapley Additive exPlanations)** is a model-agnostic explainability framework based on cooperative game theory (Shapley values). Given a trained model's prediction for a specific input (for example, a shipment risk score of `78 / 100`), SHAP breaks that prediction down into exact additive contributions from each input feature:

$$\text{Prediction}(x) = \phi_0 + \sum_{i=1}^{M} \phi_i$$

Where:
- $\phi_0$ = baseline (average) risk score across the reference dataset.
- $\phi_i$ = the **SHAP value** for feature $i$ (positive values push the risk score **higher**; negative values push it **lower**).
- $M$ = number of input features.

---

## 2. How Does SHAP Work?

1. **Treat each feature as a "player" in a game** whose "payout" is the model's output score.
2. **Test feature coalitions:** To measure how much feature $i$ matters, SHAP compares the model's prediction **with** feature $i$ present against the prediction **without** feature $i$ (replaced by background/baseline samples) across different subsets of the remaining features.
3. **Average the marginal contributions:** The Shapley formula takes a weighted average of all those marginal differences so the attributions satisfy:
   - **Local accuracy:** All feature contributions sum cleanly to `(model_output - baseline_output)`.
   - **Consistency:** If a feature has a stronger real effect in a model, it receives a larger attribution.
4. **Practical estimators:**
   - **TreeSHAP:** Fast, exact algorithm for tree ensembles (XGBoost, LightGBM, Random Forest) — runs in milliseconds per shipment.
   - **KernelSHAP / LinearSHAP:** Model-agnostic or linear approximations for arbitrary tabular models.
   - **GradientSHAP / PartitionSHAP:** Approximation methods for deep neural networks / image pixels (much slower).

---

## 3. How Can SHAP Explain CargoGuard Risk-Assessment Decisions?

Currently, CargoGuard's [risk_engine.py](file:///c:/Users/ramga/Desktop/5th%20sem/Projects/TY%20Group/Cargo-Guard/cargoguard-backend/app/services/risk_engine.py) uses transparent deterministic rules (`+40` per prohibited detection, `+5` per high-confidence detection, `+15` category mismatch, `+5` missing weight). For a purely rule-based function, the rules themselves already state the exact points added.

SHAP becomes directly valuable **if/when CargoGuard replaces or augments the rule-based risk engine with a trained ML risk classifier/regressor** (for example, an XGBoost or LightGBM model trained on historical inspections using tabular features from YOLOv8, OCR/Mistral, Zero-Shot, IoT, and SSIM).

For each shipment, SHAP would give the customs officer:
- **Baseline score** (e.g., average risk = `18.0`).
- **Per-feature push** (waterfall or bar chart): exactly how much each signal increased or decreased the predicted risk score.
- **Auditability:** Why two shipments with the same final score (say `65`) were flagged for completely different reasons.

---

## 4. Explaining Detected Objects, Invoice Mismatches, and SSIM Differences

Instead of running SHAP on raw X-ray images, CargoGuard should extract **structured tabular risk features** from each module and pass them to the risk model, then run **TreeSHAP** on that risk model:

| Signal Source | Example Tabular Feature(s) | Example SHAP Contribution to Risk Score |
| :--- | :--- | :--- |
| **YOLOv8 / Zero-Shot Detections** | `prohibited_item_count`, `max_prohibited_conf`, `total_detected_objects`, `unknown_anomaly_count` | `+34.2` (1 prohibited item detected at 0.92 confidence) |
| **OCR + Mistral Invoice Comparison** | `invoice_mismatch_count`, `undeclared_item_ratio`, `missing_weight_flag`, `declared_value_usd` | `+16.5` (2 detected items absent from invoice) |
| **SSIM Image Comparison** | `ssim_score` (or `1 - ssim_score`), `changed_region_count`, `max_region_area_ratio`, `max_region_diff` | `+9.8` (`changed_region_count = 1`, structural diff in Crate 3) |
| **Combined Baseline -> Output** | `baseline = 18.0` + `(+34.2 + 16.5 + 9.8)` | **Final predicted risk score = `78.5`** (`Critical / Manual Inspection`) |

### Why this architecture works well
1. **Fast (`< 10 ms`):** TreeSHAP over ~10–20 tabular features runs easily inside a FastAPI request.
2. **Respects SSIM's supporting role:** SSIM (`ssim_score`, `changed_region_count`) contributes partial numerical evidence alongside detections and invoice mismatches, rather than overriding the decision on its own.
3. **Human-friendly UI:** Waterfall bars map directly to officer-readable tags on the CargoGuard dashboard (`Detected Objects: +34.2`, `Invoice Mismatch: +16.5`, `SSIM Structural Change: +9.8`).

---

## 5. Limitations of Applying SHAP Directly to YOLO Object Detection

Applying pixel-level or image-level SHAP directly onto a YOLOv8 detector is generally **not feasible for real-time CargoGuard inspections** for five main reasons:

1. **Extreme computational cost:**
   - Image SHAP (e.g., `PartitionExplainer` or `KernelSHAP` over superpixels) requires running hundreds to thousands of masked forward passes through YOLOv8 for **a single X-ray image**. Real-time inspection latency would jump from ~20–50 ms to tens of seconds or minutes.
2. **YOLO outputs variable-length bounding boxes, not a single fixed score:**
   - Standard SHAP expects a fixed scalar/vector output (like `P(class)`). YOLOv8 outputs a variable list of `(x, y, w, h, objectness, class_probs)` across thousands of anchor cells, so choosing "what scalar to explain" requires wrapping individual boxes or class confidence sums.
3. **Masking artifacts break X-ray semantics:**
   - Image SHAP masks patches with blur, zero/black pixels, or mean gray. In transmission X-ray images, replacing a patch with black (`0`) looks like a **dense metal object**, and replacing with white (`255`) looks like **empty air**, misleading the detector and distorting Shapley attributions.
4. **Overlapping cargo occlusion:**
   - X-ray images stack 3D items onto a 2D plane; hiding one superpixel patch can simultaneously alter overlapping foreground and background objects, violating feature independence assumptions.
5. **Better alternatives exist for YOLO spatial explanations:**
   - For explaining *where* YOLOv8 looked inside the image, gradient/CAM methods (such as **Eigen-CAM**, **Grad-CAM** adapted for YOLO feature maps, or **D-RISE** for detector saliency) are far faster and better suited than raw pixel-level SHAP, while **tabular SHAP** should be reserved for the downstream **risk-assessment model**.

---

## 6. Recommended Next Steps & Architecture Split

1. **Keep backend risk explanations lightweight (`explanation_service.py`):** Continue using exact Shapley values over the 4 rule-engine signals (`shapley_over_rules`) for synchronous `/scans/upload` responses until a trained tabular ML risk model (e.g., XGBoost/LightGBM) replaces `risk_engine.py`, at which point `shap.TreeExplainer` should be added on that tabular risk model (including `ssim_score`, `min_local_ssim`, and `largest_region_area_ratio`).
2. **Use `shap-xai/explain_detection.py` strictly offline:** Run `shap.Explainer` + `shap.maskers.Image` offline in `shap-xai/.venv` (with `YOLO_MODEL_PATH` weights) for model debugging, report heatmaps (Knife, Scissor, False Positive), and feature auditing — **never** inside synchronous FastAPI upload endpoints (`R7` remains P3 / deferred).
3. **Consider Eigen-CAM / Grad-CAM if real-time visual heatmaps are ever needed in production:** For low-latency visual saliency inside the live backend, single-pass CAM methods are orders of magnitude faster than perturbation-based image SHAP.
