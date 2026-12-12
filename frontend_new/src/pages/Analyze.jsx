// Guided inspection of one container (the shipment is the inspection case):
//   1 container -> 2 inspection case (active shipment, found automatically)
//   -> 3 invoice (uploaded once, reused) -> 4 origin X-ray (BASELINE)
//   -> 5 transport monitoring -> 6 destination X-ray (DESTINATION)
//   -> 7 combined result (backend inspection report).
// Every step's state comes from the backend (containers with status and
// GET /shipments/{id}/inspection-report), so an inspection can be resumed.
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  CheckCircle2, Circle, Container as ContainerIcon, FileText, Loader2,
  Lock, PackageSearch, Radio, ScanSearch, ShieldCheck,
} from "lucide-react";

import {
  assignShipmentToContainer,
  getInspectionReport,
  listContainersWithStatus,
  listShipments,
  uploadInvoice,
  uploadScan,
} from "../services/api";
import { useToast } from "../context/ToastContext";
import { INVOICE_ACCEPT } from "../utils/constants";
import { formatDateTime, humanize, toList } from "../utils/helpers";
import { DEVICE_STATUS_META, timeAgo } from "../utils/inspection";
import { Button, Card, Field, PageHeader, inputClass } from "../components/ui/Card";
import { Badge, VerdictBadge } from "../components/ui/Badge";
import { EmptyState, ErrorState, InlineAlert } from "../components/ui/States";
import Modal from "../components/ui/Modal";
import ShipmentForm from "../components/ShipmentForm";
import XrayUploader from "../components/XrayUploader";
import ScanAnalysisView from "../components/ScanAnalysisView";
import LoadingSpinner from "../components/LoadingSpinner";

const STAGE_BASELINE = "BASELINE_INSPECTION";
const STAGE_DESTINATION = "DESTINATION_INSPECTION";

const BUSY_TEXT = {
  invoice: "Reading the invoice with OCR and Gemini. This usually takes 30 to 45 seconds…",
  [STAGE_BASELINE]: "Origin X-ray: running Model 1 (prohibited objects), Model 2 (general cargo), the risk engine and invoice matching…",
  [STAGE_DESTINATION]: "Destination X-ray: running both models, the risk engine, invoice matching and the SSIM comparison with the origin X-ray…",
};

function Step({ n, title, status, children, aside }) {
  const icon = status === "done"
    ? <CheckCircle2 size={22} className="text-emerald-400" />
    : status === "locked"
      ? <Lock size={20} className="text-slate-600" />
      : <Circle size={22} className="text-cyan-300" />;
  return (
    <Card className={status === "locked" ? "opacity-60" : ""}>
      <div className="flex items-start gap-3">
        <div className="mt-0.5 shrink-0">{icon}</div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-bold text-slate-100">{n}. {title}</h2>
            {aside}
          </div>
          <div className="mt-3">{children}</div>
        </div>
      </div>
    </Card>
  );
}

function Busy({ what, startedAt }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <div role="status" className="flex items-start gap-3 rounded-xl border border-cyan-500/30 bg-cyan-500/10 p-4 text-sm text-cyan-100">
      <Loader2 size={18} className="mt-0.5 shrink-0 animate-spin" />
      <span>{BUSY_TEXT[what]} <span className="text-cyan-300/70">({Math.floor((Date.now() - startedAt) / 1000)} s)</span></span>
    </div>
  );
}

