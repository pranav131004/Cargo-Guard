// Shared constants for CargoGuard.

// The backend README states detection is currently mocked
// (app/services/detection_service.py). Flip to false once real YOLOv8
// inference replaces the mock so the UI stops showing the notice.
export const DETECTION_IS_MOCK = true;

// File upload limits for X-ray images.
export const MAX_XRAY_SIZE_MB = 10;
export const ACCEPTED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp", "image/bmp"];

// Backend risk levels (risk_engine.py): low | medium | high | critical.
export const RISK_META = {
  low: { label: "SAFE", tone: "green" },
  medium: { label: "SUSPICIOUS", tone: "amber" },
  high: { label: "HIGH RISK", tone: "red" },
  critical: { label: "CRITICAL", tone: "red" },
};

// Decision values are free text in the backend (InspectionDecisionCreate.decision).
// "cleared / flagged / seized / rejected" were already used by the existing app;
// "manual_inspection" is the value used in the backend smoke test.
export const DECISIONS = [
  {
    value: "cleared",
    label: "Safe",
    long: "Clear shipment as safe",
    tone: "green",
  },
  {
    value: "flagged",
    label: "Suspicious",
    long: "Flag shipment as suspicious",
    tone: "amber",
  },
  {
    value: "manual_inspection",
    label: "Manual Inspection Required",
    long: "Send for manual physical inspection",
    tone: "blue",
  },
  {
    value: "seized",
    label: "Seize",
    long: "Seize cargo",
    tone: "red",
  },
  {
    value: "rejected",
    label: "Reject",
    long: "Reject shipment",
    tone: "slate",
  },
];

export const DECISION_META = Object.fromEntries(DECISIONS.map((d) => [d.value, d]));

// Placeholder images. Local file is tried first (put your own in /public),
// then a Wikimedia Commons image, then a CSS gradient fallback.
export const IMAGES = {
  loginHero: [
    "/port-background.jpeg",
    "https://commons.wikimedia.org/wiki/Special:FilePath/Container-Terminal_Bremerhaven_02.jpg?width=1800",
  ],
  portCranes: [
    "/port-cranes.jpg",
    "https://commons.wikimedia.org/wiki/Special:FilePath/Cranes_in_the_Port_of_Bremerhaven.jpg?width=1400",
  ],
  containerShip: [
    "/container-ship.jpg",
    "https://commons.wikimedia.org/wiki/Special:FilePath/Container_ship_transits_the_Panama_Canal.jpg?width=1200",
  ],
};

// Backend APIs that would be needed to enable invoice OCR + comparison.
export const REQUIRED_BACKEND_APIS = [
  "POST /shipments/{id}/document - upload invoice (PDF/image) and store document_path",
  "POST /shipments/{id}/document/extract - OCR + Mistral parsing, returns structured items",
  "GET /scans/{id}/comparison - matched / missing / unexpected items vs the invoice",
];
