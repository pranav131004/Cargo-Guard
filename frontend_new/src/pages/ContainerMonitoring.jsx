
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Activity, AlertCircle, AlertTriangle, Box, CheckCircle2, Clock, Container,
  DoorClosed, DoorOpen, Droplets, Gauge, MapPin, RefreshCw, RotateCcw, Thermometer,
  Wifi, WifiOff, ShieldAlert, ScanSearch, FlaskConical, Cpu,
} from "lucide-react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer,
} from "recharts";

import {
  getContainer,
  getContainerSensorReadings,
  getDigitalTwin,
  listContainers,
  listIoTDevices,
  listShipments,
  assignShipmentToContainer,
  registerIoTDevice,
  moveIoTDevice,
} from "../services/api";

import { useToast } from "../context/ToastContext";
import { PageHeader, Card, SectionHeader, Button, Field, inputClass } from "../components/ui/Card";
import Modal from "../components/ui/Modal";
import { Badge, RiskBadge } from "../components/ui/Badge";
import { EmptyState, ErrorState, InlineAlert } from "../components/ui/States";
import LoadingSpinner from "../components/LoadingSpinner";
import {
  displayValue, formatDateTime, humanize, shortId, toList,
} from "../utils/helpers";

// The ESP32 sends a reading every second; refresh the page quietly every 5 s.
const REFRESH_MS = 5000;

// Fixed decimals, or the fallback when the value is missing.
function fmt(value, decimals, fallback = "--") {
  if (value === null || value === undefined || value === "") return fallback;
  const n = Number(value);
  return Number.isFinite(n) ? n.toFixed(decimals) : fallback;
}

// Newest reading in which `key` has a value (one failed DHT22 read should
// not blank the card).
function lastValue(readings, key) {
  const r = readings.find((x) => x[key] !== null && x[key] !== undefined);
  return r ? { value: r[key], at: r.recorded_at } : { value: null, at: null };
}

// Sensors missing from one stored reading (same names as the backend).
function missingSensors(r) {
  const checks = {
    temperature: r.temperature_c,
    humidity: r.humidity_percent,
    door: r.door_open,
    "GPS fix": r.latitude != null && r.longitude != null ? true : null,
    accelerometer: r.accel_x,
    gyroscope: r.gyro_x,
    tilt: r.tilt,
  };
  return Object.entries(checks).filter(([, v]) => v === null || v === undefined).map(([k]) => k);
}

const STATUS_TONE = { ONLINE: "green", STALE: "amber", OFFLINE: "red", NO_DEVICE: "slate" };

// Remember the officer's container choice in this browser (best effort)
const SELECTED_KEY = "cargoguard:selectedContainer";
function rememberedContainer() {
  try { return localStorage.getItem(SELECTED_KEY); } catch { return null; }
}
function rememberContainer(id) {
  try { localStorage.setItem(SELECTED_KEY, id); } catch { /* storage unavailable */ }
}

// Last selected container if it still exists, else the container whose
// device was seen most recently, else the newest container.
function pickContainer(list, devices) {
  const ids = new Set(list.map((c) => c.id));
  const saved = rememberedContainer();
  if (saved && ids.has(saved)) return saved;
  const recent = devices
    .filter((d) => d.container_id && ids.has(d.container_id) && d.last_seen_at)
    .sort((a, b) => new Date(b.last_seen_at) - new Date(a.last_seen_at))[0];
  return recent ? recent.container_id : list[0]?.id ?? null;
}

function MetricCard({ title, value, unit, icon: Icon, description, color, index = 0 }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.06 }}
      className="rounded-2xl border border-slate-700/80 bg-slate-900/80 p-5 shadow-lg shadow-black/10"
    >
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-slate-400">{title}</p>
        <div className={`rounded-xl p-3 ${color}`}>
          <Icon size={21} />
        </div>
      </div>
      <div className="mt-4 flex items-baseline gap-1">
        <h3 className="text-3xl font-bold text-white">{value}</h3>
        {unit && <span className="text-sm font-medium text-slate-400">{unit}</span>}
      </div>
      <p className="mt-2 text-xs text-slate-500">{description}</p>
    </motion.div>
  );
}

function InfoCard({ title, value, icon: Icon }) {
  return (
    <div className="rounded-xl border border-slate-700 bg-slate-950/50 p-4">
      <div className="flex items-center gap-2 text-slate-400">
        <Icon size={16} className="text-cyan-300" />
        <span className="text-sm">{title}</span>
      </div>
      <p className="mt-2 break-words font-semibold text-slate-100">{value}</p>
    </div>
  );
}

