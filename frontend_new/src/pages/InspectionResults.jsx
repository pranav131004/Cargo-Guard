import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Boxes,
  CheckCircle2,
  Printer,
  Radio,
  Sparkles,
  Circle,
  ClipboardList,
  Container,
  FileSearch,
  GitCompare,
  Gavel,
  ListChecks,
  RefreshCw,
  Route,
  ScanLine,
  ShieldAlert,
} from "lucide-react";

import {
  getInspectionReport,
  getScanResults,
  processSensorEvents,
  acknowledgeSensorEvent,
  storageUrl,
} from "../services/api";
import { useToast } from "../context/ToastContext";
import PageTransition from "../components/ui/PageTransition";
import { PageHeader, Card, SectionHeader, Button } from "../components/ui/Card";
import { ErrorState, InlineAlert, SkeletonRows } from "../components/ui/States";
import { Badge, DecisionBadge, RiskBadge, VerdictBadge } from "../components/ui/Badge";
import VerdictBanner from "../components/VerdictBanner";
import SsimComparison from "../components/SsimComparison";
import XrayPreview from "../components/XrayPreview";
import DecisionPanel from "../components/DecisionPanel";
import { Matching } from "../components/InvoiceComparison";
import RiskExplanation from "../components/RiskExplanation";
import { model1Detections, model2Detections } from "../utils/detections";
import { STAGE_META } from "../utils/inspection";
import {
  CHECK_STATUS_META,
  DIFF_STATUS_META,
  FACTOR_LEVEL_META,
  LIFECYCLE_STATUS_META,
  SENSOR_REVIEW_META,
  TIMELINE_STATUS_TONE,
} from "../utils/constants";
import { formatDateTime, humanize, shortId } from "../utils/helpers";

// =====================================================
// INSPECTION RESULTS PAGE (was Shipment Lifecycle)
// One shipment from registration to officer decision:
// baseline X-ray -> in-transit sensor events -> destination X-ray ->
// combined assessment (GET /shipments/{id}/inspection-report).
// Every value on this page comes from the backend report.
// =====================================================

function MetaBadge({ meta, fallback }) {
  return <Badge tone={meta?.tone || "slate"}>{meta?.label || humanize(fallback) || "—"}</Badge>;
}

// ---------------- Timeline ----------------

