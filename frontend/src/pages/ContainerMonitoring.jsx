
import { useCallback, useEffect, useState } from "react";

import {
  Activity,
  AlertCircle,
  Box,
  CheckCircle2,
  Clock,
  Container,
  DoorClosed,
  DoorOpen,
  Droplets,
  MapPin,
  RefreshCw,
  Thermometer,
  Wifi,
  WifiOff,
  ShieldAlert,
  ScanSearch,
} from "lucide-react";

import {
  getContainer,
  getContainerSensorReadings,
  getDigitalTwin,
  listContainers,
  listIoTDevices,
  listShipments,
  moveIoTDevice,
  DEMO_CONTAINER_ID,
} from "../services/api";

// =====================================================
// HELPERS
// =====================================================

function formatDate(value) {
  if (!value) return "Not available";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Not available";
  }

  return date.toLocaleString();
}

function displayValue(value, fallback = "Not available") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }

  return value;
}

// =====================================================
// REUSABLE METRIC CARD
// =====================================================

function MetricCard({
  title,
  value,
  unit,
  icon: Icon,
  description,
  color,
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-slate-500">
          {title}
        </p>

        <div className={`rounded-xl p-3 ${color}`}>
          <Icon size={21} />
        </div>
      </div>

      <div className="mt-5 flex items-baseline gap-1">
        <h2 className="text-3xl font-bold text-slate-900">
          {value}
        </h2>

        {unit && (
          <span className="text-sm font-medium text-slate-500">
            {unit}
          </span>
        )}
      </div>

      <p className="mt-2 text-xs text-slate-500">
        {description}
      </p>
    </div>
  );
}

// =====================================================
// REUSABLE INFORMATION CARD
// =====================================================

function InfoCard({ title, value, icon: Icon }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2 text-slate-500">
        <Icon size={17} />
        <span className="text-sm">{title}</span>
      </div>

      <p className="mt-3 break-words font-semibold text-slate-900">
        {value}
      </p>
    </div>
  );
}

// =====================================================
// STATUS BADGE
// =====================================================

function StatusBadge({ value, type = "default" }) {
  const styles = {
    success: "bg-green-100 text-green-700",
    warning: "bg-amber-100 text-amber-700",
    danger: "bg-red-100 text-red-700",
    info: "bg-blue-100 text-blue-700",
    default: "bg-slate-100 text-slate-600",
  };

  return (
    <span
      className={`inline-flex rounded-full px-3 py-1 text-xs font-semibold ${
        styles[type] || styles.default
      }`}
    >
      {value}
    </span>
  );
}

// =====================================================
// DIGITAL TWIN SECTION
// =====================================================

function DigitalTwinSection({ digitalTwin }) {
  const inspectionStatus =
    digitalTwin?.inspection_status || "pending";

  const riskLevel =
    digitalTwin?.risk_level || "unknown";

  const riskType =
    riskLevel.toLowerCase() === "high"
      ? "danger"
      : riskLevel.toLowerCase() === "medium"
        ? "warning"
        : riskLevel.toLowerCase() === "low"
          ? "success"
          : "default";

  const inspectionType =
    inspectionStatus.toLowerCase() === "completed"
      ? "success"
      : inspectionStatus.toLowerCase() === "pending"
        ? "warning"
        : "info";

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="mb-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-bold text-slate-900">
            Digital Twin Status
          </h2>

          <p className="mt-1 text-sm text-slate-500">
            Digital representation of the physical container
          </p>
        </div>

        <StatusBadge
          value={
            digitalTwin
              ? "Twin data connected"
              : "Twin data unavailable"
          }
          type={digitalTwin ? "success" : "warning"}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <InfoCard
          title="Physical Status"
          value={displayValue(digitalTwin?.physical_status, "Unknown")}
          icon={Container}
        />

        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-slate-500">
            <CheckCircle2 size={17} />
            <span className="text-sm">Inspection Status</span>
          </div>

          <div className="mt-3">
            <StatusBadge
              value={inspectionStatus}
              type={inspectionType}
            />
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-slate-500">
            <ShieldAlert size={17} />
            <span className="text-sm">Risk Level</span>
          </div>

          <div className="mt-3">
            <StatusBadge value={riskLevel} type={riskType} />
          </div>
        </div>

        <InfoCard
          title="Latest X-ray Scan"
          value={
            digitalTwin?.latest_scan_id
              ? digitalTwin.latest_scan_id
              : "No scan linked"
          }
          icon={ScanSearch}
        />
      </div>

      <div className="mt-5 rounded-xl bg-slate-50 p-4">
        <p className="text-sm font-semibold text-slate-700">
          Cargo Layout
        </p>

        <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-words rounded-lg bg-white p-3 text-xs text-slate-700">
          {JSON.stringify(
            digitalTwin?.cargo_layout ?? {},
            null,
            2
          )}
        </pre>
      </div>

      <p className="mt-4 text-xs text-slate-500">
        Last Digital Twin update:{" "}
        {formatDate(digitalTwin?.last_updated_at)}
      </p>
    </div>
  );
}

