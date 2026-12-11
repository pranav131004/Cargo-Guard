// Helpers that put Model 1 and Model 2 results side by side.
//
// Model 1 (OPIXray YOLOv8): AnalysisResult.detections
//   Prohibited knives and scissors. Drives the risk score and the verdict.
// Model 2 (LDXray YOLOv8): AnalysisResult.cargo_detections
//   General cargo (phones, laptops, tablets, power banks, liquids, lighters).
//   Used only for invoice matching. It never changes the risk or verdict.
//
// Both use the same box format: top-left bbox_x / bbox_y plus width and
// height, all normalised 0-1.

export const MODEL1 = "MODEL1";
export const MODEL2 = "MODEL2";

export const MODEL_LABEL = {
  [MODEL1]: "Model 1 · Prohibited objects",
  [MODEL2]: "Model 2 · General cargo",
};

// What each backend detection source means (invoice_comparison.detection_sources).
export const SOURCE_LABEL = {
  YOLO: "Model 1 (prohibited objects)",
  CARGO_MODEL: "Model 2 (general cargo)",
};

// Model 1 rows, tagged. Their key is the database id.
export function model1Detections(analysis) {
  return (analysis?.detections ?? []).map((d) => ({
    ...d,
    key: d.id,
    model: MODEL1,
  }));
}

// Model 2 rows, tagged. They are stored as JSON on the scan and have no id,
// so a stable key is built from their position.
export function model2Detections(analysis) {
  const run = analysis?.cargo_detections;
  return (run?.detections ?? []).map((d, i) => ({
    ...d,
    key: `m2-${i}`,
    model: MODEL2,
    is_prohibited: false, // Model 2 never screens for prohibited items
  }));
}

// Status of each model for this scan, as shown to the officer.
//   tone: badge colour, label: short text, detail: one line of context.
export function model1Status(analysis) {
  if (!analysis) return { tone: "slate", label: "Not run", detail: "" };
  const n = (analysis.detections ?? []).length;
  return {
    tone: "green",
    label: "Completed",
    detail: `${n} object${n === 1 ? "" : "s"} found`,
  };
}

export function model2Status(analysis) {
  const run = analysis?.cargo_detections;
  if (!run) {
    return {
      tone: "slate",
      label: "Off",
      detail: "Model 2 is switched off on the server (CARGO_MODEL_PATH is empty).",
    };
  }
  if (run.status !== "completed") {
    return {
      tone: "red",
      label: "Failed",
      detail: run.error || "Model 2 did not finish. Invoice matching used Model 1 only.",
    };
  }
  const n = (run.detections ?? []).length;
  return {
    tone: "green",
    label: "Completed",
    detail: `${n} object${n === 1 ? "" : "s"} found`,
  };
}
