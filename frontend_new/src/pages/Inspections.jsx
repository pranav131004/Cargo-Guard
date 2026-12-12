import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ClipboardList, Plus, RefreshCw } from "lucide-react";

import { listInspectionCases } from "../services/api";
import { Button, Card, PageHeader, inputClass } from "../components/ui/Card";
import { Badge, DecisionBadge, VerdictBadge } from "../components/ui/Badge";
import { EmptyState, ErrorState, SkeletonRows } from "../components/ui/States";
import { formatDateTime } from "../utils/helpers";
import { STAGE_META, STAGE_ORDER } from "../utils/inspection";

function Inspections() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const stageFilter = params.get("stage") || "";
  const [cases, setCases] = useState(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      setCases(await listInspectionCases());
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    Promise.resolve().then(load);
  }, [load]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (cases || []).filter((c) =>
      (!stageFilter || c.stage === stageFilter) &&
      (!q || [c.shipment_ref, c.container?.container_number, c.declared_contents]
        .some((v) => String(v || "").toLowerCase().includes(q)))
    );
  }, [cases, stageFilter, query]);

  const counts = useMemo(() => {
    const out = {};
    (cases || []).forEach((c) => { out[c.stage] = (out[c.stage] || 0) + 1; });
    return out;
  }, [cases]);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        icon={ClipboardList}
        title="Inspections"
        subtitle="One inspection case per shipment: invoice, origin X-ray, transport monitoring, destination X-ray and decision."
        actions={
          <>
            <Button variant="secondary" icon={RefreshCw} loading={refreshing} onClick={() => { setRefreshing(true); load(); }}>Refresh</Button>
            <Button icon={Plus} onClick={() => navigate("/analyze")}>New inspection</Button>
          </>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={() => setParams({})}
          className={`rounded-full border px-3 py-1 text-xs font-semibold ${!stageFilter ? "border-cyan-400/50 bg-cyan-500/10 text-cyan-200" : "border-slate-700 text-slate-400 hover:text-slate-200"}`}
        >
          All ({cases?.length ?? 0})
        </button>
        {STAGE_ORDER.map((s) => (
          <button
            key={s}
            onClick={() => setParams({ stage: s })}
            className={`rounded-full border px-3 py-1 text-xs font-semibold ${stageFilter === s ? "border-cyan-400/50 bg-cyan-500/10 text-cyan-200" : "border-slate-700 text-slate-400 hover:text-slate-200"}`}
          >
            {STAGE_META[s].label} ({counts[s] || 0})
          </button>
        ))}
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search shipment, container or contents…"
          aria-label="Search inspections"
          className={`${inputClass} ml-auto w-full sm:w-72`}
        />
      </div>

      <Card padded={false} className="overflow-hidden">
        {cases === null && !error ? (
          <div className="p-5"><SkeletonRows rows={4} /></div>
        ) : cases === null ? (
          <ErrorState title="Unable to load inspections" message={error} onRetry={load} />
        ) : visible.length === 0 ? (
          <EmptyState
            icon={ClipboardList}
            title={cases.length ? "No inspection matches the filter" : "No inspection cases yet"}
            description={cases.length ? "Clear the filter to see all cases." : "Start an inspection from Analyze X-ray."}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[960px] text-left text-sm">
              <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="px-5 py-3 font-semibold">Shipment</th>
                  <th className="px-5 py-3 font-semibold">Container</th>
                  <th className="px-5 py-3 font-semibold">Stage</th>
                  <th className="px-5 py-3 font-semibold">Origin X-ray</th>
                  <th className="px-5 py-3 font-semibold">Destination X-ray</th>
                  <th className="px-5 py-3 font-semibold">Combined verdict</th>
                  <th className="px-5 py-3 font-semibold">Decision</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {visible.map((c) => {
                  const stage = STAGE_META[c.stage] || { label: c.stage, tone: "slate" };
                  return (
                    <tr key={c.shipment_id} onClick={() => navigate(`/inspections/${c.shipment_id}`)} className="cursor-pointer transition hover:bg-slate-800/40">
                      <td className="px-5 py-3.5">
                        <Link to={`/inspections/${c.shipment_id}`} onClick={(e) => e.stopPropagation()} className="font-semibold text-cyan-300 hover:underline">{c.shipment_ref}</Link>
                        <p className="text-xs text-slate-500">{c.declared_contents || "No declared contents"}{c.has_invoice ? "" : " · no invoice"}</p>
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">
                        {c.container ? (
                          <Link to={`/containers/${c.container.id}`} onClick={(e) => e.stopPropagation()} className="hover:text-cyan-300">{c.container.container_number}</Link>
                        ) : <span className="text-slate-500">Not assigned</span>}
                        {c.container && !c.assignment_active && <p className="text-xs text-slate-500">released</p>}
                      </td>
                      <td className="px-5 py-3.5">
                        <Badge tone={stage.tone}>{stage.label}</Badge>
                        <p className="mt-1 text-xs text-slate-500">{stage.next}</p>
                      </td>
                      <td className="px-5 py-3.5 text-slate-300">{c.baseline_scan ? formatDateTime(c.baseline_scan.uploaded_at) : <span className="text-slate-500">—</span>}</td>
                      <td className="px-5 py-3.5 text-slate-300">{c.destination_scan ? formatDateTime(c.destination_scan.uploaded_at) : <span className="text-slate-500">—</span>}</td>
                      <td className="px-5 py-3.5">
                        {c.destination_scan ? <VerdictBadge verdict={c.verdict} /> : <span className="text-xs text-slate-500">after destination X-ray</span>}
                      </td>
                      <td className="px-5 py-3.5">
                        {c.latest_decision ? <DecisionBadge decision={c.latest_decision.decision} /> : <span className="text-slate-500">—</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

export default Inspections;
