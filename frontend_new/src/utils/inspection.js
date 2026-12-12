// Labels for values the backend returns (inspection case stages, device
// status). No data here: only how backend values are displayed.

// GET /inspections/cases -> stage (services/inspection_cases.py)
export const STAGE_ORDER = [
  "INVOICE_PENDING",
  "REFERENCE_SCAN_PENDING",
  "IN_TRANSIT",
  "FINAL_SCAN_PENDING",
  "MANUAL_REVIEW_REQUIRED",
  "DECISION_PENDING",
  "COMPLETED",
];

export const STAGE_META = {
  INVOICE_PENDING: { label: "Invoice pending", tone: "slate", next: "Upload the invoice" },
  REFERENCE_SCAN_PENDING: { label: "Origin X-ray pending", tone: "blue", next: "Upload the origin (reference) X-ray" },
  FINAL_SCAN_PENDING: { label: "Destination X-ray pending", tone: "blue", next: "Upload the destination X-ray when the container arrives" },
  IN_TRANSIT: { label: "In transit", tone: "blue", next: "Monitoring; upload the destination X-ray on arrival" },
  DECISION_PENDING: { label: "Decision pending", tone: "green", next: "Review the results and record a decision" },
  MANUAL_REVIEW_REQUIRED: { label: "Manual review required", tone: "red", next: "Review the evidence; manual inspection advised" },
  COMPLETED: { label: "Completed", tone: "green", next: "Decision recorded" },
};

// Device status from last_seen (ONLINE / STALE / OFFLINE / NO_DEVICE)
export const DEVICE_STATUS_META = {
  ONLINE: { label: "Online", tone: "green", icon: "text-emerald-300" },
  STALE: { label: "Stale", tone: "amber", icon: "text-amber-300" },
  OFFLINE: { label: "Offline", tone: "red", icon: "text-red-300" },
  NO_DEVICE: { label: "No device", tone: "slate", icon: "text-slate-400" },
};

export function timeAgo(value) {
  if (!value) return "never";
  const diff = Date.now() - new Date(value).getTime();
  if (Number.isNaN(diff)) return "unknown";
  const s = Math.max(0, Math.floor(diff / 1000));
  if (s < 60) return `${s} s ago`;
  const min = Math.floor(s / 60);
  if (min < 60) return `${min} min ago`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.floor(h / 24)} d ago`;
}
