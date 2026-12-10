import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CheckCircle2,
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
  Upload,
} from "lucide-react";

import {
  getInspectionReport,
  uploadScan,
  processSensorEvents,
  acknowledgeSensorEvent,
  storageUrl,
} from "../services/api";
import { useToast } from "../context/ToastContext";
import PageTransition from "../components/ui/PageTransition";
import { PageHeader, Card, SectionHeader, Button, Field, inputClass } from "../components/ui/Card";
import { ErrorState, InlineAlert, SkeletonRows } from "../components/ui/States";
import { Badge, DecisionBadge, RiskBadge, VerdictBadge } from "../components/ui/Badge";
import VerdictBanner from "../components/VerdictBanner";
import SsimComparison from "../components/SsimComparison";
import XrayPreview from "../components/XrayPreview";
import DecisionPanel from "../components/DecisionPanel";
import { Matching } from "../components/InvoiceComparison";
import {
  ACCEPTED_IMAGE_TYPES,
  CHECK_STATUS_META,
  DIFF_STATUS_META,
  FACTOR_LEVEL_META,
  INSPECTION_STAGES,
  LIFECYCLE_STATUS_META,
  MAX_XRAY_SIZE_MB,
  SENSOR_REVIEW_META,
  TIMELINE_STATUS_TONE,
} from "../utils/constants";
import { formatDateTime, humanize, shortId } from "../utils/helpers";

// =====================================================
// SHIPMENT LIFECYCLE PAGE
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
  const factors = assessment.factors || [];
  const checks = assessment.checks || [];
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

// ---------------- Upload a stage scan ----------------

function StageUpload({ shipmentId, defaultStage, onUploaded }) {
  const toast = useToast();
  const [stage, setStage] = useState(defaultStage);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    if (!file || busy) return;
    if (!ACCEPTED_IMAGE_TYPES.includes(file.type)) {
      setError("Please choose a JPEG, PNG, WEBP or BMP image.");
      return;
    }
    if (file.size > MAX_XRAY_SIZE_MB * 1024 * 1024) {
      setError(`The image is larger than ${MAX_XRAY_SIZE_MB} MB.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await uploadScan(shipmentId, file, null, { inspectionStage: stage });
      toast.success(`${humanize(stage)} scan analysed`, "Scan saved");
      setFile(null);
      e.target.reset();
      onUploaded?.();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label="Inspection stage" htmlFor="stage">
        <select id="stage" className={inputClass} value={stage} onChange={(e) => setStage(e.target.value)}>
          {INSPECTION_STAGES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
        </select>
      </Field>
      <Field label="X-ray image" htmlFor="xray" hint="The first baseline scan is the reference for the destination comparison.">
        <input
          id="xray"
          type="file"
          accept={ACCEPTED_IMAGE_TYPES.join(",")}
          onChange={(e) => setFile(e.target.files?.[0] || null)}
          className="block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-500/15 file:px-3 file:py-2 file:text-cyan-200"
        />
      </Field>
      {error && <InlineAlert>{error}</InlineAlert>}
      <Button type="submit" icon={Upload} loading={busy} disabled={!file}>
        Upload and analyse
      </Button>
    </form>
  );
}

// ---------------- X-ray comparison ----------------

function ScanColumn({ title, section }) {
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
      <XrayPreview src={storageUrl(section.scan.image_path)} detections={section.detections || []} />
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

function ShipmentLifecycle() {
  const { id } = useParams();
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  // Re-fetches the report (after an upload, review or decision).
  const load = useCallback(() => setReloadKey((k) => k + 1), []);

  useEffect(() => {
    let alive = true;
    getInspectionReport(id)
      .then((r) => {
        if (!alive) return;
        setReport(r);
        setError(null);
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
  const defaultStage = report.baseline ? "DESTINATION_INSPECTION" : "BASELINE_INSPECTION";

  return (
    <PageTransition>
      <Link to="/shipments" className="mb-3 inline-flex items-center gap-1 text-sm text-cyan-300 hover:underline">
        <ArrowLeft size={14} /> Shipments
      </Link>

      <PageHeader
        icon={Route}
        title={s.shipment_ref}
        subtitle={`${s.origin_country || "Origin not set"} → ${s.destination_country || "destination not set"} · report ${formatDateTime(report.generated_at)}`}
        actions={
          <>
            <MetaBadge meta={LIFECYCLE_STATUS_META[report.lifecycle_status]} fallback={report.lifecycle_status} />
            <Button variant="secondary" icon={RefreshCw} onClick={load}>Refresh</Button>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <Card>
            <SectionHeader icon={ShieldAlert} title="Final recommendation" subtitle="Combined from YOLO, detection difference, invoice, SSIM and sensor events" />
            <Assessment assessment={report.assessment} />
          </Card>

          <Card>
            <SectionHeader icon={ScanLine} title="X-ray comparison" subtitle="First baseline vs latest destination scan" />
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <ScanColumn title="Baseline (origin)" section={report.baseline} />
              <ScanColumn title="Destination (arrival)" section={report.destination} />
            </div>
          </Card>

          <Card>
            <SectionHeader icon={GitCompare} title="Change between inspections" subtitle="Detection difference and SSIM" />
            <DetectionDiff diff={report.detection_diff} hasBoth={!!(report.baseline && report.destination)} />
            <div className="mt-5">
              {report.destination ? (
                <SsimComparison
                  comparison={report.destination.ssim_comparison}
                  note="SSIM is supporting evidence. It does not change the per-scan risk score; in the combined assessment a low similarity adds a LOW review factor (manual inspection suggested), and on its own it never makes a shipment SUSPICIOUS."
                />
              ) : (
                <p className="text-sm text-slate-400">SSIM runs on the destination scan against the first baseline.</p>
              )}
            </div>
          </Card>

          <Card>
            <SectionHeader icon={FileSearch} title="Invoice verification" subtitle={current ? `Against the ${report.destination ? "destination" : "baseline"} scan` : "No scan yet"} />
            {current ? (
              <Matching comparison={current.invoice_comparison} />
            ) : (
              <p className="text-sm text-slate-400">{report.invoice ? "Invoice saved. Upload a scan to compare." : "No invoice saved for this shipment."}</p>
            )}
            <p className="mt-3 text-xs text-slate-500">
              The X-ray model only recognises 5 knife / scissor classes, so other invoice lines show as not verified.
            </p>
          </Card>

          <Card>
            <SectionHeader icon={Container} title="Container monitoring" subtitle="Sensor events between baseline and destination" />
            <SensorPanel shipmentId={id} sensors={report.sensors} container={report.container} onChanged={load} />
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <SectionHeader icon={ListChecks} title="Timeline" />
            <Timeline steps={report.timeline || []} />
          </Card>

          <Card>
            <SectionHeader icon={Upload} title="Add inspection scan" />
            <StageUpload key={defaultStage} shipmentId={id} defaultStage={defaultStage} onUploaded={load} />
          </Card>

          <Card>
            <SectionHeader icon={Gavel} title="Officer decision" subtitle="The officer makes the final decision" />
            <DecisionPanel shipmentId={id} onRecorded={load} />
          </Card>

          <Card>
            <SectionHeader icon={ClipboardList} title="Decision history" />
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
          </Card>
        </div>
      </div>
    </PageTransition>
  );
}

export default ShipmentLifecycle;
