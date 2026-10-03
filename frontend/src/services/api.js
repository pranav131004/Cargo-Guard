// Central place for every call to the CargoGuard backend.
// Change API_BASE if your backend runs somewhere other than localhost:8000.
const API_BASE = "http://localhost:8000";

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
      // response wasn't JSON, keep default message
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }

  // 204 No Content etc.
  if (res.status === 204) return null;
  return res.json();
}

// ---------- Auth ----------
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

export const getMe = () => apiRequest("/auth/me");

// ---------- Shipments ----------
export const createShipment = (shipment) =>
  apiRequest("/shipments", {
    method: "POST",
    body: JSON.stringify(shipment),
  });

export const listShipments = () => apiRequest("/shipments");

export const getShipment = (id) => apiRequest(`/shipments/${id}`);

// ---------- Scans / Analysis ----------
export const uploadScan = (shipmentId, imageFile) => {
  const formData = new FormData();
  formData.append("shipment_id", shipmentId);
  formData.append("image", imageFile);
  return apiRequest("/scans/upload", { method: "POST", body: formData });
};

export const getScanResults = (scanId) => apiRequest(`/scans/${scanId}/results`);

// ---------- Dashboard ----------
export const getDashboardSummary = () => apiRequest("/dashboard/summary");

// ---------- History ----------
export const getHistory = () => apiRequest("/history");

export const recordDecision = (shipment_id, decision, notes) =>
  apiRequest("/inspections", {
    method: "POST",
    body: JSON.stringify({ shipment_id, decision, notes }),
  });
