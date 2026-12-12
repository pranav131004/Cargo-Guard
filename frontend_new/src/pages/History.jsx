import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { History as HistoryIcon, RefreshCw } from "lucide-react";

import { getHistory, listInspectionCases } from "../services/api";
import { Button, Card, Field, PageHeader, inputClass } from "../components/ui/Card";
import { DecisionBadge, VerdictBadge } from "../components/ui/Badge";
import { EmptyState, ErrorState, SkeletonRows } from "../components/ui/States";
import { DECISIONS, VERDICT_META } from "../utils/constants";
import { formatDateTime } from "../utils/helpers";

// Saved officer decisions (GET /history), joined with their inspection case
// (GET /inspections/cases) for container, shipment and combined verdict.
// Opening a row shows the saved results (stored scans, no AI re-run).
function History() {
  const navigate = useNavigate();
  const [entries, setEntries] = useState(null);
  const [cases, setCases] = useState([]);
  const [error, setError] = useState("");
  const [partial, setPartial] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [filters, setFilters] = useState({ container: "", shipment: "", from: "", to: "", decision: "", verdict: "" });
  const set = (k) => (e) => setFilters((f) => ({ ...f, [k]: e.target.value }));

  const load = useCallback(async () => {
    const [h, c] = await Promise.allSettled([getHistory(), listInspectionCases()]);
    if (h.status === "fulfilled") {
      setEntries(h.value);
      setError("");
    } else {
      setError(h.reason?.message || "Unable to load history.");
    }
    setCases(c.status === "fulfilled" ? c.value : []);
    setPartial(c.status === "rejected" ? "Container and verdict details could not be loaded." : "");
    setRefreshing(false);
  }, []);

  useEffect(() => {
    Promise.resolve().then(load);
  }, [load]);

  const caseFor = useMemo(() => Object.fromEntries(cases.map((c) => [c.shipment_id, c])), [cases]);
  const containers = useMemo(
    () => [...new Set(cases.map((c) => c.container?.container_number).filter(Boolean))].sort(),
    [cases]
  );

  const rows = useMemo(() => {
    const from = filters.from ? new Date(`${filters.from}T00:00:00`) : null;
    const to = filters.to ? new Date(`${filters.to}T23:59:59`) : null;
    const q = filters.shipment.trim().toLowerCase();
    return (entries || []).filter((e) => {
      const c = caseFor[e.shipment_id];
      const at = new Date(e.decided_at);
      return (!filters.container || c?.container?.container_number === filters.container)
        && (!q || String(c?.shipment_ref || e.shipment_id).toLowerCase().includes(q) || String(e.notes || "").toLowerCase().includes(q))
        && (!from || at >= from)
        && (!to || at <= to)
        && (!filters.decision || e.decision === filters.decision)
        && (!filters.verdict || c?.verdict === filters.verdict);
    });
  }, [entries, caseFor, filters]);

  const hasFilter = Object.values(filters).some(Boolean);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        icon={HistoryIcon}
        title="Inspection history"
        subtitle="Decisions recorded by officers. Open a record to see its saved inspection results."
        actions={<Button variant="secondary" icon={RefreshCw} loading={refreshing} onClick={() => { setRefreshing(true); load(); }}>Refresh</Button>}
      />

      <Card>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <Field label="Container" htmlFor="f-c">
            <select id="f-c" className={inputClass} value={filters.container} onChange={set("container")}>
              <option value="">All</option>
              {containers.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </Field>
          <Field label="Shipment or notes" htmlFor="f-s">
            <input id="f-s" className={inputClass} value={filters.shipment} onChange={set("shipment")} placeholder="Search…" />
          </Field>
          <Field label="From" htmlFor="f-from">
            <input id="f-from" type="date" className={inputClass} value={filters.from} onChange={set("from")} />
          </Field>
          <Field label="To" htmlFor="f-to">
            <input id="f-to" type="date" className={inputClass} value={filters.to} onChange={set("to")} />
          </Field>
          <Field label="Decision" htmlFor="f-d">
            <select id="f-d" className={inputClass} value={filters.decision} onChange={set("decision")}>
              <option value="">All</option>
              {DECISIONS.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
            </select>
          </Field>
          <Field label="Combined verdict" htmlFor="f-v">
            <select id="f-v" className={inputClass} value={filters.verdict} onChange={set("verdict")}>
              <option value="">All</option>
              {Object.entries(VERDICT_META).map(([k, m]) => <option key={k} value={k}>{m.label}</option>)}
            </select>
          </Field>
        </div>
        {hasFilter && (
          <button className="mt-3 text-xs text-cyan-300 hover:underline" onClick={() => setFilters({ container: "", shipment: "", from: "", to: "", decision: "", verdict: "" })}>
            Clear filters
          </button>
        )}
        {partial && <p className="mt-3 text-xs text-amber-300">{partial}</p>}
      </Card>

      <Card padded={false} className="overflow-hidden">
        {entries === null && !error ? (
          <div className="p-5"><SkeletonRows rows={4} /></div>
        ) : entries === null ? (
          <ErrorState title="Unable to load history" message={error} onRetry={load} />
        ) : rows.length === 0 ? (
          <EmptyState
            icon={HistoryIcon}
            title={entries.length ? "No record matches the filters" : "No decisions recorded yet"}
            description={entries.length ? "Change or clear the filters." : "Decisions are recorded on the inspection results page."}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-semibold">Decided</th>
                  <th className="px-5 py-3 font-semibold">Shipment</th>
                  <th className="px-5 py-3 font-semibold">Container</th>
                  <th className="px-5 py-3 font-semibold">Decision</th>
                  <th className="px-5 py-3 font-semibold">Combined verdict (current)</th>
                  <th className="px-5 py-3 font-semibold">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {rows.map((e) => {
                  const c = caseFor[e.shipment_id];
                  return (
                    <tr key={e.id} onClick={() => navigate(`/inspections/${e.shipment_id}`)} className="cursor-pointer transition hover:bg-slate-800/40">
                      <td className="whitespace-nowrap px-5 py-3.5 text-slate-300">{formatDateTime(e.decided_at)}</td>
                      <td className="px-5 py-3.5">
                        <Link to={`/inspections/${e.shipment_id}`} onClick={(ev) => ev.stopPropagation()} className="font-semibold text-cyan-300 hover:underline">
                          {c?.shipment_ref || "Shipment"}
                        </Link>
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">{c?.container?.container_number || <span className="text-slate-500">—</span>}</td>
                      <td className="px-5 py-3.5"><DecisionBadge decision={e.decision} /></td>
                      <td className="px-5 py-3.5">{c?.destination_scan ? <VerdictBadge verdict={c.verdict} /> : <span className="text-xs text-slate-500">no destination X-ray</span>}</td>
                      <td className="max-w-xs truncate px-5 py-3.5 text-slate-400">{e.notes || "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="text-xs text-slate-500">
        The combined verdict column is the assessment computed now from the stored scans and events; the decision is what the officer recorded at the time.
      </p>
    </div>
  );
}

export default History;