function Timeline({ steps }) {
  return (
    <ol className="space-y-3">
      {steps.map((s, i) => {
        const tone = TIMELINE_STATUS_TONE[s.status] || "slate";
        const done = tone !== "slate";
        return (
          <li key={i} className="flex items-start gap-3">
            {done ? (
              <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-cyan-400" />
            ) : (
              <Circle size={18} className="mt-0.5 shrink-0 text-slate-600" />
            )}
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-white">{s.stage}</span>
                <Badge tone={tone}>{humanize(s.status)}</Badge>
              </div>
              <p className="mt-0.5 text-xs text-slate-400">
                {s.at ? formatDateTime(s.at) : ""}
                {s.at && s.detail ? " · " : ""}
                {s.detail ? humanize(s.detail) : ""}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

// ---------------- Combined assessment ----------------

function Assessment({ assessment }) {
  return (
    <div className="space-y-5">
      <VerdictBanner verdict={assessment.verdict} reason={assessment.suggested_action} />

      {assessment.assessment_stage !== "COMPLETE" && (
        <InlineAlert tone="warning">
          Provisional result ({humanize(assessment.assessment_stage)}). The full
          assessment needs both a baseline and a destination inspection.
        </InlineAlert>
      )}

      <div>
        <p className="mb-2 text-sm font-semibold text-white">Why</p>
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-200">
          {(assessment.reasons || []).map((r, i) => <li key={i}>{r}</li>)}
        </ul>
        <p className="mt-2 text-xs text-slate-500">Decision rule: {assessment.decision_rule}</p>
      </div>
    </div>
  );
}

// Every factor and check behind the verdict (from the backend assessment)
function EvidenceSummary({ assessment }) {
  const factors = assessment.factors || [];
  const checks = assessment.checks || [];
  return (
    <div className="space-y-5">
      {factors.length === 0 && (
        <p className="text-sm text-slate-400">No risk factor was raised by any module.</p>
      )}
      {factors.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold text-white">
            Risk factors <span className="text-xs font-normal text-slate-400">(each object or event counted once)</span>
          </p>
          <ul className="space-y-2">
            {factors.map((f) => (
              <li key={f.factor_id} className="rounded-xl border border-slate-700 bg-[#081a2c] px-3 py-2 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <MetaBadge meta={FACTOR_LEVEL_META[f.level]} fallback={f.level} />
                  <span className="font-medium text-white">{f.title}</span>
                  {f.confidence != null && (
                    <span className="text-xs text-slate-400">{Math.round(f.confidence * 100)}% confidence</span>
                  )}
                </div>
                {(f.facts || []).length > 0 && (
                  <ul className="mt-1 list-disc pl-5 text-xs text-slate-300">
                    {f.facts.map((t, i) => <li key={i}>{t}</li>)}
                  </ul>
                )}
                {(f.modules || []).length > 0 && (
                  <p className="mt-1 text-xs text-slate-500">Evidence from: {f.modules.join(", ")}</p>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="overflow-x-auto">
        <p className="mb-2 text-sm font-semibold text-white">Checks</p>
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-slate-400">
            <tr>
              <th className="py-1.5 pr-3">Check</th>
              <th className="py-1.5 pr-3">Status</th>
              <th className="py-1.5 pr-3">Result</th>
            </tr>
          </thead>
          <tbody className="text-slate-200">
            {checks.map((c, i) => (
              <tr key={i} className="border-t border-slate-800 align-top">
                <td className="py-2 pr-3 font-medium text-white">{c.check}</td>
                <td className="py-2 pr-3"><MetaBadge meta={CHECK_STATUS_META[c.status]} fallback={c.status} /></td>
                <td className="py-2 pr-3">
                  {c.result}
                  {c.data_sources && <span className="block text-xs text-slate-500">{c.data_sources}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {(assessment.limitations || []).length > 0 && (
        <details className="text-xs text-slate-400">
          <summary className="cursor-pointer text-slate-300">Limitations</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {assessment.limitations.map((l, i) => <li key={i}>{l}</li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

function ScanColumn({ title, section, result }) {
  if (!section) {
    return (
      <div>
        <p className="mb-2 text-sm font-semibold text-white">{title}</p>
        <div className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
          Not inspected yet.
        </div>
      </div>
    );
  }
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <p className="text-sm font-semibold text-white">{title}</p>
        {section.scan_verdict && <VerdictBadge verdict={section.scan_verdict} />}
        {section.risk_level && <RiskBadge level={section.risk_level} />}
      </div>
      <p className="text-xs text-slate-400">
        Scan {shortId(section.scan.id)} · {formatDateTime(section.scan.uploaded_at)}
      </p>
      <XrayPreview
        src={storageUrl(section.scan.image_path)}
        detections={result ? [...model1Detections(result), ...model2Detections(result)] : section.detections || []}
      />
    </div>
  );
}

// One model's detections at origin and destination, from the stored scan results
function ModelResults({ model, base, dest, baseResult, destResult }) {
  const pick = (res, section) => {
    if (model === 1) return res ? model1Detections(res) : section?.detections || [];
    // null = Model 2 did not run (off, failed or result not loaded): never shown as "nothing found"
    if (!res?.cargo_detections || res.cargo_detections.status !== "completed") return null;
    return model2Detections(res);
  };
  const columns = [
    ["Origin X-ray", base, pick(baseResult, base), baseResult],
    ["Destination X-ray", dest, pick(destResult, dest), destResult],
  ];
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {columns.map(([label, section, dets, res]) => (
        <div key={label} className="rounded-xl border border-slate-700 bg-[#081a2c] p-3">
          <p className="mb-2 text-sm font-semibold text-white">{label}</p>
          {!section ? (
            <p className="text-sm text-slate-400">Not scanned yet.</p>
          ) : dets === null ? (
            <p className="text-sm text-slate-400">
              {res?.cargo_detections?.status && res.cargo_detections.status !== "completed"
                ? `Model 2 did not run on this scan (${humanize(res.cargo_detections.status)}).`
                : "Model 2 results are not available for this scan."}
            </p>
          ) : dets.length === 0 ? (
            <p className="text-sm text-slate-400">
              {model === 1 ? "No prohibited object detected." : "No general cargo object detected."}
              <span className="block text-xs text-slate-500">Not detected by the model is not proof that the object is absent.</span>
            </p>
          ) : (
            <ul className="space-y-1 text-sm">
              {dets.map((d, i) => (
                <li key={d.key ?? d.id ?? i} className="flex items-center justify-between gap-2">
                  <span className={model === 1 && d.is_prohibited !== false ? "text-red-300" : "text-slate-200"}>{humanize(d.item_label || d.label || d.class_name || "object")}</span>
                  <span className="text-xs text-slate-400">{Math.round(Number(d.confidence || 0) * 100)}%</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

function DetectionDiff({ diff, hasBoth }) {
  if (!hasBoth) {
    return <p className="text-sm text-slate-400">Needs both a baseline and a destination scan.</p>;
  }
  const rows = diff.rows || [];
  return (
    <div className="space-y-2">
      {rows.length === 0 ? (
        <p className="text-sm text-slate-300">No objects detected in either scan.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-slate-400">
              <tr>
                <th className="py-1.5 pr-3">Object</th>
                <th className="py-1.5 pr-3">Baseline</th>
                <th className="py-1.5 pr-3">Destination</th>
                <th className="py-1.5 pr-3">Result</th>
              </tr>
            </thead>
            <tbody className="text-slate-200">
              {rows.map((r) => (
                <tr key={r.item_label} className="border-t border-slate-800">
                  <td className="py-2 pr-3 font-medium text-white">
                    {humanize(r.item_label)}
                    {r.is_prohibited && <span className="ml-2 text-xs text-red-300">prohibited</span>}
                  </td>
                  <td className="py-2 pr-3 tabular-nums">{r.baseline_count}</td>
                  <td className="py-2 pr-3 tabular-nums">{r.destination_count}</td>
                  <td className="py-2 pr-3"><MetaBadge meta={DIFF_STATUS_META[r.status]} fallback={r.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-slate-500">{diff.note}</p>
    </div>
  );
}

// ---------------- Sensor events ----------------

function EventReview({ event, onDone }) {
  const toast = useToast();
  const isDoor = event.event_type === "DOOR_OPEN";
  const [action, setAction] = useState("ACKNOWLEDGED");
  const [remarks, setRemarks] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async () => {
    if (action === "AUTHORISED" && remarks.trim().length < 3) {
      setError("Authorising a door opening needs remarks (at least 3 characters).");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await acknowledgeSensorEvent(event.id, action, remarks.trim());
      toast.success(`Event ${humanize(action).toLowerCase()}`, "Sensor event");
      onDone?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-2 space-y-2 rounded-lg border border-slate-700 bg-[#0c2035] p-3">
      <div className="flex flex-col gap-2 sm:flex-row">
        <select className={`${inputClass} sm:w-48`} value={action} onChange={(e) => setAction(e.target.value)}>
          <option value="ACKNOWLEDGED">Acknowledge</option>
          {isDoor && <option value="AUTHORISED">Authorise door opening</option>}
        </select>
        <input
          className={inputClass}
          placeholder={action === "AUTHORISED" ? "Who opened it and why (required)" : "Remarks (optional)"}
          value={remarks}
          onChange={(e) => setRemarks(e.target.value)}
        />
        <Button type="button" onClick={submit} loading={busy}>Save</Button>
      </div>
      {error && <InlineAlert>{error}</InlineAlert>}
    </div>
  );
}

function SensorPanel({ shipmentId, sensors, container, onChanged }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [openId, setOpenId] = useState(null);
  const events = sensors.events || [];
  const sources = Object.entries(sensors.data_sources || {});

  const recheck = async () => {
    setBusy(true);
    try {
      const r = await processSensorEvents(shipmentId);
      toast.success(`${r?.created ?? 0} new, ${r?.extended ?? 0} updated`, "Sensor readings re-checked");
      onChanged?.();
    } catch (err) {
      toast.error(err.message, "Could not re-check readings");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-slate-300">
        <div>
          <p>
            Container:{" "}
            <span className="font-semibold text-white">
              {container ? container.container_number : "Not linked"}
            </span>
            {container?.monitoring_mode && <span className="text-slate-400"> ({humanize(container.monitoring_mode)})</span>}
          </p>
          <p className="text-xs text-slate-400">
            Transit window: {sensors.window_start ? formatDateTime(sensors.window_start) : "starts at baseline"} →{" "}
            {sensors.window_end ? formatDateTime(sensors.window_end) : "now"} · {sensors.reading_count} reading(s)
            {sources.length > 0 && ` · sources: ${sources.map(([k, v]) => `${k} ${v}`).join(", ")}`}
          </p>
        </div>
        <Button variant="secondary" icon={RefreshCw} loading={busy} onClick={recheck}>
          Re-check readings
        </Button>
      </div>

      {events.length === 0 ? (
        <p className="text-sm text-slate-400">No sensor events stored for this shipment.</p>
      ) : (
        <ul className="space-y-2">
          {events.map((e) => (
            <li key={e.id} className={`rounded-xl border px-3 py-2 text-sm ${e.in_transit_window ? "border-slate-700 bg-[#081a2c]" : "border-slate-800 bg-[#081a2c]/50 opacity-70"}`}>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={e.severity === "ALERT" ? "red" : "amber"}>{e.severity}</Badge>
                <span className="font-semibold text-white">{humanize(e.event_type)}</span>
                <MetaBadge meta={SENSOR_REVIEW_META[e.review_status]} fallback={e.review_status} />
                {!e.in_transit_window && <span className="text-xs text-slate-500">outside transit window (not used)</span>}
              </div>
              <p className="mt-1 text-xs text-slate-300">{e.message}</p>
              <p className="mt-0.5 text-xs text-slate-500">
                {formatDateTime(e.started_at)}
                {e.latitude != null && e.longitude != null && ` · GPS ${e.latitude.toFixed(5)}, ${e.longitude.toFixed(5)}`}
              </p>
              {(e.acknowledgements || []).map((a, i) => (
                <p key={i} className="mt-0.5 text-xs text-slate-400">
                  {humanize(a.action)} {formatDateTime(a.created_at)}{a.remarks ? `: ${a.remarks}` : ""}
                </p>
              ))}
              {e.review_status !== "AUTHORISED" && (
                openId === e.id ? (
                  <EventReview event={e} onDone={() => { setOpenId(null); onChanged?.(); }} />
                ) : (
                  <button type="button" onClick={() => setOpenId(e.id)} className="mt-1 text-xs font-semibold text-cyan-300 hover:underline">
                    Review event
                  </button>
                )
              )}
            </li>
          ))}
        </ul>
      )}
      <p className="text-xs text-slate-500">{sensors.note}</p>
    </div>
  );
}

// ---------------- Page ----------------

function InspectionResults() {
  const { id } = useParams();
  const [report, setReport] = useState(null);
  const [scanResults, setScanResults] = useState({}); // scan_id -> stored AnalysisResult
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  // Re-fetches the report (after a review or decision).
  const load = useCallback(() => setReloadKey((k) => k + 1), []);

  useEffect(() => {
    let alive = true;
    getInspectionReport(id)
      .then(async (r) => {
        if (!alive) return;
        setReport(r);
        setError(null);
        // Stored per-scan results (both models, Shapley explanation); read-only, no AI re-run
        const ids = [r.baseline?.scan?.id, r.destination?.scan?.id].filter(Boolean);
        const loaded = await Promise.allSettled(ids.map((sid) => getScanResults(sid)));
        if (!alive) return;
        const out = {};
        loaded.forEach((x, i) => { if (x.status === "fulfilled") out[ids[i]] = x.value; });
        setScanResults(out);
      })
      .catch((err) => alive && setError(err.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [id, reloadKey]);

  if (loading) {
    return <Card><SkeletonRows rows={6} /></Card>;
  }

  if (error || !report) {
    return (
      <ErrorState
        title="Could not load the inspection report"
        message={`${error || "No data."} If this is a new database, check that migration_inspection_stages.sql and migration_sensor_events.sql have been run.`}
        onRetry={load}
      />
    );
  }

  const s = report.shipment;
  const current = report.destination || report.baseline;
  const baseRes = report.baseline ? scanResults[report.baseline.scan.id] : null;
  const destRes = report.destination ? scanResults[report.destination.scan.id] : null;
  const explained = destRes || baseRes;
  const stageMeta = STAGE_META[
    report.lifecycle_status === "DECIDED" ? "COMPLETED"
      : report.lifecycle_status === "ARRIVED_INSPECTED"
        ? (report.assessment.verdict === "SAFE" ? "DECISION_PENDING" : "MANUAL_REVIEW_REQUIRED")
        : null
  ];
  const sensors = report.sensors || {};
  const sources = Object.entries(sensors.data_sources || {});
  const missingScans = !report.baseline || !report.destination;
  const container = report.container;
  const n = (() => { let i = 0; return () => ++i; })();

  return (
    <PageTransition>
      <div className="print-report mx-auto max-w-6xl space-y-6">
        <Link to="/inspections" className="inline-flex items-center gap-1 text-sm text-cyan-300 hover:underline print:hidden">
          <ArrowLeft size={14} /> Inspections
        </Link>

        <PageHeader
          icon={Route}
          title={`Inspection ${s.shipment_ref}`}
          subtitle={`${container ? `Container ${container.container_number} · ` : ""}${s.origin_country || "Origin not set"} → ${s.destination_country || "destination not set"} · report generated ${formatDateTime(report.generated_at)}`}
          actions={
            <>
              <MetaBadge meta={LIFECYCLE_STATUS_META[report.lifecycle_status]} fallback={report.lifecycle_status} />
              {stageMeta && <Badge tone={stageMeta.tone}>{stageMeta.label}</Badge>}
              <span className="flex gap-2 print:hidden">
                <Button variant="secondary" icon={RefreshCw} onClick={load}>Refresh</Button>
                <Button variant="secondary" icon={Printer} onClick={() => window.print()}>Print / Save as PDF</Button>
              </span>
            </>
          }
        />

        {missingScans && (
          <InlineAlert tone="warning">
            {!report.baseline ? "No origin X-ray yet." : "No destination X-ray yet."} The assessment below is provisional.{" "}
            <Link to={container ? `/analyze?container=${container.id}` : "/analyze"} className="font-semibold underline print:hidden">
              Continue in Analyze X-ray
            </Link>
          </InlineAlert>
        )}

        <Card>
          <SectionHeader icon={ShieldAlert} title={`${n()}. Final verdict`} subtitle="Combined by the backend from both models, invoice matching, image comparison and container events" />
          <Assessment assessment={report.assessment} />
          <div className="mt-5">
            <p className="mb-2 text-sm font-semibold text-white">Inspection timeline</p>
            <Timeline steps={report.timeline || []} />
          </div>
        </Card>

        <Card>
          <SectionHeader icon={ShieldAlert} title={`${n()}. Model 1 — prohibited objects`} subtitle="OPIXray YOLOv8: Folding_Knife, Multi-tool_Knife, Scissor, Straight_Knife, Utility_Knife. Drives the per-scan risk and verdict." />
          <ModelResults model={1} base={report.baseline} dest={report.destination} baseResult={baseRes} destResult={destRes} />
        </Card>

        <Card>
          <SectionHeader icon={Boxes} title={`${n()}. Model 2 — general cargo`} subtitle="LDXray YOLOv8: Mobile_Phone, Powerbank, Laptop, Tablet, Liquid_Container, Nonmetallic_Lighter. Used for invoice matching; it does not change the risk score." />
          <ModelResults model={2} base={report.baseline} dest={report.destination} baseResult={baseRes} destResult={destRes} />
          <p className="mt-3 text-xs text-slate-500">The two models detect different classes, so an object is never counted by both.</p>
        </Card>

        <Card>
          <SectionHeader icon={FileSearch} title={`${n()}. Invoice extraction and matching`} subtitle={current ? `Declared items compared with the ${report.destination ? "destination" : "origin"} X-ray detections` : "No scan yet"} />
          {report.invoice ? (
            <p className="mb-3 text-sm text-slate-300">
              Invoice <strong>{report.invoice.invoice_number || "without number"}</strong> · {(report.invoice.items || []).length} declared item(s) ·{" "}
              {report.invoice.source === "ocr" ? "read by OCR + Gemini" : "entered manually"}
            </p>
          ) : (
            <p className="mb-3 text-sm text-slate-400">No invoice saved for this shipment.</p>
          )}
          {current ? <Matching comparison={current.invoice_comparison} /> : <p className="text-sm text-slate-400">Upload an X-ray to compare.</p>}
          <p className="mt-3 text-xs text-slate-500">
            Matching uses Model 1 and Model 2 classes only. A declared item outside those classes is shown as not verified, which
            is different from being confirmed absent.
          </p>
        </Card>

        <Card>
          <SectionHeader icon={ScanLine} title={`${n()}. Origin vs destination X-ray`} subtitle="Stored images with both models' detections" />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <ScanColumn title="Origin (reference)" section={report.baseline} result={baseRes} />
            <ScanColumn title="Destination (final)" section={report.destination} result={destRes} />
          </div>
          <div className="mt-5">
            <p className="mb-2 text-sm font-semibold text-white">Object differences</p>
            <DetectionDiff diff={report.detection_diff} hasBoth={!!(report.baseline && report.destination)} />
          </div>
        </Card>

        <Card>
          <SectionHeader icon={GitCompare} title={`${n()}. Image comparison (SSIM)`} subtitle="Structural similarity between the origin and destination X-ray" />
          {report.destination ? (
            <SsimComparison
              comparison={report.destination.ssim_comparison}
              note="SSIM measures how similar the two images look (1.0 = identical). Differences can come from repacking, scanner position or real changes, so it is supporting evidence only: a low score adds a review factor and never proves theft or smuggling by itself."
            />
          ) : (
            <p className="text-sm text-slate-400">SSIM runs on the destination X-ray against the origin X-ray.</p>
          )}
        </Card>

        <Card>
          <SectionHeader icon={Radio} title={`${n()}. Sensor readings during transport`} subtitle="Readings stored between the origin and destination X-ray" />
          <div className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-3">
            <div className="rounded-xl border border-slate-700 bg-[#081a2c] p-3">
              <p className="text-slate-400">Readings in the transport window</p>
              <p className="mt-1 text-xl font-bold text-white">{sensors.reading_count ?? 0}</p>
            </div>
            <div className="rounded-xl border border-slate-700 bg-[#081a2c] p-3">
              <p className="text-slate-400">Window</p>
              <p className="mt-1 text-slate-200">{sensors.window_start ? formatDateTime(sensors.window_start) : "after origin X-ray"} → {sensors.window_end ? formatDateTime(sensors.window_end) : "now"}</p>
            </div>
            <div className="rounded-xl border border-slate-700 bg-[#081a2c] p-3">
              <p className="text-slate-400">Data source</p>
              <p className="mt-1 text-slate-200">{sources.length ? sources.map(([k, v]) => `${v} ${k}`).join(", ") : "no readings"}</p>
            </div>
          </div>
          {(sensors.reading_count ?? 0) === 0 && report.baseline && (
            <p className="mt-3 text-xs text-slate-500">No readings in this period. Missing sensor data is reported as missing evidence, never as proof of suspicious activity.</p>
          )}
          {container && (
            <Link to={`/containers/${container.id}`} className="mt-3 inline-block text-sm text-cyan-300 hover:underline print:hidden">Open Smart Container →</Link>
          )}
        </Card>

        <Card>
          <SectionHeader icon={Container} title={`${n()}. Container event timeline`} subtitle="Events detected from the readings; those between the two X-rays count in the assessment" />
          <SensorPanel shipmentId={id} sensors={sensors} container={container} onChanged={load} />
        </Card>

        <Card>
          <SectionHeader icon={Sparkles} title={`${n()}. Explainability`} subtitle="How each detection contributed to the per-scan risk score" />
          {explained?.explanation ? (
            <>
              <p className="mb-3 text-xs text-slate-400">
                {destRes ? "Destination X-ray" : "Origin X-ray"}: Shapley values computed by the backend over its risk rules.
              </p>
              <RiskExplanation explanation={explained.explanation} />
            </>
          ) : (
            <p className="text-sm text-slate-400">No per-scan explanation available yet.</p>
          )}
          <p className="mt-3 text-xs text-slate-500">
            Image-level SHAP (pixel heat maps from the shap-xai module) is not connected to this system yet, so no image
            explanation is shown.
          </p>
        </Card>

        <Card>
          <SectionHeader icon={ListChecks} title={`${n()}. Evidence summary`} subtitle="Every factor and check behind the verdict" />
          <EvidenceSummary assessment={report.assessment} />
        </Card>

        <Card>
          <SectionHeader icon={Gavel} title={`${n()}. Officer decision`} subtitle="The AI provides evidence; the officer makes the final decision" />
          <div className="print:hidden">
            <DecisionPanel shipmentId={id} onRecorded={load} />
          </div>
          <div className="mt-5">
            <p className="mb-2 flex items-center gap-2 text-sm font-semibold text-white"><ClipboardList size={15} /> Decision history</p>
            {(report.decisions || []).length === 0 ? (
              <p className="text-sm text-slate-400">No decision recorded yet.</p>
            ) : (
              <ul className="space-y-2">
                {report.decisions.map((d) => (
                  <li key={d.id} className="rounded-xl border border-slate-700 bg-[#081a2c] px-3 py-2 text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <DecisionBadge decision={d.decision} />
                      <span className="text-xs text-slate-400">{formatDateTime(d.decided_at)}</span>
                    </div>
                    {d.notes && <p className="mt-1 text-xs text-slate-300">{d.notes}</p>}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>
    </PageTransition>
  );
}

export default InspectionResults;
