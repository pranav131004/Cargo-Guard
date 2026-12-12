
// =====================================================
// CARGOGUARD API SERVICE
// Central place for all backend API requests
// =====================================================

export const API_BASE =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

// Fired when the backend rejects a stored token.
export const AUTH_EXPIRED_EVENT = "cargoguard:auth-expired";

// =====================================================
// SESSION TOKEN HELPER
// =====================================================

function getAuthToken() {
  try {
    return sessionStorage.getItem("token");
  } catch {
    return null;
  }
}

// =====================================================
// COMMON API REQUEST HANDLER
// Handles JWT authentication and API errors
// =====================================================

async function apiRequest(path, options = {}) {
  // IMPORTANT: Use the same storage as AuthContext.
  const token = getAuthToken();

  const isFormData = options.body instanceof FormData;

  let res;

  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,

      headers: {
        ...(isFormData
          ? {}
          : { "Content-Type": "application/json" }),

        ...(token
          ? { Authorization: `Bearer ${token}` }
          : {}),

        ...options.headers,
      },
    });
  } catch {
    throw new Error(
      "Cannot reach the CargoGuard server. Check that the backend is running."
    );
  }

  // ===================================================
  // ERROR HANDLING
  // ===================================================

  if (!res.ok) {
    let detail = "Request failed";

    try {
      const errBody = await res.json();
      detail = errBody.detail || detail;
    } catch {
      // Response was not JSON.
    }

    // If a protected endpoint rejects the JWT,
    // notify AuthContext to clear the invalid session.
    //
    // Do not dispatch for login/register failures.
    if (
      res.status === 401 &&
      token &&
      !["/auth/login", "/auth/register"].includes(path)
    ) {
      window.dispatchEvent(
        new Event(AUTH_EXPIRED_EVENT)
      );
    }

    // FastAPI validation errors:
    // [{ loc: [...], msg: "..." }]
    if (Array.isArray(detail)) {
      detail = detail
        .map(
          (d) =>
            `${(d.loc || []).slice(1).join(".")}: ${d.msg}`
        )
        .join("; ");
    }

    const error = new Error(
      typeof detail === "string"
        ? detail
        : JSON.stringify(detail)
    );
    error.status = res.status;
    throw error;
  }

  if (res.status === 204) {
    return null;
  }

  return res.json();
}

// =====================================================
// AUTHENTICATION
// =====================================================

export const login = (email, password) =>
  apiRequest("/auth/login", {
    method: "POST",
    body: JSON.stringify({
      email,
      password,
    }),
  });

export const register = (full_name, email, password) =>
  apiRequest("/auth/register", {
    method: "POST",
    body: JSON.stringify({
      full_name,
      email,
      password,
    }),
  });

export const getMe = () =>
  apiRequest("/auth/me");

// =====================================================
// SHIPMENTS
// =====================================================

export const createShipment = (shipment) =>
  apiRequest("/shipments", {
    method: "POST",
    body: JSON.stringify(shipment),
  });

export const listShipments = () =>
  apiRequest("/shipments");

export const getShipment = (id) =>
  apiRequest(`/shipments/${id}`);

// =====================================================
// SCANS / AI ANALYSIS
// =====================================================

// Runs YOLO, the risk engine and (when a reference is given, or the
// shipment has an earlier scan) the SSIM comparison. Returns AnalysisResult.
// Optional lifecycle fields (backend Step 1):
//   inspectionStage: "BASELINE_INSPECTION" | "DESTINATION_INSPECTION"
//   containerId:     container linked to this shipment (else auto)
export const uploadScan = (
  shipmentId,
  imageFile,
  referenceFile = null,
  { inspectionStage = null, containerId = null } = {}
) => {
  const formData = new FormData();

  formData.append("shipment_id", shipmentId);
  formData.append("image", imageFile);

  if (referenceFile) {
    formData.append("reference_image", referenceFile);
  }

  if (inspectionStage) {
    formData.append("inspection_stage", inspectionStage);
  }

  if (containerId) {
    formData.append("container_id", containerId);
  }

  return apiRequest("/scans/upload", {
    method: "POST",
    body: formData,
  });
};

export const getScanResults = (scanId) =>
  apiRequest(`/scans/${scanId}/results`);

// Invoice vs X-ray comparison for a saved scan.
export const getScanComparison = (scanId) =>
  apiRequest(`/scans/${scanId}/comparison`);

// =====================================================
// SHIPMENT LIFECYCLE (baseline -> transit -> destination)
// =====================================================

// Full report: timeline, both scans, detection difference, sensor
// events and the combined SAFE / SUSPICIOUS / MANUAL_INSPECTION assessment.
export const getInspectionReport = (shipmentId) =>
  apiRequest(`/shipments/${shipmentId}/inspection-report`);

