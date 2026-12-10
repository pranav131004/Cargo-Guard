// Shared constants for CargoGuard.

// File upload limits for X-ray images.
export const MAX_XRAY_SIZE_MB = 10;
export const ACCEPTED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp", "image/bmp"];

// Invoice files the backend Invoice AI accepts (invoice_ai_adapter.py).
export const INVOICE_ACCEPT = ".pdf,.png,.jpg,.jpeg,.tif,.tiff,.bmp";

// Backend risk levels (risk_engine.py): low | medium | high | critical.
// These are risk levels, not the screening verdict (see VERDICT_META).
export const RISK_META = {
  low: { label: "LOW RISK", tone: "green" },
  medium: { label: "MEDIUM RISK", tone: "amber" },
  high: { label: "HIGH RISK", tone: "red" },
  critical: { label: "CRITICAL", tone: "red" },
};

// Final screening verdict from the backend (risk_engine.decide_verdict).
export const VERDICT_META = {
  SAFE: { label: "SAFE", tone: "green", text: "No prohibited items found." },
  SUSPICIOUS: { label: "SUSPICIOUS", tone: "red", text: "A prohibited item was detected with high confidence." },
  MANUAL_INSPECTION: { label: "MANUAL INSPECTION", tone: "amber", text: "The result is uncertain. An officer should inspect the cargo." },
};

// Invoice vs X-ray statuses (backend schemas/invoice.py).
export const MATCH_STATUS_META = {
  MATCHED: { label: "Matched", tone: "green" },
  POSSIBLE_MATCH: { label: "Possible match", tone: "blue" },
  NEEDS_VERIFICATION: { label: "Needs verification", tone: "slate" },
  UNDECLARED: { label: "Undeclared", tone: "red" },
  POSSIBLE_UNDECLARED: { label: "Possibly undeclared", tone: "amber" },
};

// Invoice AI validation overall_status (invoice_ai/validation_service.py).
export const INVOICE_VALIDATION_META = {
  passed: { label: "Checks passed", tone: "green" },
  partial: { label: "Partly checked", tone: "blue" },
  review_required: { label: "Review required", tone: "amber" },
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

// =====================================================
// SHIPMENT LIFECYCLE (backend lifecycle_risk.py / inspection_report.py)
// =====================================================

export const INSPECTION_STAGES = [
  { value: "BASELINE_INSPECTION", label: "Baseline (origin)" },
  { value: "DESTINATION_INSPECTION", label: "Destination (arrival)" },
];

export const LIFECYCLE_STATUS_META = {
  REGISTERED: { label: "Registered", tone: "slate" },
  BASELINE_INSPECTED: { label: "Baseline inspected", tone: "blue" },
  IN_TRANSIT: { label: "In transit", tone: "blue" },
  ARRIVED_INSPECTED: { label: "Arrived and inspected", tone: "amber" },
  DECIDED: { label: "Officer decided", tone: "green" },
};

// Combined-risk factor levels.
export const FACTOR_LEVEL_META = {
  HIGH: { label: "High", tone: "red" },
  MEDIUM: { label: "Medium", tone: "amber" },
  LOW: { label: "Low", tone: "blue" },
  INFO: { label: "Info", tone: "slate" },
  INCOMPLETE: { label: "Missing evidence", tone: "slate" },
};

// Per-module check status.
export const CHECK_STATUS_META = {
  OK: { label: "OK", tone: "green" },
  INFO: { label: "Info", tone: "slate" },
  REVIEW: { label: "Review", tone: "amber" },
  ALERT: { label: "Alert", tone: "red" },
  NOT_AVAILABLE: { label: "Not available", tone: "slate" },
};

export const DIFF_STATUS_META = {
  NEWLY_DETECTED: { label: "Newly detected", tone: "red" },
  PERSISTENT: { label: "Persistent", tone: "amber" },
  NO_LONGER_DETECTED: { label: "No longer detected", tone: "blue" },
};

export const SENSOR_REVIEW_META = {
  UNREVIEWED: { label: "Unreviewed", tone: "amber" },
  ACKNOWLEDGED: { label: "Acknowledged", tone: "blue" },
  AUTHORISED: { label: "Authorised", tone: "green" },
};

export const TIMELINE_STATUS_TONE = {
  COMPLETED: "green",
  RECORDED: "green",
  SAFE: "green",
  IN_PROGRESS: "blue",
  WAITING: "slate",
  PENDING: "slate",
  NOT_STARTED: "slate",
  SUSPICIOUS: "red",
  MANUAL_INSPECTION: "amber",
};