function InvoiceSummary({ invoice }) {
  const items = invoice?.items || [];
  return (
    <div className="space-y-2 text-sm">
      <p className="text-slate-300">
        Invoice <strong>{invoice.invoice_number || "without number"}</strong>
        {invoice.invoice_date ? ` · ${invoice.invoice_date}` : ""} · {items.length} declared item{items.length === 1 ? "" : "s"}
        <span className="text-slate-500"> · {invoice.source === "ocr" ? "read by OCR + Gemini" : "entered manually"}</span>
      </p>
      {items.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-slate-700">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950/70 text-xs uppercase text-slate-400">
              <tr><th className="px-3 py-2">Declared item</th><th className="px-3 py-2">Quantity</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {items.map((it, i) => (
                <tr key={i}>
                  <td className="px-3 py-2 text-slate-200">{it.item_name || it.name || it.description || "—"}</td>
                  <td className="px-3 py-2 text-slate-300">{it.quantity ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function ScanDone({ section, label }) {
  const s = section.scan;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-700 bg-slate-950/50 p-3 text-sm">
      <VerdictBadge verdict={section.scan_verdict} />
      <span className="text-slate-300">{label} analysed {formatDateTime(s.uploaded_at)}</span>
      <span className="text-slate-500">
        {section.detections.filter((d) => d.is_prohibited).length} prohibited · {section.detections.length} Model 1 detections
      </span>
    </div>
  );
}

function Analyze() {
  const toast = useToast();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const containerId = params.get("container") || "";

  const [containers, setContainers] = useState(null);
  const [listError, setListError] = useState("");
  const [report, setReport] = useState(null);
  const [reportError, setReportError] = useState("");
  const [shipments, setShipments] = useState([]);
  const [modal, setModal] = useState(null); // "create" | "assign"
  const [assignId, setAssignId] = useState("");

  const [invoiceFile, setInvoiceFile] = useState(null);
  const [invoiceUpload, setInvoiceUpload] = useState(null);
  const [invoiceError, setInvoiceError] = useState("");
  const [skipInvoice, setSkipInvoice] = useState(false);
  const [files, setFiles] = useState({});      // stage -> File
  const [previews, setPreviews] = useState({}); // stage -> object URL
  const [results, setResults] = useState({});   // stage -> AnalysisResult (this session)
  const [busy, setBusy] = useState(null);       // { what, startedAt }
  const busyRef = useRef(false);                // blocks double submits

  const container = (containers || []).find((c) => c.id === containerId) || null;
  const live = container?.live || null;
  const shipmentId = live?.active_shipment?.id || null;

  const loadContainers = useCallback(async () => {
    try {
      const data = await listContainersWithStatus();
      setContainers(toList(data));
      setListError("");
    } catch (err) {
      setListError(err.message);
    }
  }, []);

  const loadReport = useCallback(async (id) => {
    if (!id) return;
    try {
      setReport(await getInspectionReport(id));
      setReportError("");
    } catch (err) {
      setReportError(err.message);
    }
  }, []);

  useEffect(() => {
    Promise.resolve().then(loadContainers);
    listShipments().then((d) => setShipments(toList(d))).catch(() => setShipments([]));
  }, [loadContainers]);

  useEffect(() => {
    if (shipmentId) Promise.resolve().then(() => loadReport(shipmentId));
  }, [shipmentId, loadReport]);

  // Free object URLs when leaving the page
  const previewsRef = useRef(previews);
  useEffect(() => {
    previewsRef.current = previews;
  }, [previews]);
  useEffect(() => () => Object.values(previewsRef.current).forEach((u) => URL.revokeObjectURL(u)), []);

  const selectContainer = (id) => {
    setReport(null);
    setResults({});
    setInvoiceUpload(null);
    setInvoiceError("");
    setParams(id ? { container: id } : {});
  };

  const run = async (what, task) => {
    if (busyRef.current) return; // duplicate click while a request runs
    busyRef.current = true;
    setBusy({ what, startedAt: Date.now() });
    try {
      await task();
    } finally {
      busyRef.current = false;
      setBusy(null);
    }
  };

  const linkShipment = (id, label) =>
    run("assign", async () => {
      try {
        await assignShipmentToContainer(containerId, id);
        toast.success(`${label} assigned to ${container.container_number}`);
        setModal(null);
        await loadContainers();
      } catch (err) {
        toast.error(err.message, "Assignment failed");
      }
    });

  const submitInvoice = () =>
    run("invoice", async () => {
      setInvoiceError("");
      try {
        const res = await uploadInvoice(shipmentId, invoiceFile);
        setInvoiceUpload(res);
        setInvoiceFile(null);
        toast.success("Invoice read and saved for this inspection");
        await loadReport(shipmentId);
      } catch (err) {
        setInvoiceError(err.message || "Invoice processing failed.");
      }
    });

  const submitScan = (stage) =>
    run(stage, async () => {
      try {
        const result = await uploadScan(shipmentId, files[stage], null, {
          inspectionStage: stage,
          containerId,
        });
        setResults((r) => ({ ...r, [stage]: result }));
        toast.success(stage === STAGE_BASELINE ? "Origin X-ray analysed" : "Destination X-ray analysed");
        await loadReport(shipmentId);
        await loadContainers();
      } catch (err) {
        toast.error(err.message || "Analysis failed", "X-ray not analysed");
      }
    });

  const pickFile = (stage) => (file) => {
    setFiles((f) => ({ ...f, [stage]: file }));
    setPreviews((p) => {
      if (p[stage]) URL.revokeObjectURL(p[stage]);
      return { ...p, [stage]: file ? URL.createObjectURL(file) : undefined };
    });
  };

  if (containers === null && !listError) return <LoadingSpinner label="Loading containers..." />;
  if (containers === null) {
    return (
      <div className="space-y-5">
        <PageHeader icon={ScanSearch} title="Analyze X-ray" subtitle="Guided cargo inspection" />
        <ErrorState title="Unable to load containers" message={listError} onRetry={loadContainers} />
      </div>
    );
  }

  const reportReady = report && report.shipment?.id === shipmentId;
  const invoice = reportReady ? report.invoice : null;
  const baseline = reportReady ? report.baseline : null;
  const destination = reportReady ? report.destination : null;
  const invoiceDone = Boolean(invoice) || skipInvoice;
  const deviceMeta = DEVICE_STATUS_META[live?.device_status] || DEVICE_STATUS_META.NO_DEVICE;
  const unassigned = shipments.filter((s) => !(containers || []).some((c) => c.live?.active_shipment?.id === s.id));

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <PageHeader
        icon={ScanSearch}
        title="Analyze X-ray"
        subtitle="Guided inspection: container → invoice → origin X-ray → transport → destination X-ray → combined result."
      />

      {busy && busy.what !== "assign" && <Busy what={busy.what} startedAt={busy.startedAt} />}

      {/* 1. CONTAINER */}
      <Step n={1} title="Container" status={container ? "done" : "current"}>
        {containers.length === 0 ? (
          <EmptyState icon={ContainerIcon} title="No containers registered" description="Register the received container on the Containers page first." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            <Field label="Container received" htmlFor="container">
              <select id="container" className={inputClass} value={containerId} disabled={Boolean(busy)} onChange={(e) => selectContainer(e.target.value)}>
                <option value="">Select a container…</option>
                {containers.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.container_number}{c.live?.active_shipment ? ` — ${c.live.active_shipment.shipment_ref}` : ""}
                  </option>
                ))}
              </select>
            </Field>
            {container && (
              <div className="rounded-xl border border-slate-700 bg-slate-950/50 p-3 text-sm">
                <p className="flex flex-wrap items-center gap-2 text-slate-300">
                  <Radio size={15} className={deviceMeta.icon} /> Device <Badge tone={deviceMeta.tone}>{deviceMeta.label}</Badge>
                  <span className="text-slate-500">
                    {live?.last_reading_at ? `last reading ${timeAgo(live.last_reading_at)}` : "no readings yet"}
                  </span>
                </p>
                <Link to={`/containers/${container.id}`} className="mt-2 inline-block text-cyan-300 hover:underline">Open Smart Container →</Link>
              </div>
            )}
          </div>
        )}
      </Step>

      {/* 2. INSPECTION CASE */}
      <Step n={2} title="Inspection case (shipment)" status={!container ? "locked" : shipmentId ? "done" : "current"}>
        {!container ? (
          <p className="text-sm text-slate-400">Select a container first.</p>
        ) : shipmentId ? (
          <p className="text-sm text-slate-300">
            <PackageSearch size={15} className="mr-1 inline text-cyan-300" />
            Active shipment <strong>{live.active_shipment.shipment_ref}</strong>, found automatically from the
            container assignment ({formatDateTime(live.active_shipment.assigned_at)}).
          </p>
        ) : (
          <div className="space-y-3">
            <InlineAlert tone="warning">
              {container.container_number} has no active shipment. Readings and scans can only be linked once a shipment is assigned.
            </InlineAlert>
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => setModal("create")}>Register new shipment</Button>
              <Button variant="secondary" disabled={unassigned.length === 0} onClick={() => setModal("assign")}>Assign existing shipment</Button>
            </div>
          </div>
        )}
      </Step>

      {reportError && shipmentId && <ErrorState title="Unable to load the inspection" message={reportError} onRetry={() => loadReport(shipmentId)} />}

      {/* 3. INVOICE */}
      <Step
        n={3}
        title="Invoice"
        status={!reportReady ? "locked" : invoice ? "done" : "current"}
        aside={invoice && <Badge tone="green">Saved · reused for every scan</Badge>}
      >
        {!reportReady ? (
          <p className="text-sm text-slate-400">Available once the inspection case is known.</p>
        ) : (
          <div className="space-y-3">
            {invoice && <InvoiceSummary invoice={invoice} />}
            {invoiceUpload?.item_warnings?.length > 0 && (
              <InlineAlert tone="warning">Some invoice lines were not saved: {invoiceUpload.item_warnings.join("; ")}</InlineAlert>
            )}
            {invoiceError && <InlineAlert tone="error">Invoice not read: {invoiceError}</InlineAlert>}
            <div className="flex flex-wrap items-end gap-3">
              <Field label={invoice ? "Replace invoice (optional)" : "Invoice file (PDF or image)"} htmlFor="inv">
                <input id="inv" type="file" accept={INVOICE_ACCEPT} disabled={Boolean(busy)} className="block text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-700 file:px-3 file:py-2 file:text-slate-100"
                  onChange={(e) => setInvoiceFile(e.target.files?.[0] || null)} />
              </Field>
              <Button icon={FileText} disabled={!invoiceFile || Boolean(busy)} loading={busy?.what === "invoice"} onClick={submitInvoice}>
                {invoice ? "Replace invoice" : "Read invoice"}
              </Button>
            </div>
            {!invoice && (
              <label className="flex items-center gap-2 text-xs text-slate-400">
                <input type="checkbox" checked={skipInvoice} onChange={(e) => setSkipInvoice(e.target.checked)} />
                Continue without an invoice (invoice matching is skipped and the assessment reports it as missing evidence)
              </label>
            )}
          </div>
        )}
      </Step>

      {/* 4. ORIGIN X-RAY */}
      <Step n={4} title="Origin (reference) X-ray" status={!reportReady || !invoiceDone ? "locked" : baseline ? "done" : "current"}>
        {!reportReady || !invoiceDone ? (
          <p className="text-sm text-slate-400">Upload the invoice first (or choose to continue without it).</p>
        ) : (
          <div className="space-y-4">
            {baseline && <ScanDone section={baseline} label="Origin X-ray" />}
            {results[STAGE_BASELINE] && (
              <ScanAnalysisView analysis={results[STAGE_BASELINE]} previewUrl={previews[STAGE_BASELINE]} title="Origin X-ray" />
            )}
            {!baseline && (
              <>
                <XrayUploader file={files[STAGE_BASELINE] || null} previewUrl={previews[STAGE_BASELINE]} onSelect={pickFile(STAGE_BASELINE)} onRemove={() => pickFile(STAGE_BASELINE)(null)} disabled={Boolean(busy)} />
                <Button icon={ScanSearch} disabled={!files[STAGE_BASELINE] || Boolean(busy)} loading={busy?.what === STAGE_BASELINE} onClick={() => submitScan(STAGE_BASELINE)}>
                  Analyse origin X-ray
                </Button>
              </>
            )}
          </div>
        )}
      </Step>

      {/* 5. TRANSPORT */}
      <Step n={5} title="Transport monitoring" status={!baseline ? "locked" : destination ? "done" : "current"}>
        {!baseline ? (
          <p className="text-sm text-slate-400">Starts after the origin X-ray.</p>
        ) : (
          <div className="space-y-2 text-sm text-slate-300">
            <p>
              {report.sensors.reading_count} sensor reading{report.sensors.reading_count === 1 ? "" : "s"} recorded
              {destination ? " between the two X-rays" : " since the origin X-ray"};{" "}
              {report.sensors.events.filter((e) => e.in_transit_window).length} container event(s) in that period.
            </p>
            {report.sensors.reading_count === 0 && (
              <p className="text-xs text-slate-500">No readings yet. Missing sensor data is reported as missing evidence, not as suspicious activity.</p>
            )}
            <Link to={`/containers/${containerId}`} className="text-cyan-300 hover:underline">View live sensor data →</Link>
          </div>
        )}
      </Step>

      {/* 6. DESTINATION X-RAY */}
      <Step n={6} title="Destination (final) X-ray" status={!baseline ? "locked" : destination ? "done" : "current"}>
        {!baseline ? (
          <p className="text-sm text-slate-400">Available after the origin X-ray, when the container arrives.</p>
        ) : (
          <div className="space-y-4">
            {destination && <ScanDone section={destination} label="Destination X-ray" />}
            {results[STAGE_DESTINATION] && (
              <ScanAnalysisView analysis={results[STAGE_DESTINATION]} previewUrl={previews[STAGE_DESTINATION]} title="Destination X-ray" />
            )}
            {!destination && (
              <>
                <p className="text-xs text-slate-500">Compared automatically with the origin X-ray (object differences and SSIM).</p>
                <XrayUploader file={files[STAGE_DESTINATION] || null} previewUrl={previews[STAGE_DESTINATION]} onSelect={pickFile(STAGE_DESTINATION)} onRemove={() => pickFile(STAGE_DESTINATION)(null)} disabled={Boolean(busy)} />
                <Button icon={ScanSearch} disabled={!files[STAGE_DESTINATION] || Boolean(busy)} loading={busy?.what === STAGE_DESTINATION} onClick={() => submitScan(STAGE_DESTINATION)}>
                  Analyse destination X-ray
                </Button>
              </>
            )}
          </div>
        )}
      </Step>

      {/* 7. RESULT */}
      <Step n={7} title="Combined result" status={!destination ? "locked" : "current"}>
        {!destination ? (
          <p className="text-sm text-slate-400">Produced after the destination X-ray from all the evidence.</p>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 text-sm text-slate-300">
              <ShieldCheck size={18} className="text-cyan-300" />
              Combined assessment: <VerdictBadge verdict={report.assessment.verdict} />
              <span className="text-slate-500">{humanize(report.assessment.suggested_action || "")}</span>
            </div>
            <Button onClick={() => navigate(`/inspections/${shipmentId}`)}>Open inspection results &amp; decide</Button>
          </div>
        )}
      </Step>

      <Modal open={modal === "create"} onClose={() => setModal(null)} title="Register new shipment" subtitle={container ? `It will be assigned to ${container.container_number}.` : ""} size="max-w-2xl">
        <ShipmentForm
          onCancel={() => setModal(null)}
          onCreated={(created) => {
            setShipments((s) => [created, ...s]);
            linkShipment(created.id, `Shipment ${created.shipment_ref}`);
          }}
        />
      </Modal>

      <Modal open={modal === "assign"} onClose={() => setModal(null)} title="Assign existing shipment" subtitle={container ? `To ${container.container_number}` : ""}>
        <div className="space-y-4">
          <Field label="Shipment" htmlFor="as">
            <select id="as" className={inputClass} value={assignId} onChange={(e) => setAssignId(e.target.value)}>
              <option value="">Select a shipment…</option>
              {unassigned.map((s) => <option key={s.id} value={s.id}>{s.shipment_ref}</option>)}
            </select>
          </Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button>
            <Button disabled={!assignId} loading={busy?.what === "assign"} onClick={() => linkShipment(assignId, "Shipment")}>Assign</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export default Analyze;
