
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  Activity, AlertCircle, Box, CheckCircle2, Clock, Container,
  DoorClosed, DoorOpen, Droplets, MapPin, RefreshCw, Thermometer,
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
  DEMO_CONTAINER_ID,
} from "../services/api";

import { useToast } from "../context/ToastContext";
import { PageHeader, Card, SectionHeader, Button, inputClass } from "../components/ui/Card";
import { Badge, RiskBadge } from "../components/ui/Badge";
import { EmptyState, ErrorState, InlineAlert } from "../components/ui/States";
import LoadingSpinner from "../components/LoadingSpinner";
import {
  displayValue, formatDateTime, humanize, shortId, toList,
} from "../utils/helpers";

const REFRESH_MS = 30000;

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
  const online = status === "online";
  return (
    <span className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-1.5 text-sm font-semibold ${
      online
        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
        : "border-slate-600 bg-slate-800 text-slate-300"
    }`}>
      {online ? <Wifi size={15} /> : <WifiOff size={15} />}
      {status || "No device"}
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

      <div className="mt-5 rounded-xl border border-slate-700 bg-slate-950/50 p-4">
        <p className="text-sm font-semibold text-slate-100">Cargo layout</p>
        {hasLayout ? (
          <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-words rounded-lg border border-slate-700 bg-slate-900 p-3 text-xs text-cyan-100">
            {JSON.stringify(layout, null, 2)}
          </pre>
        ) : (
          <p className="mt-2 text-sm text-slate-400">
            No cargo layout data has been stored for this container.
          </p>
        )}
      </div>

      <p className="mt-4 text-xs text-slate-500">
        Last Digital Twin update: {formatDateTime(digitalTwin?.last_updated_at)}
      </p>
    </Card>
  );
}

function ContainerMonitoring() {
  const toast = useToast();

  const [containers, setContainers] = useState([]);
  const [containersLoading, setContainersLoading] = useState(true);
  const [selectedId, setSelectedId] = useState(null);

  const [container, setContainer] = useState(null);
  const [readings, setReadings] = useState([]);
  const [devices, setDevices] = useState([]);
  const [shipments, setShipments] = useState([]);
  const [digitalTwin, setDigitalTwin] = useState(null);

  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [twinError, setTwinError] = useState("");
  const [warning, setWarning] = useState("");

  const requestRef = useRef(0);

  useEffect(() => {
    let cancelled = false;

    listContainers()
      .then((data) => {
        if (cancelled) return;
        const list = toList(data);
        setContainers(list);
        const preferred = list.find((c) => c.id === DEMO_CONTAINER_ID) || list[0];
        setSelectedId(preferred ? preferred.id : DEMO_CONTAINER_ID);
      })
      .catch(() => {
        if (!cancelled) setSelectedId(DEMO_CONTAINER_ID);
      })
      .finally(() => {
        if (!cancelled) setContainersLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const loadMonitoringData = useCallback(async (containerId, manual = false) => {
    if (!containerId) return;

    const ticket = ++requestRef.current;

    const [c, r, d, s, t] = await Promise.allSettled([
      getContainer(containerId),
      getContainerSensorReadings(containerId, 100),
      listIoTDevices(),
      listShipments(),
      getDigitalTwin(containerId),
    ]);

    if (ticket !== requestRef.current) return;

    if (c.status === "rejected") {
      setError(c.reason?.message || "Unable to load container information.");
      setContainer(null);
      setLoading(false);
      setRefreshing(false);
      if (manual) toast.error(c.reason?.message || "Refresh failed", "Container data");
      return;
    }

    const containerData = c.value;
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
    if (!selectedId) return undefined;

    Promise.resolve().then(() => loadMonitoringData(selectedId));

    const interval = setInterval(
      () => loadMonitoringData(selectedId, true),
      REFRESH_MS
    );

    return () => {
      clearInterval(interval);
      requestRef.current += 1;
    };
  }, [selectedId, loadMonitoringData]);

  const manualRefresh = () => {
    setRefreshing(true);
    loadMonitoringData(selectedId, true);
  };

  const switchContainer = (id) => {
    setRefreshing(true);
    setLoading(true);
    setSelectedId(id);
  };

  const latest = readings[0] || null;
  const primaryDevice = devices[0] || null;

  const isSimulated =
    container?.monitoring_mode === "simulated" ||
    (latest && latest.data_source !== "real");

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

  if (containersLoading || (loading && !container && !error)) {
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
            loadMonitoringData(selectedId, true);
          }}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        icon={Container}
        title="Smart Container Monitoring"
        subtitle="Monitor container conditions, connected IoT devices and digital-twin status."
        actions={
          <>
            {containers.length > 1 && (
              <select
                value={selectedId || ""}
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
              <strong>Simulated monitoring.</strong> This container is in{" "}
              <strong>{container?.monitoring_mode || "simulated"}</strong> mode.
              {latest
                ? <> The latest reading source is <strong>{latest.data_source}</strong>.</>
                : null}
              {" "}Values shown are not confirmed live ESP32 hardware readings.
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
              Monitoring mode:{" "}
              <span className="font-semibold capitalize text-slate-200">
                {displayValue(container?.monitoring_mode)}
              </span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="green">
              {humanize(container?.status || "registered")}
            </Badge>
            <ConnectionPill status={primaryDevice?.connection_status} />
          </div>
        </div>
      </Card>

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
            value={latest?.temperature_c ?? "--"}
            unit="°C"
            icon={Thermometer}
            color="bg-red-500/10 text-red-300"
            description="Container temperature"
          />
          <MetricCard
            index={1}
            title="Humidity"
            value={latest?.humidity_percent ?? "--"}
            unit="%"
            icon={Droplets}
            color="bg-blue-500/10 text-blue-300"
            description="Relative humidity"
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
            description="Magnetic door sensor"
          />
          <MetricCard
            index={3}
            title="Vibration"
            value={latest?.vibration_level ?? "--"}
            icon={Activity}
            color="bg-violet-500/10 text-violet-300"
            description="Recorded vibration level"
          />
        </div>
      </section>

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
              title="No IoT device registered"
              description="No device is linked to this container."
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
                <InfoCard
                  title="Connection"
                  value={primaryDevice.connection_status}
                  icon={Activity}
                />
              </div>

              <InfoCard
                title="Last seen"
                value={formatDateTime(primaryDevice.last_seen_at)}
                icon={Clock}
              />

              {devices.length > 1 && (
                <p className="text-xs text-slate-500">
                  + {devices.length - 1} more device(s) linked to this container.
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
              title="Container location (coordinates)"
              value={
                container?.current_latitude != null &&
                container?.current_longitude != null
                  ? `${container.current_latitude}, ${container.current_longitude}`
                  : "GPS unavailable"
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
            <table className="w-full min-w-[720px] text-left text-sm">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-semibold">Time</th>
                  <th className="px-5 py-3 font-semibold">Temperature</th>
                  <th className="px-5 py-3 font-semibold">Humidity</th>
                  <th className="px-5 py-3 font-semibold">Door</th>
                  <th className="px-5 py-3 font-semibold">Vibration</th>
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
                    <td className="px-5 py-3.5 font-medium text-slate-200">
                      {x.temperature_c ?? "--"} °C
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {x.humidity_percent ?? "--"}%
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {x.door_open == null
                        ? "Unknown"
                        : x.door_open
                          ? "Open"
                          : "Closed"}
                    </td>
                    <td className="px-5 py-3.5 text-slate-300">
                      {x.vibration_level ?? "--"}
                    </td>
                    <td className="px-5 py-3.5">
                      <Badge tone={x.data_source === "real" ? "green" : "blue"}>
                        {x.data_source || "unknown"}
                      </Badge>
                    </td>
                    <td className="px-5 py-3.5 capitalize text-slate-400">
                      {x.data_quality || "unverified"}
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

      <div className="flex flex-col justify-between gap-2 rounded-xl border border-slate-700 bg-slate-900/70 p-4 text-sm text-slate-400 sm:flex-row">
        <p>
          Data source:{" "}
          <strong className="text-slate-200">
            {latest?.data_source || "No readings"}
          </strong>
        </p>
        <p>
          Last reading:{" "}
          <strong className="text-slate-200">
            {formatDateTime(latest?.recorded_at)}
          </strong>
        </p>
        <p>
          Auto-refresh:{" "}
          <strong className="text-slate-200">
            {REFRESH_MS / 1000} seconds
          </strong>
        </p>
      </div>
    </div>
  );
}

export default ContainerMonitoring;