// =====================================================
// MAIN CONTAINER MONITORING COMPONENT
// =====================================================

function ContainerMonitoring() {
  const [container, setContainer] = useState(null);
  const [readings, setReadings] = useState([]);
  const [device, setDevice] = useState(null);
  const [shipment, setShipment] = useState(null);
  const [digitalTwin, setDigitalTwin] = useState(null);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [twinError, setTwinError] = useState("");

  // Container shown on this page (CG-CON-002 by default) and the devices
  // that can be linked to it
  const [selectedId, setSelectedId] = useState(DEMO_CONTAINER_ID);
  const [containers, setContainers] = useState([]);
  const [allDevices, setAllDevices] = useState([]);
  const [linkDeviceId, setLinkDeviceId] = useState("");
  const [linking, setLinking] = useState(false);
  const [linkMessage, setLinkMessage] = useState(null);

  // ===================================================
  // LOAD ALL MONITORING DATA
  // ===================================================

  const loadMonitoringData = useCallback(async (manual = false) => {
    if (manual) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }

    setError("");
    setTwinError("");

    try {
      const results = await Promise.allSettled([
        getContainer(selectedId),
        getContainerSensorReadings(selectedId, 100),
        listIoTDevices(),
        listShipments(),
        getDigitalTwin(selectedId),
      ]);

      const [
        containerResult,
        readingsResult,
        devicesResult,
        shipmentsResult,
        digitalTwinResult,
      ] = results;

      if (containerResult.status === "rejected") {
        throw containerResult.reason;
      }

      if (readingsResult.status === "rejected") {
        throw readingsResult.reason;
      }

      const containerData = containerResult.value;
      const readingsData = readingsResult.value;

      const deviceList =
        devicesResult.status === "fulfilled" &&
        Array.isArray(devicesResult.value)
          ? devicesResult.value
          : containerData.devices || [];

      const shipmentList =
        shipmentsResult.status === "fulfilled" &&
        Array.isArray(shipmentsResult.value)
          ? shipmentsResult.value
          : [];

      const sortedReadings = Array.isArray(readingsData)
        ? [...readingsData].sort(
            (a, b) =>
              new Date(b.recorded_at) -
              new Date(a.recorded_at)
          )
        : [];

      const activeAssignment = (
        containerData.assignments || []
      ).find(
        (assignment) =>
          !assignment.released_at &&
          assignment.assignment_status === "active"
      );

      const matchedDevice =
        deviceList.find(
          (item) =>
            item.container_id === selectedId
        ) || null;

      const matchedShipment = activeAssignment
        ? shipmentList.find(
            (item) =>
              item.id === activeAssignment.shipment_id
          ) || null
        : null;

      setContainer(containerData);
      setReadings(sortedReadings);
      setDevice(matchedDevice);
      setAllDevices(deviceList);
      setShipment(matchedShipment);

      if (digitalTwinResult.status === "fulfilled") {
        setDigitalTwin(digitalTwinResult.value);
      } else {
        setDigitalTwin(null);
        setTwinError(
          digitalTwinResult.reason?.message ||
            "Digital Twin endpoint is unavailable."
        );
      }
    } catch (err) {
      console.error("Container monitoring error:", err);

      setError(
        err.message ||
          "Unable to load container information."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [selectedId]);

  // ===================================================
  // AUTOMATIC REFRESH
  // ===================================================

  useEffect(() => {
    loadMonitoringData();

    const interval = setInterval(() => {
      loadMonitoringData(true);
    }, 30000);

    return () => clearInterval(interval);
  }, [loadMonitoringData]);

  // Registered containers for the selector (loaded once)
  useEffect(() => {
    listContainers()
      .then((data) => setContainers(Array.isArray(data) ? data : []))
      .catch(() => setContainers([]));
  }, []);

  const containerNumber = (id) =>
    containers.find((item) => item.id === id)?.container_number ||
    "no container";

  // ===================================================
  // LINK A DEVICE TO THIS CONTAINER
  // PATCH /containers/devices/{device_id}: its next readings are
  // stored for this container; the old container keeps its history
  // ===================================================

  const linkDevice = async () => {
    if (!linkDeviceId || linking) return;

    setLinking(true);
    setLinkMessage(null);

    try {
      await moveIoTDevice(linkDeviceId, selectedId);
      setLinkMessage({
        type: "success",
        text: `${linkDeviceId} is now linked to this container. Its next readings will appear here.`,
      });
      setLinkDeviceId("");
      await loadMonitoringData(true);
    } catch (err) {
      setLinkMessage({
        type: "error",
        text: err.message || "Unable to link the device.",
      });
    } finally {
      setLinking(false);
    }
  };

  const linkableDevices = allDevices.filter(
    (item) => item.container_id !== selectedId
  );

  // ===================================================
  // DERIVED DATA
  // ===================================================

  const latestReading =
    readings.length > 0 ? readings[0] : null;

  const isOnline =
    device?.connection_status === "online";

  const containerName =
    container?.container_number || "CG-CON-002";

  const dataSource =
    latestReading?.data_source || "No readings";

  const monitoringMode =
    container?.monitoring_mode || "Not available";

  // ===================================================
  // LOADING SCREEN
  // ===================================================

  if (loading) {
    return (
      <div className="flex min-h-[400px] items-center justify-center">
        <div className="text-center">
          <RefreshCw
            className="mx-auto animate-spin text-blue-600"
            size={32}
          />

          <p className="mt-4 text-slate-500">
            Loading container monitoring data...
          </p>
        </div>
      </div>
    );
  }

  // ===================================================
  // ERROR SCREEN
  // ===================================================

  if (error && !container) {
    return (
      <div className="rounded-2xl border border-red-200 bg-red-50 p-6">
        <div className="flex items-center gap-3 text-red-700">
          <AlertCircle size={24} />

          <h2 className="font-semibold">
            Unable to load container data
          </h2>
        </div>

        <p className="mt-3 text-sm text-red-600">
          {error}
        </p>

        <button
          onClick={() => loadMonitoringData(true)}
          className="mt-5 rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700"
        >
          Try again
        </button>
      </div>
    );
  }

  // ===================================================
  // MAIN DASHBOARD
  // ===================================================

  return (
    <div className="space-y-7">

      {/* PAGE HEADER */}

      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div>
          <div className="flex items-center gap-2">
            <Container className="text-blue-600" size={27} />

            <h1 className="text-3xl font-bold text-slate-900">
              Smart Container Monitoring
            </h1>
          </div>

          <p className="mt-2 text-slate-500">
            CargoGuard Digital Twin and IoT Monitoring
          </p>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          {containers.length > 1 && (
            <select
              value={selectedId}
              onChange={(e) => {
                setLinkMessage(null);
                setSelectedId(e.target.value);
              }}
              aria-label="Select container"
              className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm font-semibold text-slate-700 shadow-sm outline-none focus:border-blue-500"
            >
              {containers.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.container_number}
                </option>
              ))}
            </select>
          )}

          <button
            onClick={() => loadMonitoringData(true)}
            disabled={refreshing}
            className="flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-60"
          >
            <RefreshCw
              size={17}
              className={refreshing ? "animate-spin" : ""}
            />

            {refreshing ? "Refreshing..." : "Refresh Data"}
          </button>
        </div>
      </div>

      {/* CONTAINER INFORMATION */}

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
          <div>
            <p className="text-sm text-slate-500">
              Monitored container
            </p>

            <h2 className="mt-1 text-2xl font-bold text-slate-900">
              {containerName}
            </h2>

            <p className="mt-2 text-sm text-slate-500">
              Container type:{" "}
              {displayValue(container?.container_type)}
            </p>

            <p className="mt-1 text-sm text-slate-500">
              Monitoring mode: {monitoringMode}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <StatusBadge
              value="Registered"
              type="success"
            />

            <span
              className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold ${
                isOnline
                  ? "bg-green-100 text-green-700"
                  : "bg-slate-100 text-slate-600"
              }`}
            >
              {isOnline ? (
                <Wifi size={16} />
              ) : (
                <WifiOff size={16} />
              )}

              {device
                ? device.connection_status
                : "Device unavailable"}
            </span>
          </div>
        </div>
      </div>

      {/* GENERAL ERROR */}

      {error && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Some additional information could not be loaded:{" "}
          {error}
        </div>
      )}

      {/* DIGITAL TWIN */}

      <DigitalTwinSection digitalTwin={digitalTwin} />

      {twinError && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Digital Twin information could not be loaded:{" "}
          {twinError}
          <p className="mt-1">
            The sensor dashboard remains available. We will
            verify the Digital Twin API endpoint separately.
          </p>
        </div>
      )}

      {/* LIVE SENSOR METRICS */}

      <div>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xl font-bold text-slate-900">
            Live Sensor Readings
          </h2>

          <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
            Latest available reading
          </span>
        </div>

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
          <MetricCard
            title="Temperature"
            value={latestReading?.temperature_c ?? "--"}
            unit="°C"
            icon={Thermometer}
            color="bg-red-50 text-red-600"
            description="Container temperature"
          />

          <MetricCard
            title="Humidity"
            value={latestReading?.humidity_percent ?? "--"}
            unit="%"
            icon={Droplets}
            color="bg-blue-50 text-blue-600"
            description="Relative humidity"
          />

          <MetricCard
            title="Door Status"
            value={
              latestReading?.door_open === true
                ? "Open"
                : latestReading?.door_open === false
                  ? "Closed"
                  : "Unknown"
            }
            icon={
              latestReading?.door_open === true
                ? DoorOpen
                : DoorClosed
            }
            color="bg-green-50 text-green-600"
            description="Magnetic door sensor"
          />

          <MetricCard
            title="Vibration"
            value={latestReading?.vibration_level ?? "--"}
            icon={Activity}
            color="bg-purple-50 text-purple-600"
            description="Recorded vibration level"
          />
        </div>
      </div>

      {/* DEVICE AND SHIPMENT INFORMATION */}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">

        {/* IOT DEVICE */}

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-5 text-lg font-bold text-slate-900">
            IoT Device Information
          </h2>

          <div className="space-y-4">
            <InfoCard
              title="Device ID"
              value={device?.device_id || "Not available"}
              icon={Wifi}
            />

            <InfoCard
              title="Device Type"
              value={device?.device_type || "Not available"}
              icon={Container}
            />

            <InfoCard
              title="Connection Status"
              value={
                device?.connection_status || "Not available"
              }
              icon={Activity}
            />

            <InfoCard
              title="Last Seen"
              value={formatDate(device?.last_seen_at)}
              icon={Clock}
            />
          </div>

          {/* LINK A DEVICE */}

          <div className="mt-5 rounded-xl border border-slate-200 bg-slate-50 p-4">
            <p className="text-sm font-semibold text-slate-800">
              Link a device to this container
            </p>

            <p className="mt-1 text-xs text-slate-500">
              The device&apos;s next readings are stored for this container.
              The container it came from keeps its earlier readings.
              The container needs an active shipment for readings to be stored.
            </p>

            {linkableDevices.length === 0 ? (
              <p className="mt-3 text-sm text-slate-500">
                No other registered device to link.
              </p>
            ) : (
              <div className="mt-3 flex flex-col gap-3 sm:flex-row">
                <select
                  value={linkDeviceId}
                  onChange={(e) => setLinkDeviceId(e.target.value)}
                  aria-label="Device to link"
                  className="flex-1 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-700 outline-none focus:border-blue-500"
                >
                  <option value="">Select a device...</option>
                  {linkableDevices.map((item) => (
                    <option key={item.id} value={item.device_id}>
                      {item.device_id} (currently {containerNumber(item.container_id)})
                    </option>
                  ))}
                </select>

                <button
                  onClick={linkDevice}
                  disabled={!linkDeviceId || linking}
                  className="flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 disabled:opacity-60"
                >
                  <Wifi size={16} />
                  {linking ? "Linking..." : "Link device"}
                </button>
              </div>
            )}

            {linkMessage && (
              <p
                className={`mt-3 rounded-lg border px-3 py-2 text-sm ${
                  linkMessage.type === "success"
                    ? "border-green-200 bg-green-50 text-green-700"
                    : "border-red-200 bg-red-50 text-red-700"
                }`}
              >
                {linkMessage.text}
              </p>
            )}
          </div>
        </div>

        {/* SHIPMENT */}

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-5 text-lg font-bold text-slate-900">
            Shipment Information
          </h2>

          <div className="space-y-4">
            <InfoCard
              title="Shipment Reference"
              value={
                shipment?.shipment_ref || "Not available"
              }
              icon={Box}
            />

            <InfoCard
              title="Declared Contents"
              value={
                shipment?.declared_contents ||
                "Not available"
              }
              icon={Container}
            />

            <InfoCard
              title="Monitoring Mode"
              value={monitoringMode}
              icon={Wifi}
            />

            <InfoCard
              title="Container Location"
              value={
                container?.current_latitude != null &&
                container?.current_longitude != null
                  ? `${container.current_latitude}, ${container.current_longitude}`
                  : "GPS unavailable"
              }
              icon={MapPin}
            />
          </div>
        </div>
      </div>

      {/* RECENT SENSOR HISTORY */}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-col justify-between gap-2 border-b border-slate-200 p-5 sm:flex-row sm:items-center">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Recent Sensor History
            </h2>

            <p className="mt-1 text-sm text-slate-500">
              Recent readings received by CargoGuard
            </p>
          </div>

          <span className="text-sm text-slate-500">
            {readings.length} records
          </span>
        </div>

        {readings.length === 0 ? (
          <div className="p-8 text-center text-slate-500">
            No sensor readings available yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-5 py-4 font-semibold">
                    Time
                  </th>
                  <th className="px-5 py-4 font-semibold">
                    Temperature
                  </th>
                  <th className="px-5 py-4 font-semibold">
                    Humidity
                  </th>
                  <th className="px-5 py-4 font-semibold">
                    Door
                  </th>
                  <th className="px-5 py-4 font-semibold">
                    Vibration
                  </th>
                  <th className="px-5 py-4 font-semibold">
                    Source
                  </th>
                  <th className="px-5 py-4 font-semibold">
                    Data Quality
                  </th>
                </tr>
              </thead>

              <tbody className="divide-y divide-slate-100">
                {readings.slice(0, 10).map((reading) => (
                  <tr
                    key={reading.id}
                    className="hover:bg-slate-50"
                  >
                    <td className="whitespace-nowrap px-5 py-4 text-slate-600">
                      {formatDate(reading.recorded_at)}
                    </td>

                    <td className="px-5 py-4 font-medium text-slate-900">
                      {reading.temperature_c ?? "--"} °C
                    </td>

                    <td className="px-5 py-4 text-slate-700">
                      {reading.humidity_percent ?? "--"}%
                    </td>

                    <td className="px-5 py-4 text-slate-700">
                      {reading.door_open == null
                        ? "Unknown"
                        : reading.door_open
                          ? "Open"
                          : "Closed"}
                    </td>

                    <td className="px-5 py-4 text-slate-700">
                      {reading.vibration_level ?? "--"}
                    </td>

                    <td className="px-5 py-4">
                      <StatusBadge
                        value={
                          reading.data_source || "unknown"
                        }
                        type={
                          reading.data_source === "real"
                            ? "success"
                            : "info"
                        }
                      />
                    </td>

                    <td className="px-5 py-4">
                      {reading.data_quality || "unverified"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* DATA INFORMATION */}

      <div className="flex flex-col justify-between gap-2 rounded-xl bg-slate-100 p-4 text-sm text-slate-600 sm:flex-row">
        <p>
          Data source: <strong>{dataSource}</strong>
        </p>

        <p>
          Last reading:{" "}
          <strong>
            {formatDate(latestReading?.recorded_at)}
          </strong>
        </p>

        <p>
          Auto-refresh: <strong>30 seconds</strong>
        </p>
      </div>

    </div>
  );
}

export default ContainerMonitoring;
