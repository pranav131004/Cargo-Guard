
// =====================================================
// CARGOGUARD API SERVICE
// Central place for all backend API requests
// =====================================================

const API_BASE = "http://localhost:8000";


// =====================================================
// COMMON API REQUEST HANDLER
// Handles JWT authentication and API errors
// =====================================================

async function apiRequest(path, options = {}) {
  const token = localStorage.getItem("token");
  const isFormData = options.body instanceof FormData;

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(isFormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });

  if (!res.ok) {
    let detail = "Request failed";

    try {
      const errBody = await res.json();
      detail = errBody.detail || detail;
    } catch {
      // Response was not JSON
    }

    throw new Error(
      typeof detail === "string"
        ? detail
        : JSON.stringify(detail)
    );
  }

  if (res.status === 204) return null;

  return res.json();
}


// =====================================================
// AUTHENTICATION
// =====================================================

export const login = (email, password) =>
  apiRequest("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });

export const register = (full_name, email, password) =>
  apiRequest("/auth/register", {
    method: "POST",
    body: JSON.stringify({ full_name, email, password }),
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

export const uploadScan = (shipmentId, imageFile) => {
  const formData = new FormData();

  formData.append("shipment_id", shipmentId);
  formData.append("image", imageFile);

  return apiRequest("/scans/upload", {
    method: "POST",
    body: formData,
  });
};

export const getScanResults = (scanId) =>
  apiRequest(`/scans/${scanId}/results`);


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

export const recordDecision = (shipment_id, decision, notes) =>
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
// SMART CONTAINER CONSTANTS
// =====================================================

// CG-CON-002 used for our current prototype
export const DEMO_CONTAINER_ID =
  "6e910767-c095-4e32-9e4e-6fd979233fc4";

export const DEMO_DEVICE_ID = "SIM-ESP32-001";


// =====================================================
// LINK AN IOT DEVICE TO A CONTAINER
// =====================================================

// Move a registered device (e.g. ESP32-01) to another container;
// its next readings are stored for that container
export const moveIoTDevice = (deviceId, containerId) =>
  apiRequest(`/containers/devices/${encodeURIComponent(deviceId)}`, {
    method: "PATCH",
    body: JSON.stringify({ container_id: containerId }),
  });