function ConnectionPill({ status }) {
  const online = String(status || "").toUpperCase() === "ONLINE";
  return (
    <span className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-semibold ${
      online
        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
        : "border-slate-600 bg-slate-800 text-slate-300"
    }`}>
      {online ? <Wifi size={15} /> : <WifiOff size={15} />}
      {status ? humanize(String(status)).toLowerCase() : "No device"}
    </span>
  );
}

function timeAgo(value) {
  if (!value) return "No readings yet";
  const diff = Date.now() - new Date(value).getTime();
  if (Number.isNaN(diff)) return "Not available";
  const min = Math.floor(diff / 60000);
  if (min < 1) return "Just now";
  if (min < 60) return `${min} min ago`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} h ago`;
  return `${Math.floor(h / 24)} d ago`;
}

function DigitalTwinSection({ digitalTwin, scanLabel }) {
  const inspectionStatus = digitalTwin?.inspection_status || "pending";
  const riskLevel = digitalTwin?.risk_level || "unknown";
  const layout = digitalTwin?.cargo_layout ?? {};
  const hasLayout = Object.keys(layout).length > 0;

  return (
    <Card>
      <SectionHeader
        icon={Container}
        title="Digital Twin status"
        subtitle="Digital representation of the physical container"
        action={
          <Badge tone={digitalTwin ? "green" : "amber"}>
            {digitalTwin ? "Twin data connected" : "Twin data unavailable"}
          </Badge>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <InfoCard
          title="Physical status"
          value={humanize(displayValue(digitalTwin?.physical_status, "Unknown"))}
          icon={Container}
        />

        <div className="rounded-xl border border-slate-700 bg-slate-950/50 p-4">
          <div className="flex items-center gap-2 text-slate-400">
            <CheckCircle2 size={16} className="text-cyan-300" />
            <span className="text-sm">Inspection status</span>
          </div>
          <div className="mt-2">
            <Badge tone={inspectionStatus === "completed" ? "green" : inspectionStatus === "pending" ? "amber" : "blue"}>
              {humanize(inspectionStatus)}
            </Badge>
          </div>
        </div>

        <div className="rounded-xl border border-slate-700 bg-slate-950/50 p-4">
          <div className="flex items-center gap-2 text-slate-400">
            <ShieldAlert size={16} className="text-cyan-300" />
            <span className="text-sm">Risk level</span>
          </div>
          <div className="mt-2">
            <RiskBadge level={riskLevel} />
          </div>
        </div>

        <InfoCard title="Latest X-ray scan" value={scanLabel} icon={ScanSearch} />
      </div>

      {hasLayout && (
        <div className="mt-5 rounded-xl border border-slate-700 bg-slate-950/50 p-4">
          <p className="text-sm font-semibold text-slate-100">Cargo layout</p>
          <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-words rounded-lg border border-slate-700 bg-slate-900 p-3 text-xs text-cyan-100">
            {JSON.stringify(layout, null, 2)}
          </pre>
        </div>
      )}

      <p className="mt-4 text-xs text-slate-500">
        Last Digital Twin update: {formatDateTime(digitalTwin?.last_updated_at)}
      </p>
    </Card>
  );
}

// Link a device to this container: move an already registered ESP32 here
// (PATCH /containers/devices/{id}) or register a new device ID
// (POST /containers/devices). Readings already stored stay with the
// container they were recorded for.
function LinkDeviceModal({ open, containerId, allDevices, containerName, onClose, onDone }) {
  const movable = allDevices.filter((d) => d.container_id !== containerId);
  const [mode, setMode] = useState(movable.length ? "move" : "new");
  const [moveId, setMoveId] = useState("");
  const [deviceId, setDeviceId] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const picked = movable.find((d) => d.device_id === moveId);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (mode === "move" && !moveId) return setError("Choose the device to move.");
    if (mode === "new" && !deviceId.trim()) return setError("Device ID is required.");
    setSaving(true);
    try {
      if (mode === "move") {
        await moveIoTDevice(moveId, containerId);
        onDone(`${moveId} now reports for this container`);
      } else {
        await registerIoTDevice({ device_id: deviceId.trim(), container_id: containerId, device_type: "ESP32" });
        onDone(`Device ${deviceId.trim()} registered`);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="Link IoT device" subtitle="Choose which ESP32 sends this container's readings">
      <form onSubmit={submit} className="space-y-4">
        <div className="flex gap-4 text-sm text-slate-300">
          <label className="flex items-center gap-2">
            <input type="radio" name="link-mode" checked={mode === "move"} disabled={!movable.length} onChange={() => setMode("move")} />
            Move an existing device here
          </label>
          <label className="flex items-center gap-2">
            <input type="radio" name="link-mode" checked={mode === "new"} onChange={() => setMode("new")} />
            Register a new device ID
          </label>
        </div>

        {mode === "move" ? (
          <>
            <Field label="Device" required htmlFor="move-dev">
              <select id="move-dev" className={inputClass} value={moveId} onChange={(e) => setMoveId(e.target.value)}>
                <option value="">Select a device…</option>
                {movable.map((d) => (
                  <option key={d.id} value={d.device_id}>
                    {d.device_id} — {containerName(d.container_id)} · last seen {timeAgo(d.last_seen_at)}
                  </option>
                ))}
              </select>
            </Field>
            {picked && (
              <InlineAlert tone="warning">
                {picked.device_id}&apos;s next readings will be stored for this container.{" "}
                {picked.container_id ? `${containerName(picked.container_id)} keeps its earlier readings but receives no new ones.` : ""}{" "}
                No firmware change is needed if CONTAINER_ID in secrets.h is empty.
              </InlineAlert>
            )}
          </>
        ) : (
          <Field label="Device ID" required htmlFor="dev" hint="Must match DEVICE_ID in the ESP32 firmware settings (secrets.h).">
            <input id="dev" className={inputClass} value={deviceId} onChange={(e) => setDeviceId(e.target.value)} placeholder="e.g. ESP32-02" />
          </Field>
        )}

        {error && <p className="text-sm text-red-400">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={saving}>{mode === "move" ? "Move device here" : "Register"}</Button>
        </div>
      </form>
    </Modal>
  );
}

// Send this container's device to another container (PATCH /containers/devices/{id})
function MoveDeviceModal({ open, device, containers, currentId, onClose, onDone }) {
  const targets = containers.filter((c) => c.id !== currentId);
  const [target, setTarget] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    if (!target) return setError("Choose the container.");
    setSaving(true);
    setError("");
    try {
      await moveIoTDevice(device.device_id, target);
      onDone(target, `${device.device_id} now reports for ${targets.find((c) => c.id === target)?.container_number}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title={`Move ${device?.device_id || "device"}`} subtitle="Its next readings go to the container you choose">
      <form onSubmit={submit} className="space-y-4">
        <Field label="New container" required htmlFor="move-to">
          <select id="move-to" className={inputClass} value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">Select a container…</option>
            {targets.map((c) => <option key={c.id} value={c.id}>{c.container_number}</option>)}
          </select>
        </Field>
        <InlineAlert tone="warning">
          This container keeps its earlier readings and events but receives no new ones. The new container needs an
          active shipment, or its readings are rejected until one is assigned.
        </InlineAlert>
        {error && <p className="text-sm text-red-400">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={saving}>Move device</Button>
        </div>
      </form>
    </Modal>
  );
}

// Assign an existing shipment (POST /containers/{id}/assign)
function AssignShipmentModal({ open, containerId, shipments, onClose, onDone }) {
  const [shipmentId, setShipmentId] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    if (!shipmentId) return setError("Choose a shipment.");
    setSaving(true);
    setError("");
    try {
      await assignShipmentToContainer(containerId, shipmentId);
      onDone("Shipment assigned to this container");
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title="Assign shipment" subtitle="Readings and scans of this container are then linked to the shipment">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Shipment" required htmlFor="ship" hint="To register a new shipment, use Analyze X-ray → Inspection case.">
          <select id="ship" className={inputClass} value={shipmentId} onChange={(e) => setShipmentId(e.target.value)}>
            <option value="">Select a shipment…</option>
            {shipments.map((s) => (
              <option key={s.id} value={s.id}>{s.shipment_ref}{s.declared_contents ? ` — ${s.declared_contents}` : ""}</option>
            ))}
          </select>
        </Field>
        {error && <p className="text-sm text-red-400">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={saving}>Assign</Button>
        </div>
      </form>
    </Modal>
  );
}

function ContainerMonitoring() {
  const toast = useToast();
  const navigate = useNavigate();
  // /containers/:id opens that container; /smart-container picks one
  const { id: routeId } = useParams();
  const [modal, setModal] = useState(null); // "device" | "assign" | null

  const [containers, setContainers] = useState([]);
  const [containersLoading, setContainersLoading] = useState(true);
  const [selectedId, setSelectedId] = useState(null);
  const activeId = routeId || selectedId;

  const [container, setContainer] = useState(null);
  const [readings, setReadings] = useState([]);
  const [devices, setDevices] = useState([]);
  const [allDevices, setAllDevices] = useState([]); // every registered device (to move one here)
  const [shipments, setShipments] = useState([]);
  const [digitalTwin, setDigitalTwin] = useState(null);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [twinError, setTwinError] = useState("");
  const [warning, setWarning] = useState("");

  const requestRef = useRef(0);
  const inFlightRef = useRef(null);
  const containerIdRef = useRef(null); // container whose data is on screen

  const [listError, setListError] = useState("");
  const [listAttempt, setListAttempt] = useState(0);

  // Container list from the backend (no hard-coded container): open the one
  // last selected, else the one whose device reported most recently.
  useEffect(() => {
    let cancelled = false;

    Promise.all([listContainers(), listIoTDevices().catch(() => [])])
      .then(([data, deviceData]) => {
        if (cancelled) return;
        const list = toList(data);
        setContainers(list);
        setListError("");
        setSelectedId(pickContainer(list, toList(deviceData)));
        if (list.length === 0) setLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        setListError(err?.message || "Unable to load the container list.");
        setLoading(false);
      })
      .finally(() => {
        if (!cancelled) setContainersLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [listAttempt]);

  const loadMonitoringData = useCallback(async (containerId, manual = false, background = false) => {
    if (!containerId) return;
    // Background refresh skipped while this container's last load still runs
    if (background && inFlightRef.current === containerId) return;
    inFlightRef.current = containerId;

    const ticket = ++requestRef.current;

    let results;
    try {
      results = await Promise.allSettled([
        getContainer(containerId),
        getContainerSensorReadings(containerId, 100),
        listIoTDevices(),
        listShipments(),
        getDigitalTwin(containerId),
      ]);
    } finally {
      if (inFlightRef.current === containerId) inFlightRef.current = null;
    }
    const [c, r, d, s, t] = results;

    if (ticket !== requestRef.current) return;

    if (c.status === "rejected" && !manual && containerIdRef.current === containerId) {
      // A missed background refresh keeps the data already on screen
      setWarning(`Live refresh failed (${c.reason?.message || "network error"}); showing the last data received.`);
      setRefreshing(false);
      return;
    }

    if (c.status === "rejected") {
      setError(c.reason?.message || "Unable to load container information.");
      setContainer(null);
      setLoading(false);
      setRefreshing(false);
      if (manual) toast.error(c.reason?.message || "Refresh failed", "Container data");
      return;
    }

    const containerData = c.value;
    containerIdRef.current = containerId;
    rememberContainer(containerId);
    setContainer(containerData);
    setError("");
    setTwinError("");
    setWarning("");

    if (r.status === "fulfilled") {
      const sorted = Array.isArray(r.value)
        ? [...r.value].sort((a, b) => new Date(b.recorded_at) - new Date(a.recorded_at))
        : [];
      setReadings(sorted);
    } else {
      setReadings([]);
      setWarning(`Sensor readings could not be loaded: ${r.reason?.message}`);
    }

    const deviceList =
      d.status === "fulfilled" && Array.isArray(d.value)
        ? d.value
        : containerData.devices || [];

    setDevices(deviceList.filter((x) => x.container_id === containerId));
    setAllDevices(deviceList);
    setShipments(s.status === "fulfilled" ? toList(s.value) : []);

    if (t.status === "fulfilled") {
      setDigitalTwin(t.value);
    } else {
      setDigitalTwin(null);
      setTwinError(t.reason?.message || "Digital Twin endpoint is unavailable.");
    }

    setLoading(false);
    setRefreshing(false);

    if (manual) toast.success("Container data refreshed");
  }, [toast]);

  useEffect(() => {
    if (!activeId) return undefined;

    Promise.resolve().then(() => loadMonitoringData(activeId));

    // Background refresh: quiet (the toast is only for the Refresh button)
    const interval = setInterval(
      () => loadMonitoringData(activeId, false, true),
      REFRESH_MS
    );

    return () => {
      clearInterval(interval);
      requestRef.current += 1;
    };
  }, [activeId, loadMonitoringData]);

  const manualRefresh = () => {
    setRefreshing(true);
    loadMonitoringData(activeId, true);
  };

  const switchContainer = (id) => {
    rememberContainer(id);
    setRefreshing(true);
    navigate(`/containers/${id}`);
  };

  const actionDone = (message) => {
    setModal(null);
    toast.success(message);
    loadMonitoringData(activeId);
  };

  const latest = readings[0] || null;
  const isLive = latest?.data_source === "real";
  // Warn only when the values on screen are not real device readings
  const isSimulated = Boolean(latest) && !isLive;

  // The device that sent the latest reading is shown first
  const primaryDevice =
    devices.find((d) => d.device_id === latest?.device_id) || devices[0] || null;
  const otherDevices = devices.filter((d) => d !== primaryDevice);
  // Live status (ONLINE / STALE / OFFLINE from last_seen) from the Digital Twin
  const twinDevice = Object.fromEntries(
    (digitalTwin?.devices || []).map((d) => [d.device_id, d])
  );
  const statusOf = (d) =>
    twinDevice[d?.device_id]?.status || (d?.connection_status || "").toUpperCase() || null;
  const containerStatus = digitalTwin?.device_status || statusOf(primaryDevice);

  // Newest available value of each sensor
  const temperature = lastValue(readings, "temperature_c");
  const humidity = lastValue(readings, "humidity_percent");
  const vibration = lastValue(readings, "vibration_level");
  const olderNote = (v) =>
    v.at && latest && v.at !== latest.recorded_at
      ? `Latest reading had no value; shown from ${formatDateTime(v.at)}`
      : null;

  const lastFix = readings.find(
    (r) => r.gps_valid !== false && r.latitude != null && r.longitude != null
  );
  const location = digitalTwin?.last_known_location;
  const latestMissing = latest ? missingSensors(latest) : [];

  const shipmentById = useMemo(
    () => Object.fromEntries(shipments.map((s) => [s.id, s])),
    [shipments]
  );

  const activeAssignment = (container?.assignments || []).find(
    (a) => !a.released_at && a.assignment_status === "active"
  );

  const activeShipment = activeAssignment
    ? shipmentById[activeAssignment.shipment_id]
    : null;

  const chartData = useMemo(
    () =>
      [...readings]
        .slice(0, 30)
        .reverse()
        .map((x) => ({
          time: new Date(x.recorded_at).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          }),
          temperature: x.temperature_c,
          humidity: x.humidity_percent,
        })),
    [readings]
  );

  const hasChartData = chartData.some(
    (point) => point.temperature != null || point.humidity != null
  );

  const scanLabel = digitalTwin?.latest_scan_id
    ? shortId(digitalTwin.latest_scan_id)
    : "No scan linked";

  if (containersLoading) {
    return <LoadingSpinner label="Loading container monitoring data..." />;
  }

  if (listError || containers.length === 0) {
    return (
      <div className="space-y-5">
        <PageHeader
          icon={Container}
          title="Smart Container Monitoring"
          subtitle="CargoGuard digital twin and IoT monitoring"
        />
        {listError ? (
          <ErrorState
            title="Unable to load containers"
            message={listError}
            onRetry={() => {
              setContainersLoading(true);
              setLoading(true);
              setListAttempt((n) => n + 1);
            }}
          />
        ) : (
          <EmptyState
            icon={Container}
            title="No containers registered"
            description="Register a container (POST /containers) to start monitoring."
          />
        )}
      </div>
    );
  }

  if (loading && !container && !error) {
    return <LoadingSpinner label="Loading container monitoring data..." />;
  }

  if (error && !container) {
    return (
      <div className="space-y-5">
        <PageHeader
          icon={Container}
          title="Smart Container Monitoring"
          subtitle="CargoGuard digital twin and IoT monitoring"
        />
        <ErrorState
          title="Unable to load container data"
          message={error}
          onRetry={() => {
            setLoading(true);
            loadMonitoringData(activeId, true);
          }}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        icon={Container}
        title="Smart Container"
        subtitle="Live condition of the container during transport: sensors, device status and events."
        actions={
          <>
            {containers.length > 1 && (
              <select
                value={activeId || ""}
                onChange={(e) => switchContainer(e.target.value)}
                aria-label="Select container"
                className={`${inputClass} w-52`}
              >
                {containers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.container_number}
                  </option>
                ))}
              </select>
            )}

            <Button
              icon={RefreshCw}
              loading={refreshing}
              onClick={manualRefresh}
            >
              {refreshing ? "Refreshing..." : "Refresh data"}
            </Button>
          </>
        }
      />

      {isSimulated && (
        <InlineAlert tone="warning">
          <span className="flex items-start gap-2">
            <FlaskConical size={16} className="mt-0.5 shrink-0" />
            <span>
              <strong>Not live hardware data.</strong> The latest reading source is{" "}
              <strong>{latest?.data_source}</strong>, so the values shown are not
              confirmed live ESP32 readings.
            </span>
          </span>
        </InlineAlert>
      )}

      {warning && <InlineAlert tone="warning">{warning}</InlineAlert>}

      <Card>
        <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
          <div>
            <p className="text-sm text-slate-400">Monitored container</p>
            <h2 className="mt-1 text-2xl font-bold text-white">
              {container?.container_number || "Container"}
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              Type: {displayValue(container?.container_type)} · Seal:{" "}
              {displayValue(container?.seal_number)}
            </p>
            <p className="mt-1 text-sm text-slate-400">
              Data:{" "}
              <span className="font-semibold text-slate-200">
                {!latest
                  ? "No readings yet"
                  : isLive
                    ? `Live ESP32 readings (${latest.device_id || "device"})`
                    : `${humanize(latest.data_source)} readings`}
              </span>
              {" · "}auto-refresh every {REFRESH_MS / 1000} s
            </p>
          </div>

          <div className="flex flex-col items-start gap-3 md:items-end">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="green">
                {humanize(container?.status || "registered")}
              </Badge>
              <ConnectionPill status={containerStatus} />
            </div>
            <div className="flex flex-wrap gap-2">
              {devices.length === 0 && (
                <Button variant="secondary" onClick={() => setModal("device")}>Link device</Button>
              )}
              {!activeShipment && (
                <Button variant="secondary" onClick={() => setModal("assign")}>Assign shipment</Button>
              )}
              <Link
                to={`/analyze?container=${activeId}`}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-blue-950/20 transition hover:bg-blue-500"
              >
                {activeShipment ? "Open inspection" : "Start inspection"}
              </Link>
            </div>
          </div>
        </div>
      </Card>

      {modal === "device" && (
        <LinkDeviceModal
          open
          containerId={activeId}
          allDevices={allDevices}
          containerName={(id) => containers.find((c) => c.id === id)?.container_number || "no container"}
          onClose={() => setModal(null)}
          onDone={actionDone}
        />
      )}
      {modal === "move" && primaryDevice && (
        <MoveDeviceModal
          open
          device={primaryDevice}
          containers={containers}
          currentId={activeId}
          onClose={() => setModal(null)}
          onDone={(targetId, message) => {
            setModal(null);
            toast.success(message);
            switchContainer(targetId);
          }}
        />
      )}
      <AssignShipmentModal
        open={modal === "assign"}
        containerId={activeId}
        shipments={shipments}
        onClose={() => setModal(null)}
        onDone={actionDone}
      />

      <DigitalTwinSection
        digitalTwin={digitalTwin}
        scanLabel={scanLabel}
      />

      {twinError && (
        <InlineAlert tone="warning">
          Digital Twin information could not be loaded: {twinError}. The sensor
          dashboard remains available.
        </InlineAlert>
      )}

      <section>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xl font-bold text-white">
            Latest sensor readings
          </h2>
          <span className="rounded-full border border-cyan-500/20 bg-cyan-500/10 px-3 py-1 text-xs font-semibold text-cyan-300">
            {latest ? `Last reading ${timeAgo(latest.recorded_at)}` : "No readings yet"}
          </span>
        </div>

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            index={0}
            title="Temperature"
            value={fmt(temperature.value, 1)}
            unit="°C"
            icon={Thermometer}
            color="bg-red-500/10 text-red-300"
            description={olderNote(temperature) || "DHT22 container temperature"}
          />
          <MetricCard
            index={1}
            title="Humidity"
            value={fmt(humidity.value, 1)}
            unit="%"
            icon={Droplets}
            color="bg-blue-500/10 text-blue-300"
            description={olderNote(humidity) || "DHT22 relative humidity"}
          />
          <MetricCard
            index={2}
            title="Door status"
            value={
              latest?.door_open === true
                ? "Open"
                : latest?.door_open === false
                  ? "Closed"
                  : "Unknown"
            }
            icon={latest?.door_open === true ? DoorOpen : DoorClosed}
            color="bg-amber-500/10 text-amber-300"
            description="KW12 magnetic door switch"
          />
          <MetricCard
            index={3}
            title="Vibration"
            value={fmt(vibration.value, 2)}
            unit="m/s²"
            icon={Activity}
            color="bg-violet-500/10 text-violet-300"
            description={olderNote(vibration) || "Deviation from gravity (0 = still)"}
          />
        </div>

        {digitalTwin?.sensor_data_status && digitalTwin.sensor_data_status !== "AVAILABLE" && (
          <div className="mt-4">
            <InlineAlert tone="warning">{digitalTwin.message}</InlineAlert>
          </div>
        )}
      </section>

      <Card>
        <SectionHeader
          icon={Gauge}
          title="Motion, tilt and GPS"
          subtitle="MPU6050 and GPS NEO-6M values from the latest reading"
          action={
            latest && (
              <Badge tone={latest.data_quality === "complete" ? "green" : "amber"}>
                Data {latest.data_quality || "unverified"}
              </Badge>
            )
          }
        />

        {!latest ? (
          <EmptyState icon={Gauge} title="No readings yet" />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
              <InfoCard
                title="Accelerometer X / Y / Z (m/s²)"
                value={`${fmt(latest.accel_x, 2)} / ${fmt(latest.accel_y, 2)} / ${fmt(latest.accel_z, 2)}`}
                icon={Activity}
              />
              <InfoCard
                title="Gyroscope X / Y / Z (°/s)"
                value={`${fmt(latest.gyro_x, 2)} / ${fmt(latest.gyro_y, 2)} / ${fmt(latest.gyro_z, 2)}`}
                icon={RefreshCw}
              />
              <InfoCard
                title="Tilt"
                value={
                  latest.tilt != null
                    ? `${fmt(latest.tilt, 1)}°`
                    : latest.accel_x != null
                      ? "Not calculated (container moving)"
                      : "No accelerometer data"
                }
                icon={RotateCcw}
              />
              <InfoCard
                title="GPS"
                value={
                  latest.gps_valid === false || latest.latitude == null
                    ? "No fix (searching satellites)"
                    : `Fix: ${fmt(latest.latitude, 6)}, ${fmt(latest.longitude, 6)}`
                }
                icon={MapPin}
              />
            </div>

            <p className="mt-4 text-xs text-slate-400">
              {latestMissing.length === 0
                ? "All sensors reported a value in the latest reading."
                : `Not in the latest reading: ${latestMissing.join(", ")}. ` +
                  "Data quality is “partial” whenever a sensor value is missing."}
            </p>
          </>
        )}
      </Card>

      <Card>
        <SectionHeader
          icon={AlertTriangle}
          title="Container event history"
          subtitle="Events detected from this container's readings (door, vibration, tilt, temperature, data gaps)"
        />
        {(digitalTwin?.recent_events || []).length === 0 ? (
          <p className="text-sm text-slate-400">
            No sensor events recorded for this container. A missing reading is shown as a data gap,
            never as suspicious activity by itself.
          </p>
        ) : (
          <div className="space-y-2">
            {digitalTwin.recent_events.map((e) => (
              <div
                key={e.id}
                className="flex flex-col gap-1 rounded-xl border border-slate-700 bg-slate-950/50 p-3 text-sm sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={e.severity === "ALERT" ? "red" : "amber"}>{e.severity}</Badge>
                  <span className="font-semibold text-slate-100">{humanize(e.event_type)}</span>
                  <span className="text-slate-400">{e.message}</span>
                </div>
                <span className="whitespace-nowrap text-xs text-slate-500">
                  {formatDateTime(e.started_at)}
                  {e.ended_at ? ` → ${formatDateTime(e.ended_at)}` : " (ongoing)"}
                  {e.review_status ? ` · ${humanize(e.review_status).toLowerCase()}` : ""}
                </span>
              </div>
            ))}
            <p className="pt-1 text-xs text-slate-500">
              Newest {digitalTwin.recent_events.length} events. Events are reviewed in the inspection results of their shipment.
            </p>
          </div>
        )}
      </Card>

      <Card>
        <SectionHeader
          icon={Activity}
          title="Temperature and humidity trend"
          subtitle={`Last ${Math.min(readings.length, 30)} readings received`}
        />

        {!hasChartData ? (
          <EmptyState
            icon={Activity}
            title="Not enough data to chart"
            description="Sensor readings will be plotted here as they arrive."
          />
        ) : (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={chartData}
                margin={{ top: 8, right: 12, left: -16, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                <XAxis
                  dataKey="time"
                  fontSize={11}
                  tickLine={false}
                  stroke="#94a3b8"
                />
                <YAxis
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                  stroke="#94a3b8"
                />
                <Tooltip
                  contentStyle={{
                    background: "#0f2038",
                    border: "1px solid #334155",
                    borderRadius: "12px",
                    color: "#f1f5f9",
                  }}
                />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="temperature"
                  name="Temperature (°C)"
                  stroke="#fb7185"
                  strokeWidth={2}
                  dot={false}
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey="humidity"
                  name="Humidity (%)"
                  stroke="#22d3ee"
                  strokeWidth={2}
                  dot={false}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <SectionHeader icon={Cpu} title="IoT device information" />

          {devices.length === 0 ? (
            <EmptyState
              icon={WifiOff}
              title="No IoT device linked"
              description="Use Link device above to move your ESP32 here or register a new device ID."
            />
          ) : (
            <div className="space-y-4">
              <InfoCard
                title="Device ID"
                value={primaryDevice.device_id}
                icon={Wifi}
              />

              <div className="grid grid-cols-2 gap-4">
                <InfoCard
                  title="Device type"
                  value={primaryDevice.device_type}
                  icon={Cpu}
                />
                <div className="rounded-xl border border-slate-700 bg-slate-950/50 p-4">
                  <div className="flex items-center gap-2 text-slate-400">
                    <Activity size={16} className="text-cyan-300" />
                    <span className="text-sm">Connection</span>
                  </div>
                  <div className="mt-2">
                    <Badge tone={STATUS_TONE[statusOf(primaryDevice)] || "slate"}>
                      {statusOf(primaryDevice) || "unknown"}
                    </Badge>
                  </div>
                </div>
              </div>

              <InfoCard
                title="Last seen"
                value={`${formatDateTime(primaryDevice.last_seen_at)} (${timeAgo(primaryDevice.last_seen_at)})`}
                icon={Clock}
              />

              {containers.length > 1 && (
                <Button variant="secondary" onClick={() => setModal("move")}>
                  Move {primaryDevice.device_id} to another container
                </Button>
              )}

              {otherDevices.length > 0 && (
                <p className="text-xs text-slate-500">
                  Also linked:{" "}
                  {otherDevices
                    .map((d) => `${d.device_id} (${(statusOf(d) || "unknown").toLowerCase()})`)
                    .join(", ")}
                </p>
              )}
            </div>
          )}
        </Card>

        <Card>
          <SectionHeader icon={Box} title="Shipment information" />

          {!activeShipment ? (
            <EmptyState
              icon={Box}
              title="No active shipment"
              description="No shipment is currently assigned to this container."
            />
          ) : (
            <div className="space-y-4">
              <InfoCard
                title="Shipment reference"
                value={activeShipment.shipment_ref}
                icon={Box}
              />
              <InfoCard
                title="Declared contents"
                value={displayValue(activeShipment.declared_contents)}
                icon={Container}
              />
            </div>
          )}

          <div className="mt-4">
            <InfoCard
              title="Last known location"
              value={
                location
                  ? `${fmt(location.latitude, 6)}, ${fmt(location.longitude, 6)}` +
                    (lastFix
                      ? ` · GPS fix ${formatDateTime(lastFix.recorded_at)} (${lastFix.data_source})`
                      : location.recorded_at
                        ? ` · GPS fix ${formatDateTime(location.recorded_at)}`
                        : " · stored on the container record, not from a GPS fix")
                  : "No GPS fix received yet"
              }
              icon={MapPin}
            />
          </div>
        </Card>
      </div>

      <Card padded={false} className="overflow-hidden">
        <div className="flex flex-col justify-between gap-2 border-b border-slate-700 p-5 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-lg font-bold text-white">
              Recent sensor history
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Recent readings received by CargoGuard
            </p>
          </div>
          <span className="text-sm text-slate-400">
            {readings.length} records
          </span>
        </div>

        {readings.length === 0 ? (
          <EmptyState
            icon={AlertCircle}
            title="No sensor readings available yet"
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1040px] text-left text-sm">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-semibold">Device time</th>
                  <th className="px-5 py-3 font-semibold">Received (server)</th>
                  <th className="px-5 py-3 font-semibold">Temperature</th>
                  <th className="px-5 py-3 font-semibold">Humidity</th>
                  <th className="px-5 py-3 font-semibold">Door</th>
                  <th className="px-5 py-3 font-semibold">Vibration</th>
                  <th className="px-5 py-3 font-semibold">Tilt</th>
                  <th className="px-5 py-3 font-semibold">GPS</th>
                  <th className="px-5 py-3 font-semibold">Source</th>
                  <th className="px-5 py-3 font-semibold">Data quality</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {readings.slice(0, 10).map((x) => (
                  <tr key={x.id} className="transition hover:bg-slate-800/40">
                    <td className="whitespace-nowrap px-5 py-3.5 text-slate-400">
                      {formatDateTime(x.recorded_at)}
                    </td>
                    <td className="whitespace-nowrap px-5 py-3.5 text-slate-500">
                      {formatDateTime(x.created_at)}
                    </td>
                    <td className="px-5 py-3.5 font-medium text-slate-200">
                      {fmt(x.temperature_c, 1)} °C
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {fmt(x.humidity_percent, 1)}%
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {x.door_open == null
                        ? "Unknown"
                        : x.door_open
                          ? "Open"
                          : "Closed"}
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {fmt(x.vibration_level, 2)}
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {x.tilt != null ? `${fmt(x.tilt, 1)}°` : "--"}
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {x.latitude != null && x.longitude != null ? "Fix" : "No fix"}
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge tone={x.data_source === "real" ? "green" : "blue"}>
                        {x.data_source || "unknown"}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 text-slate-400">
                      <span className="capitalize">{x.data_quality || "unverified"}</span>
                      {x.data_quality === "partial" && missingSensors(x).length > 0 && (
                        <span className="block text-xs text-slate-500">
                          no {missingSensors(x).join(", ")}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {(container?.assignments || []).length > 0 && (
        <Card padded={false} className="overflow-hidden">
          <div className="border-b border-slate-700 p-5">
            <h2 className="text-lg font-bold text-white">
              Shipment assignment history
            </h2>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left text-sm">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-semibold">Shipment</th>
                  <th className="px-5 py-3 font-semibold">Assigned</th>
                  <th className="px-5 py-3 font-semibold">Released</th>
                  <th className="px-5 py-3 font-semibold">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {[...container.assignments]
                  .sort(
                    (a, b) =>
                      new Date(b.assigned_at) - new Date(a.assigned_at)
                  )
                  .map((a) => (
                    <tr key={a.id} className="hover:bg-slate-800/40">
                      <td className="px-5 py-3.5 font-semibold text-slate-200">
                        {shipmentById[a.shipment_id]?.shipment_ref ||
                          shortId(a.shipment_id)}
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 text-slate-400">
                        {formatDateTime(a.assigned_at)}
                      </td>
                      <td className="whitespace-nowrap px-5 py-3.5 text-slate-400">
                        {a.released_at ? formatDateTime(a.released_at) : "—"}
                      </td>
                      <td className="px-5 py-3.5">
                        <Badge tone={a.assignment_status === "active" ? "green" : "slate"}>
                          {a.assignment_status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

    </div>
  );
}

export default ContainerMonitoring;
