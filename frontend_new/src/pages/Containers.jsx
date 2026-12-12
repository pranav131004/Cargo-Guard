import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Boxes, Plus, RefreshCw, Wifi, WifiOff } from "lucide-react";

import { createContainer, listContainersWithStatus } from "../services/api";
import { useToast } from "../context/ToastContext";
import { Button, Card, Field, PageHeader, inputClass } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { EmptyState, ErrorState, SkeletonRows } from "../components/ui/States";
import Modal from "../components/ui/Modal";
import { formatDateTime, humanize } from "../utils/helpers";
import { DEVICE_STATUS_META, STAGE_META, timeAgo } from "../utils/inspection";

const REFRESH_MS = 10000;

function DeviceStatus({ live }) {
  const meta = DEVICE_STATUS_META[live?.device_status] || DEVICE_STATUS_META.NO_DEVICE;
  const Icon = live?.device_status === "ONLINE" ? Wifi : WifiOff;
  return (
    <span className="inline-flex items-center gap-1.5">
      <Icon size={14} className={meta.icon} />
      <Badge tone={meta.tone}>{meta.label}</Badge>
    </span>
  );
}

function RegisterContainer({ open, onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({ container_number: "", container_type: "standard", seal_number: "", monitoring_mode: "real" });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    if (!form.container_number.trim()) {
      setError("Container number is required.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const created = await createContainer({
        container_number: form.container_number.trim(),
        container_type: form.container_type.trim() || "standard",
        seal_number: form.seal_number.trim() || null,
        monitoring_mode: form.monitoring_mode,
      });
      toast.success(`Container ${created.container_number} registered`);
      onCreated(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="Register container" subtitle="Record a container received at the facility">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Container number" required htmlFor="cn">
          <input id="cn" className={inputClass} value={form.container_number} onChange={set("container_number")} placeholder="e.g. CG-CON-003" />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Type" htmlFor="ct">
            <input id="ct" className={inputClass} value={form.container_type} onChange={set("container_type")} />
          </Field>
          <Field label="Seal number" htmlFor="sn">
            <input id="sn" className={inputClass} value={form.seal_number} onChange={set("seal_number")} />
          </Field>
        </div>
        <Field label="Monitoring" htmlFor="mm" hint="Real = readings come from an ESP32 device; simulated = test data only.">
          <select id="mm" className={inputClass} value={form.monitoring_mode} onChange={set("monitoring_mode")}>
            <option value="real">Real (ESP32 device)</option>
            <option value="simulated">Simulated</option>
          </select>
        </Field>
        {error && <p className="text-sm text-red-400">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" loading={saving}>Register</Button>
        </div>
      </form>
    </Modal>
  );
}

function Containers() {
  const navigate = useNavigate();
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [showForm, setShowForm] = useState(false);

  // A refresh is skipped while the previous one is still running, so slow
  // responses never pile up (each open request holds a database connection)
  const inFlight = useRef(false);

  const load = useCallback(async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    try {
      const data = await listContainersWithStatus();
      setRows(Array.isArray(data) ? data : []);
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      inFlight.current = false;
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    Promise.resolve().then(load);
    const timer = setInterval(load, REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        icon={Boxes}
        title="Containers"
        subtitle="Registered containers, their devices and current condition."
        actions={
          <>
            <Button variant="secondary" icon={RefreshCw} loading={refreshing} onClick={() => { setRefreshing(true); load(); }}>
              Refresh
            </Button>
            <Button icon={Plus} onClick={() => setShowForm(true)}>Register container</Button>
          </>
        }
      />

      {error && rows && <p className="text-sm text-amber-300">Refresh failed: {error}. Showing the last data received.</p>}

      <Card padded={false} className="overflow-hidden">
        {rows === null && !error ? (
          <div className="p-5"><SkeletonRows rows={4} /></div>
        ) : rows === null ? (
          <ErrorState title="Unable to load containers" message={error} onRetry={() => { setError(""); load(); }} />
        ) : rows.length === 0 ? (
          <EmptyState icon={Boxes} title="No containers registered" description="Register the first container received at the facility." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1000px] text-left text-sm">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-semibold">Container</th>
                  <th className="px-5 py-3 font-semibold">Shipment</th>
                  <th className="px-5 py-3 font-semibold">Device</th>
                  <th className="px-5 py-3 font-semibold">Last sensor update</th>
                  <th className="px-5 py-3 font-semibold">Door</th>
                  <th className="px-5 py-3 font-semibold">Last known location</th>
                  <th className="px-5 py-3 font-semibold">Inspection</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {rows.map((c) => {
                  const live = c.live || {};
                  const stage = STAGE_META[live.inspection_stage];
                  const loc = live.last_known_location;
                  return (
                    <tr key={c.id} onClick={() => navigate(`/containers/${c.id}`)} className="cursor-pointer transition hover:bg-slate-800/40">
                      <td className="px-5 py-3.5">
                        <Link to={`/containers/${c.id}`} className="font-semibold text-cyan-300 hover:underline" onClick={(e) => e.stopPropagation()}>
                          {c.container_number}
                        </Link>
                        <p className="text-xs text-slate-500">{humanize(c.container_type || "")}{c.monitoring_mode === "simulated" ? " · simulated" : ""}</p>
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">{live.active_shipment?.shipment_ref || <span className="text-slate-500">Not assigned</span>}</td>
                      <td className="px-5 py-3.5">
                        <DeviceStatus live={live} />
                        <p className="mt-1 text-xs text-slate-500">{(live.devices || []).map((d) => d.device_id).join(", ") || "No device"}</p>
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">
                        {live.last_reading_at ? (
                          <>
                            {timeAgo(live.last_reading_at)}
                            <p className="text-xs text-slate-500">{formatDateTime(live.last_reading_at)} · {live.last_reading_source}</p>
                          </>
                        ) : <span className="text-slate-500">No readings</span>}
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">
                        {live.door_status ? humanize(live.door_status).toLowerCase() : <span className="text-slate-500">Unknown</span>}
                        {live.door_status && live.sensor_data_status !== "AVAILABLE" && (
                          <p className="text-xs text-amber-300">last reported</p>
                        )}
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">
                        {loc ? (
                          <>
                            {loc.latitude.toFixed(5)}, {loc.longitude.toFixed(5)}
                            <p className="text-xs text-slate-500">
                              {loc.recorded_at ? `${formatDateTime(loc.recorded_at)} · ${loc.data_source}` : "not from a GPS fix"}
                            </p>
                          </>
                        ) : <span className="text-slate-500">No GPS fix</span>}
                      </td>
                      <td className="px-5 py-3.5">
                        {stage ? <Badge tone={stage.tone}>{stage.label}</Badge> : <span className="text-slate-500">—</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <p className="text-xs text-slate-500">
        Device status is worked out by the backend from when each device was last seen (default settings:
        ONLINE within 1 minute, STALE 1–5 minutes, OFFLINE after 5 minutes). Refreshes every {REFRESH_MS / 1000} s.
      </p>

      <RegisterContainer
        open={showForm}
        onClose={() => setShowForm(false)}
        onCreated={(c) => { setShowForm(false); navigate(`/containers/${c.id}`); }}
      />
    </div>
  );
}

export default Containers;