export const getDetectionDiff = (shipmentId) =>
  apiRequest(`/shipments/${shipmentId}/detection-diff`);

export const getSensorEvents = (shipmentId) =>
  apiRequest(`/shipments/${shipmentId}/sensor-events`);

// Re-checks stored sensor readings and saves any new events (safe to repeat).
export const processSensorEvents = (shipmentId) =>
  apiRequest(`/shipments/${shipmentId}/sensor-events/process`, {
    method: "POST",
  });

// action: "ACKNOWLEDGED" or "AUTHORISED" (door openings only, remarks required)
export const acknowledgeSensorEvent = (eventId, action, remarks) =>
  apiRequest(`/sensor-events/${eventId}/acknowledge`, {
    method: "POST",
    body: JSON.stringify({ action, remarks: remarks || null }),
  });

// =====================================================
// INVOICES (OCR + Gemini, Gayatri's Invoice AI)
// =====================================================

// Saves the extracted items as the shipment's invoice and returns
// { invoice, document_path, item_warnings, extraction }.
export const uploadInvoice = (shipmentId, invoiceFile) => {
  const formData = new FormData();
  formData.append("file", invoiceFile);

  return apiRequest(`/shipments/${shipmentId}/invoice/upload`, {
    method: "POST",
    body: formData,
  });
};

export const getInvoice = (shipmentId) =>
  apiRequest(`/shipments/${shipmentId}/invoice`);

// =====================================================
// STORED FILES (Supabase Storage)
// =====================================================

// Backend storage paths look like "<bucket>/<file>". With
// VITE_SUPABASE_URL set (public bucket) they can be shown directly.
const SUPABASE_URL = (import.meta.env.VITE_SUPABASE_URL || "").replace(/\/+$/, "");

export function storageUrl(storagePath) {
  if (!storagePath || !SUPABASE_URL) return null;
  if (/^https?:\/\//.test(storagePath)) return storagePath;
  if (!storagePath.includes("/") || /^[a-zA-Z]:|^\.|^\//.test(storagePath)) {
    return null; // local-disk fallback path, not reachable from the browser
  }
  return `${SUPABASE_URL}/storage/v1/object/public/${storagePath}`;
}

// =====================================================
// DASHBOARD
// =====================================================

export const getDashboardSummary = () =>
  apiRequest("/dashboard/summary");

// =====================================================
// INSPECTION HISTORY
// =====================================================

export const getHistory = () =>
  apiRequest("/history");

export const recordDecision = (
  shipment_id,
  decision,
  notes
) =>
  apiRequest("/inspections", {
    method: "POST",
    body: JSON.stringify({
      shipment_id,
      decision,
      notes,
    }),
  });

// =====================================================
// SMART CONTAINER MANAGEMENT
// =====================================================

// Get all registered containers
export const listContainers = () =>
  apiRequest("/containers");

// Get details of a specific container
export const getContainer = (containerId) =>
  apiRequest(`/containers/${containerId}`);

// Get registered IoT devices
export const listIoTDevices = () =>
  apiRequest("/containers/devices");

// Get sensor readings for a specific container
export const getContainerSensorReadings = (
  containerId,
  limit = 100
) =>
  apiRequest(
    `/sensors/containers/${containerId}/readings?limit=${limit}`
  );

// =====================================================
// DIGITAL TWIN
// =====================================================

// Get Digital Twin state for a specific container
export const getDigitalTwin = (containerId) =>
  apiRequest(`/containers/${containerId}/digital-twin`);

// =====================================================
// CONTAINERS: REGISTRATION, DEVICES, ASSIGNMENT
// =====================================================

// Containers with live status (devices ONLINE / STALE / OFFLINE, latest
// reading, last known location, active shipment, inspection stage)
export const listContainersWithStatus = () =>
  apiRequest("/containers?include_status=true");

export const createContainer = (container) =>
  apiRequest("/containers", {
    method: "POST",
    body: JSON.stringify(container),
  });

export const registerIoTDevice = (device) =>
  apiRequest("/containers/devices", {
    method: "POST",
    body: JSON.stringify(device),
  });

export const assignShipmentToContainer = (containerId, shipmentId) =>
  apiRequest(`/containers/${containerId}/assign`, {
    method: "POST",
    body: JSON.stringify({ shipment_id: shipmentId }),
  });

export const releaseContainerShipment = (containerId) =>
  apiRequest(`/containers/${containerId}/release`, { method: "POST" });

// =====================================================
// INSPECTION CASES (one per shipment)
// =====================================================

export const listInspectionCases = () => apiRequest("/inspections/cases");

// Link a registered device to another container; its next readings go there
export const moveIoTDevice = (deviceId, containerId) =>
  apiRequest(`/containers/devices/${encodeURIComponent(deviceId)}`, {
    method: "PATCH",
    body: JSON.stringify({ container_id: containerId }),
  });
