
import { useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  ScanSearch,
  Plus,
  Loader2,
  AlertTriangle,
  RotateCcw,
  PackageSearch,
  FileText,
  ImagePlus,
  Ship,
  X,
  CheckCircle2,
  ShieldAlert,
  Boxes,
} from "lucide-react";

import {
  listShipments,
  uploadScan,
  uploadInvoice,
  storageUrl,
} from "../services/api";
import { useToast } from "../context/ToastContext";
import { INVOICE_ACCEPT } from "../utils/constants";
import { toList } from "../utils/helpers";

import {
  PageHeader,
  Card,
  SectionHeader,
  Button,
  Field,
  inputClass,
} from "../components/ui/Card";

import { InlineAlert } from "../components/ui/States";
import Modal from "../components/ui/Modal";
import ShipmentForm from "../components/ShipmentForm";
import XrayUploader from "../components/XrayUploader";
import XrayPreview from "../components/XrayPreview";
import DetectionResults from "../components/DetectionResults";
import CargoDetectionResults from "../components/CargoDetectionResults";
import {
  MODEL_LABEL,
  MODEL1,
  MODEL2,
  model1Detections,
  model2Detections,
} from "../utils/detections";
import RiskScore from "../components/RiskScore";
import AnalysisMetrics from "../components/AnalysisMetrics";
import InvoiceComparison from "../components/InvoiceComparison";
import DecisionPanel from "../components/DecisionPanel";
import VerdictBanner from "../components/VerdictBanner";
import RiskExplanation from "../components/RiskExplanation";
import SsimComparison from "../components/SsimComparison";

const TABS = [
  { id: "detections", label: "Detections" },
  { id: "risk", label: "Risk & explanation" },
  { id: "ssim", label: "SSIM comparison" },
  { id: "documents", label: "Invoice" },
];

// What the page shows while each backend step runs.
const STAGE_TEXT = {
  invoice: "Step 1 of 2: reading the invoice with OCR and Gemini. This usually takes 30 to 45 seconds...",
  scan: "Step 2 of 2: running both YOLO models (prohibited objects and general cargo), the risk engine and the SSIM comparison...",
};

function FileUpload({
  title,
  description,
  icon: Icon,
  file,
  onChange,
  accept,
  required = false,
}) {
  return (
    <div className="rounded-xl border border-dashed border-slate-600 bg-slate-900/60 p-4">
      <div className="mb-3 flex items-center gap-3">
        <div className="rounded-lg bg-cyan-400/10 p-2 text-cyan-300">
          <Icon size={19} />
        </div>

        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-slate-100">
            {title}
          </p>

          <p className="text-xs text-slate-400">
            {description}
          </p>
        </div>

        <span
          className={`rounded-full border px-2 py-1 text-[10px] font-semibold ${
            required
              ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
              : "border-slate-600 text-slate-400"
          }`}
        >
          {required ? "REQUIRED" : "OPTIONAL"}
        </span>
      </div>

      {file ? (
        <div className="flex items-center gap-2 rounded-lg border border-cyan-500/20 bg-cyan-500/5 p-3">
          <CheckCircle2 size={17} className="shrink-0 text-emerald-400" />

          <span className="min-w-0 flex-1 truncate text-sm text-slate-200">
            {file.name}
          </span>

          <button
            type="button"
            onClick={() => onChange(null)}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-700 hover:text-white"
            aria-label={`Remove ${title}`}
          >
            <X size={16} />
          </button>
        </div>
      ) : (
        <label className="flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-950/50 px-3 py-3 text-sm text-slate-300 transition hover:border-cyan-500/60 hover:text-cyan-300">
          <ImagePlus size={16} />
          Choose file

          <input
            type="file"
            accept={accept}
            required={required}
            className="hidden"
            onChange={(event) => {
              const selected = event.target.files?.[0] ?? null;
              onChange(selected);
              event.target.value = "";
            }}
          />
        </label>
      )}
    </div>
  );
}

