import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle, Boxes, ClipboardList, LayoutDashboard, RefreshCw,
  ScanSearch, ShieldAlert, Wifi,
} from "lucide-react";

import { getDashboardSummary, getHistory, listInspectionCases } from "../services/api";
import { Button, Card, PageHeader, SectionHeader, StatCard } from "../components/ui/Card";
import { Badge, DecisionBadge, VerdictBadge } from "../components/ui/Badge";
import { EmptyState, ErrorState } from "../components/ui/States";
import LoadingSpinner from "../components/LoadingSpinner";
import { formatDateTime, humanize } from "../utils/helpers";
import { STAGE_META, STAGE_ORDER, timeAgo } from "../utils/inspection";

const REFRESH_MS = 30000;

function Dashboard() {
  const [summary, setSummary] = useState(null);
  const [cases, setCases] = useState([]);
  const [decisions, setDecisions] = useState([]);
  const [error, setError] = useState("");
  const [partial, setPartial] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  // A refresh is skipped while the previous one is still running, so slow
  // responses never pile up (each open request holds a database connection)
  const inFlight = useRef(false);

  const load = useCallback(async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    let s, c, h;
    try {
      [s, c, h] = await Promise.allSettled([
        getDashboardSummary(),
        listInspectionCases(),
        getHistory(),
      ]);
    } finally {
      inFlight.current = false;
    }
    if (s.status === "fulfilled") {
      setSummary(s.value);
      setError("");
    } else {
      setError(s.reason?.message || "Unable to load the dashboard.");
    }
    setCases(c.status === "fulfilled" ? c.value : []);
    setDecisions(h.status === "fulfilled" ? h.value.slice(0, 6) : []);
    const failed = [c.status === "rejected" && "inspection cases", h.status === "rejected" && "decisions"].filter(Boolean);
    setPartial(failed.length ? `Could not load ${failed.join(" and ")}.` : "");
    setRefreshing(false);
  }, []);

  useEffect(() => {
    Promise.resolve().then(load);
    const timer = setInterval(load, REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  if (!summary && !error) return <LoadingSpinner label="Loading dashboard..." />;
  if (!summary) {
    return (
      <div className="space-y-5">
        <PageHeader icon={LayoutDashboard} title="Dashboard" subtitle="CargoGuard inspection overview" />
        <ErrorState title="Unable to load the dashboard" message={error} onRetry={load} />
      </div>
    );
  }

  const stages = summary.inspection_stages || {};
  const devices = summary.devices || {};
  const activeCases = cases.filter((c) => c.stage !== "COMPLETED").length;
  const attention = cases.filter((c) => ["MANUAL_REVIEW_REQUIRED", "DECISION_PENDING"].includes(c.stage));
  const refFor = Object.fromEntries(cases.map((c) => [c.shipment_id, c]));
  const totalCases = Object.values(stages).reduce((a, b) => a + b, 0);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        icon={LayoutDashboard}
        title="Dashboard"
        subtitle="Containers, inspections and alerts from the CargoGuard database."
        actions={
          <Button variant="secondary" icon={RefreshCw} loading={refreshing} onClick={() => { setRefreshing(true); load(); }}>
            Refresh
          </Button>
        }
      />

      {(error || partial) && (
        <p className="text-sm text-amber-300">{error ? `Refresh failed: ${error}. Showing the last data received.` : partial}</p>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
        <StatCard index={0} title="Containers" value={summary.containers_total} subtitle="Registered" icon={Boxes} tone="blue" />
        <StatCard
          index={1}
          title="Devices online"
          value={`${devices.ONLINE ?? 0} / ${devices.total ?? 0}`}
          subtitle={`${devices.STALE ?? 0} stale · ${devices.OFFLINE ?? 0} offline`}
          icon={Wifi}
          tone={devices.total && devices.ONLINE === devices.total ? "green" : devices.total ? "amber" : "slate"}
        />
        <StatCard index={2} title="Active inspections" value={activeCases} subtitle={`${totalCases} cases in total`} icon={ClipboardList} tone="blue" />
        <StatCard index={3} title="Manual review" value={stages.MANUAL_REVIEW_REQUIRED ?? 0} subtitle="Awaiting an officer" icon={ShieldAlert} tone={(stages.MANUAL_REVIEW_REQUIRED ?? 0) > 0 ? "red" : "green"} />
        <StatCard index={4} title="Suspicious" value={summary.verdicts?.SUSPICIOUS ?? 0} subtitle="Combined verdict after destination scan" icon={AlertTriangle} tone={(summary.verdicts?.SUSPICIOUS ?? 0) > 0 ? "red" : "slate"} />
        <StatCard index={5} title="Unreviewed alerts" value={summary.unreviewed_alerts ?? 0} subtitle="Sensor ALERT events" icon={AlertTriangle} tone={(summary.unreviewed_alerts ?? 0) > 0 ? "amber" : "slate"} />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <SectionHeader icon={ShieldAlert} title="Needs attention" subtitle="Inspections with results waiting for an officer decision" />
          {attention.length === 0 ? (
            <EmptyState icon={ShieldAlert} title="Nothing waiting" description="No inspection is waiting for a decision." />
          ) : (
            <div className="space-y-2">
              {attention.map((c) => (
                <Link key={c.shipment_id} to={`/inspections/${c.shipment_id}`} className="flex flex-col gap-1 rounded-xl border border-slate-700 bg-slate-950/50 p-3 text-sm transition hover:border-cyan-400/40 sm:flex-row sm:items-center sm:justify-between">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-slate-100">{c.shipment_ref}</span>
                    <span className="text-slate-400">{c.container?.container_number || "no container"}</span>
                    <VerdictBadge verdict={c.verdict} />
                  </span>
                  <span className="text-xs text-slate-500">
                    destination X-ray {timeAgo(c.destination_scan?.uploaded_at)}
                    {c.transit_event_count ? ` · ${c.transit_event_count} transit events` : ""}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <SectionHeader icon={ClipboardList} title="Inspection pipeline" subtitle="Cases by stage" />
          {totalCases === 0 ? (
            <EmptyState icon={ClipboardList} title="No inspection cases" description="Start one from Analyze X-ray." />
          ) : (
            <ul className="space-y-2 text-sm">
              {STAGE_ORDER.map((stage) => (
                <li key={stage} className="flex items-center justify-between gap-2">
                  <Link to={`/inspections?stage=${stage}`} className="text-slate-300 hover:text-cyan-300">{STAGE_META[stage].label}</Link>
                  <Badge tone={stages[stage] ? STAGE_META[stage].tone : "slate"}>{stages[stage] ?? 0}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <SectionHeader icon={AlertTriangle} title="Recent container events" subtitle="Newest sensor events from all containers" />
          {(summary.recent_events || []).length === 0 ? (
            <EmptyState icon={AlertTriangle} title="No sensor events" description="Events appear when readings show door openings, vibration, tilt, temperature or data gaps." />
          ) : (
            <div className="space-y-2">
              {summary.recent_events.map((e) => (
                <Link key={e.id} to={e.container_id ? `/containers/${e.container_id}` : "/containers"} className="flex flex-col gap-1 rounded-xl border border-slate-700 bg-slate-950/50 p-3 text-sm transition hover:border-cyan-400/40">
                  <span className="flex flex-wrap items-center gap-2">
                    <Badge tone={e.severity === "ALERT" ? "red" : "amber"}>{e.severity}</Badge>
                    <span className="font-semibold text-slate-100">{humanize(e.event_type)}</span>
                    <span className="text-slate-400">{e.container_number || ""}</span>
                  </span>
                  <span className="text-xs text-slate-500">
                    {formatDateTime(e.started_at)} · {humanize(e.review_status || "").toLowerCase()}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card>
          <SectionHeader icon={ScanSearch} title="Recent officer decisions" subtitle="Saved inspection decisions" />
          {decisions.length === 0 ? (
            <EmptyState icon={ScanSearch} title="No decisions yet" description="Decisions are recorded on the inspection results page." />
          ) : (
            <div className="space-y-2">
              {decisions.map((d) => (
                <Link key={d.id} to={`/inspections/${d.shipment_id}`} className="flex items-center justify-between gap-2 rounded-xl border border-slate-700 bg-slate-950/50 p-3 text-sm transition hover:border-cyan-400/40">
                  <span className="flex flex-wrap items-center gap-2">
                    <DecisionBadge decision={d.decision} />
                    <span className="font-semibold text-slate-100">{refFor[d.shipment_id]?.shipment_ref || "Shipment"}</span>
                    <span className="text-slate-400">{refFor[d.shipment_id]?.container?.container_number || ""}</span>
                  </span>
                  <span className="text-xs text-slate-500">{formatDateTime(d.decided_at)}</span>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>

      <p className="text-xs text-slate-500">
        X-ray scans today: {summary.total_scans_today} · still processing: {summary.processing_scans ?? summary.pending_review_count} ·
        auto-refresh every {REFRESH_MS / 1000} s.
      </p>
    </div>
  );
}

export default Dashboard;