function Analyze() {
  const location = useLocation();
  const navigate = useNavigate();
  const toast = useToast();

  const passed = location.state ?? {};

  const [shipments, setShipments] = useState([]);
  const [shipmentsLoading, setShipmentsLoading] = useState(true);
  const [shipmentsError, setShipmentsError] = useState(null);
  const [shipmentId, setShipmentId] = useState(passed.shipmentId ?? "");
  const [creating, setCreating] = useState(false);

  // Required primary X-ray
  const [file, setFile] = useState(passed.xrayFile ?? null);

  const [previewUrl, setPreviewUrl] = useState(() =>
    passed.xrayFile ? URL.createObjectURL(passed.xrayFile) : null
  );

  // Required invoice and optional reference X-ray
  const [invoiceFile, setInvoiceFile] = useState(
    passed.invoiceFile ?? null
  );

  const [refXrayFile, setRefXrayFile] = useState(
    passed.refXrayFile ?? null
  );

  const [analyzing, setAnalyzing] = useState(false);
  const [stage, setStage] = useState(null); // "invoice" | "scan" | null
  const [analysis, setAnalysis] = useState(null);
  const [invoiceUpload, setInvoiceUpload] = useState(null);
  const [invoiceError, setInvoiceError] = useState(null);
  const [analysisPreview, setAnalysisPreview] = useState(null);
  const [error, setError] = useState(null);

  const [tab, setTab] = useState("detections");
  const [selectedDetection, setSelectedDetection] = useState(null);

  // Which model's boxes are drawn on the image.
  const [showModel1, setShowModel1] = useState(true);
  const [showModel2, setShowModel2] = useState(true);

  // Fetch shipments
  useEffect(() => {
    let cancelled = false;

    listShipments()
      .then((data) => {
        if (!cancelled) setShipments(toList(data));
      })
      .catch((err) => {
        if (!cancelled) setShipmentsError(err.message);
      })
      .finally(() => {
        if (!cancelled) setShipmentsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  // Clean up image preview URLs
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);

      if (analysisPreview && analysisPreview !== previewUrl) {
        URL.revokeObjectURL(analysisPreview);
      }
    };
  }, []);

  const handleSelectFile = (selectedFile) => {
    if (!selectedFile) return;

    if (previewUrl && previewUrl !== analysisPreview) {
      URL.revokeObjectURL(previewUrl);
    }

    setFile(selectedFile);
    setPreviewUrl(URL.createObjectURL(selectedFile));
    setAnalysis(null);
    setAnalysisPreview(null);
    setError(null);
  };

  const handleRemoveFile = () => {
    if (previewUrl && previewUrl !== analysisPreview) {
      URL.revokeObjectURL(previewUrl);
    }

    setFile(null);
    setPreviewUrl(null);
    setAnalysis(null);
    setAnalysisPreview(null);
  };

  const selectedShipment = useMemo(
    () => shipments.find((shipment) => shipment.id === shipmentId) || null,
    [shipments, shipmentId]
  );

  // All three conditions must be satisfied except reference X-ray.
  const canAnalyze = Boolean(
    shipmentId && file && invoiceFile && !analyzing
  );

  const runAnalysis = async () => {
    if (!shipmentId || !file || !invoiceFile) {
      setError(
        "Please select a shipment, upload the primary X-ray image and upload the invoice."
      );
      return;
    }

    setError(null);
    setAnalyzing(true);
    setInvoiceUpload(null);
    setInvoiceError(null);

    // Step 1: invoice OCR + Gemini. It must run before the scan so the
    // scan's invoice comparison uses this invoice. A failure here (e.g.
    // Gemini busy) does not stop the X-ray analysis.
    let invoiceFailed = null;
    try {
      setStage("invoice");
      const inv = await uploadInvoice(shipmentId, invoiceFile);
      setInvoiceUpload(inv);
    } catch (err) {
      invoiceFailed = err.message || "Invoice processing failed.";
      setInvoiceError(invoiceFailed);
      toast.error(invoiceFailed, "Invoice not read");
    }

    // Step 2: YOLO + risk engine + SSIM (+ invoice comparison).
    try {
      setStage("scan");
      const result = await uploadScan(shipmentId, file, refXrayFile);

      setAnalysis(result);
      setAnalysisPreview(previewUrl);
      setSelectedDetection(null);
      setTab("detections");

      toast.success(
        invoiceFailed
          ? "X-ray analysed. The invoice could not be read; see the Invoice tab."
          : "X-ray and invoice analysed",
        "Scan processed"
      );
    } catch (err) {
      setError(err.message || "Unable to analyze this image.");

      toast.error(
        err.message || "Analysis failed",
        "Upload failed"
      );
    } finally {
      setAnalyzing(false);
      setStage(null);
    }
  };

  const startNew = () => {
    if (previewUrl && previewUrl !== analysisPreview) {
      URL.revokeObjectURL(previewUrl);
    }

    setAnalysis(null);
    setAnalysisPreview(null);
    setFile(null);
    setPreviewUrl(null);
    setInvoiceFile(null);
    setRefXrayFile(null);
    setInvoiceUpload(null);
    setInvoiceError(null);
    setError(null);
    setSelectedDetection(null);
    setTab("detections");

    navigate("/analyze", {
      replace: true,
      state: null,
    });
  };

  const risk = analysis?.risk_assessment;

  // Both models' results, tagged with the model that produced them.
  const model1 = useMemo(() => model1Detections(analysis), [analysis]);
  const model2 = useMemo(() => model2Detections(analysis), [analysis]);
  const visibleBoxes = [
    ...(showModel1 ? model1 : []),
    ...(showModel2 ? model2 : []),
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6">

      <PageHeader
        icon={ScanSearch}
        title="Cargo X-ray Analysis"
        subtitle="Inspect cargo images, review detected objects and assess shipment risk."
        actions={
          analysis && (
            <Button
              variant="secondary"
              icon={RotateCcw}
              onClick={startNew}
            >
              New analysis
            </Button>
          )
        }
      />

      {!analysis && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">

          {/* SHIPMENT DETAILS */}
          <Card className="lg:col-span-2">
            <SectionHeader
              icon={PackageSearch}
              title="1. Shipment details"
              subtitle="Select the shipment associated with this cargo scan."
            />

            <Field
              label="Select shipment"
              required
              htmlFor="shipment-select"
            >
              <select
                id="shipment-select"
                value={shipmentId}
                onChange={(event) => setShipmentId(event.target.value)}
                disabled={shipmentsLoading || analyzing}
                className={inputClass}
              >
                <option value="">
                  {shipmentsLoading
                    ? "Loading shipments..."
                    : "Choose a shipment"}
                </option>

                {shipments.map((shipment) => (
                  <option key={shipment.id} value={shipment.id}>
                    {shipment.shipment_ref}
                    {shipment.declared_category
                      ? ` · ${shipment.declared_category}`
                      : ""}
                  </option>
                ))}
              </select>
            </Field>

            {shipmentsError && (
              <p className="mt-2 text-sm text-red-400">
                {shipmentsError}
              </p>
            )}

            <Button
              variant="secondary"
              icon={Plus}
              onClick={() => setCreating(true)}
              className="mt-3"
              disabled={analyzing}
            >
              Register new shipment
            </Button>

            {selectedShipment && (
              <motion.dl
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                className="mt-5 space-y-3 rounded-xl border border-slate-700 bg-slate-950/60 p-4 text-sm"
              >
                <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
                  <Ship size={17} className="text-cyan-300" />

                  <span className="font-semibold text-slate-100">
                    Shipment information
                  </span>
                </div>

                <div className="flex justify-between gap-3">
                  <dt className="text-slate-400">Category</dt>

                  <dd className="font-medium capitalize text-slate-200">
                    {selectedShipment.declared_category || "—"}
                  </dd>
                </div>

                <div className="flex justify-between gap-3">
                  <dt className="text-slate-400">Route</dt>

                  <dd className="text-right font-medium text-slate-200">
                    {selectedShipment.origin_country || "—"} →{" "}
                    {selectedShipment.destination_country || "—"}
                  </dd>
                </div>

                <div className="flex justify-between gap-3">
                  <dt className="text-slate-400">Weight</dt>

                  <dd className="font-medium text-slate-200">
                    {selectedShipment.declared_weight_kg != null
                      ? `${selectedShipment.declared_weight_kg} kg`
                      : "Not declared"}
                  </dd>
                </div>

                <div>
                  <dt className="text-slate-400">
                    Declared contents
                  </dt>

                  <dd className="mt-1 text-slate-200">
                    {selectedShipment.declared_contents || "Not declared"}
                  </dd>
                </div>
              </motion.dl>
            )}
          </Card>

          {/* UPLOAD AND ANALYSIS */}
          <div className="space-y-6 lg:col-span-3">

            {/* PRIMARY X-RAY */}
            <Card>
              <SectionHeader
                icon={ScanSearch}
                title="2. Primary X-ray image"
                subtitle="Upload the cargo X-ray image. This file is required."
              />

              <XrayUploader
                file={file}
                previewUrl={previewUrl}
                onSelect={handleSelectFile}
                onRemove={handleRemoveFile}
                disabled={analyzing}
              />

              {error && (
                <div className="mt-4">
                  <InlineAlert>{error}</InlineAlert>
                </div>
              )}

              <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center">
                <Button
                  onClick={runAnalysis}
                  disabled={!canAnalyze}
                  loading={analyzing}
                  icon={ScanSearch}
                  className="sm:min-w-52"
                >
                  {analyzing ? "Analyzing..." : "Upload & Analyze"}
                </Button>

                {!shipmentId && (
                  <p className="text-xs text-slate-400">
                    Select a shipment first.
                  </p>
                )}

                {shipmentId && !file && (
                  <p className="text-xs text-slate-400">
                    Add the primary X-ray image to continue.
                  </p>
                )}

                {shipmentId && file && !invoiceFile && (
                  <p className="text-xs text-amber-300">
                    Upload the invoice to continue.
                  </p>
                )}
              </div>

              {analyzing && (
                <div
                  className="mt-4 flex items-center gap-3 rounded-xl border border-cyan-500/20 bg-cyan-500/5 px-4 py-3 text-sm text-slate-300"
                  role="status"
                >
                  <Loader2
                    size={17}
                    className="animate-spin text-cyan-300"
                  />

                  {STAGE_TEXT[stage] || "Working..."}
                </div>
              )}
            </Card>

            {/* SUPPORTING DOCUMENTS */}
            <Card>
              <SectionHeader
                icon={FileText}
                title="3. Supporting documents"
                subtitle="Invoice is required. Reference X-ray is optional."
              />

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">

                <FileUpload
                  title="Commercial invoice"
                  description="Required invoice document for cargo verification."
                  icon={FileText}
                  file={invoiceFile}
                  onChange={setInvoiceFile}
                  accept={INVOICE_ACCEPT}
                  required
                />

                <FileUpload
                  title="Reference X-ray"
                  description="Expected or previously scanned cargo image."
                  icon={ImagePlus}
                  file={refXrayFile}
                  onChange={setRefXrayFile}
                  accept="image/*"
                />

              </div>

              <p className="mt-3 text-xs text-slate-400">
                The invoice is read with OCR and Gemini and compared with the
                detections from both YOLO models. The reference X-ray is used for the SSIM
                comparison. Without one, the shipment's earlier scan is used
                if it has one.
              </p>
            </Card>
          </div>
        </div>
      )}

      {/* ANALYSIS RESULTS */}
      <AnimatePresence>
        {analysis && (
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            className="space-y-6"
          >
            <VerdictBanner
              verdict={analysis.verdict}
              reason={analysis.verdict_reason}
              risk={risk}
            />

            <AnalysisMetrics analysis={analysis} />

            <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">

              {/* X-RAY PREVIEW */}
              <Card className="xl:col-span-3" padded={false}>
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-700 px-5 py-4">
                  <div>
                    <h2 className="text-lg font-bold text-slate-100">
                      Inspection image
                    </h2>

                    <p className="text-sm text-slate-400">
                      Shipment{" "}
                      <strong>
                        {analysis.shipment.shipment_ref}
                      </strong>{" "}
                      · Select a detection to inspect it.
                    </p>
                  </div>

                  <div
                    className="flex flex-wrap gap-2"
                    role="group"
                    aria-label="Show boxes from"
                  >
                    {[
                      [MODEL1, showModel1, setShowModel1, model1.length, "cyan"],
                      [MODEL2, showModel2, setShowModel2, model2.length, "amber"],
                    ].map(([id, on, set, count, color]) => (
                      <button
                        key={id}
                        type="button"
                        aria-pressed={on}
                        onClick={() => set(!on)}
                        className={`rounded-full border px-3 py-1 text-xs font-semibold transition ${
                          on
                            ? color === "cyan"
                              ? "border-cyan-400/50 bg-cyan-400/10 text-cyan-300"
                              : "border-amber-400/50 bg-amber-400/10 text-amber-300"
                            : "border-slate-600 text-slate-500 hover:text-slate-300"
                        }`}
                      >
                        {id === MODEL1 ? "Model 1" : "Model 2"} ({count})
                      </button>
                    ))}
                  </div>
                </div>

                <div className="p-4">
                  {analysisPreview || storageUrl(analysis.scan?.image_path) ? (
                    <XrayPreview
                      src={analysisPreview || storageUrl(analysis.scan?.image_path)}
                      detections={visibleBoxes}
                      selectedId={selectedDetection}
                      onSelect={setSelectedDetection}
                    />
                  ) : (
                    <p className="text-sm text-slate-400">
                      Image preview unavailable.
                    </p>
                  )}

                  <p className="mt-3 text-xs text-slate-500">
                    Boxes are the real detections returned by the backend:
                    solid cyan/red for Model 1 (prohibited objects), dashed
                    amber for Model 2 (general cargo).
                  </p>
                </div>
              </Card>

              {/* RESULT TABS */}
              <Card className="xl:col-span-2" padded={false}>
                <div
                  role="tablist"
                  aria-label="Analysis sections"
                  className="flex overflow-x-auto border-b border-slate-700 px-2"
                >
                  {TABS.map((item) => (
                    <button
                      key={item.id}
                      role="tab"
                      aria-selected={tab === item.id}
                      onClick={() => setTab(item.id)}
                      className={`relative whitespace-nowrap px-4 py-3.5 text-sm font-semibold transition ${
                        tab === item.id
                          ? "text-cyan-300"
                          : "text-slate-400 hover:text-white"
                      }`}
                    >
                      {item.label}

                      {tab === item.id && (
                        <motion.span
                          layoutId="analysis-tab"
                          className="absolute inset-x-3 bottom-0 h-0.5 rounded-full bg-cyan-400"
                        />
                      )}
                    </button>
                  ))}
                </div>

                <div role="tabpanel" className="p-5">

                  {tab === "detections" && (
                    <div className="space-y-6">
                      <section>
                        <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-100">
                          <ShieldAlert size={16} className="text-red-400" />
                          {MODEL_LABEL[MODEL1]}
                          <span className="text-xs font-normal text-slate-400">
                            ({model1.length})
                          </span>
                        </h3>
                        <p className="mb-3 text-xs text-slate-500">
                          OPIXray YOLOv8. Drives the risk score and the verdict.
                        </p>
                        <DetectionResults
                          detections={model1}
                          selectedId={selectedDetection}
                          onSelect={setSelectedDetection}
                          emptyText="No prohibited objects were found in this scan."
                        />
                      </section>

                      <section>
                        <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold text-slate-100">
                          <Boxes size={16} className="text-amber-300" />
                          {MODEL_LABEL[MODEL2]}
                          <span className="text-xs font-normal text-slate-400">
                            ({model2.length})
                          </span>
                        </h3>
                        <p className="mb-3 text-xs text-slate-500">
                          {analysis.cargo_detections?.model_name || "Model 2"}.
                          Used for invoice matching only; it does not change
                          the risk score or the verdict.
                        </p>
                        <CargoDetectionResults
                          run={analysis.cargo_detections}
                          detections={model2}
                          selectedId={selectedDetection}
                          onSelect={setSelectedDetection}
                        />
                      </section>
                    </div>
                  )}

                  {tab === "risk" && !risk && (
                    <p className="text-sm text-slate-400">
                      No risk assessment was returned for this scan.
                    </p>
                  )}

                  {tab === "risk" && risk && (
                    <div className="space-y-5">
                      <RiskScore
                        level={risk.risk_level}
                        score={risk.risk_score}
                      />

                      <RiskExplanation explanation={analysis.explanation} />

                      <div>
                        <h3 className="mb-2 text-sm font-semibold text-slate-100">
                          Risk reasons
                        </h3>

                        <ul className="space-y-2">
                          {(risk.reasons || []).map((reason, index) => (
                            <li
                              key={index}
                              className="flex items-start gap-2 text-sm text-slate-300"
                            >
                              <AlertTriangle
                                size={14}
                                className="mt-0.5 shrink-0 text-amber-400"
                              />
                              {reason}
                            </li>
                          ))}
                        </ul>
                      </div>

                      {(risk.inconsistencies || []).length > 0 && (
                        <div>
                          <h3 className="mb-2 text-sm font-semibold text-slate-100">
                            Inconsistencies
                          </h3>

                          <ul className="space-y-2">
                            {risk.inconsistencies.map((item, index) => (
                              <li
                                key={index}
                                className="flex items-start gap-2 text-sm text-amber-200"
                              >
                                <AlertTriangle
                                  size={14}
                                  className="mt-0.5 shrink-0 text-amber-400"
                                />
                                {item}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  )}

                  {tab === "ssim" && (
                    <SsimComparison comparison={analysis.ssim_comparison} />
                  )}

                  {tab === "documents" && (
                    <InvoiceComparison
                      shipment={analysis.shipment}
                      invoiceUpload={invoiceUpload}
                      invoiceError={invoiceError}
                      invoiceFileName={invoiceFile?.name}
                      comparison={analysis.invoice_comparison}
                      inconsistencies={risk?.inconsistencies || []}
                    />
                  )}
                </div>
              </Card>
            </div>

            {/* OFFICER DECISION */}
            <Card>
              <SectionHeader
                icon={ScanSearch}
                title="Officer decision"
                subtitle="AI provides evidence; the officer makes the final call."
              />

              <DecisionPanel shipmentId={analysis.shipment.id} />
            </Card>
          </motion.div>
        )}
      </AnimatePresence>

      {/* NEW SHIPMENT MODAL */}
      <Modal
        open={creating}
        onClose={() => setCreating(false)}
        title="Register new shipment"
        subtitle="It will be selected for this analysis."
        size="max-w-2xl"
      >
        <ShipmentForm
          onCancel={() => setCreating(false)}
          onCreated={(created) => {
            setShipments((previous) => [created, ...previous]);
            setShipmentId(created.id);
            setCreating(false);

            toast.success(
              `Shipment ${created.shipment_ref} registered`,
              "Shipment created"
            );
          }}
        />
      </Modal>
    </div>
  );
}

export default Analyze;
