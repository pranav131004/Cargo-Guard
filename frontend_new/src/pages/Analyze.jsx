
import { useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  ScanSearch,
  Plus,
  Info,
  Loader2,
  AlertTriangle,
  FlaskConical,
  RotateCcw,
  PackageSearch,
  FileText,
  ImagePlus,
  Ship,
  X,
  CheckCircle2,
} from "lucide-react";

import { listShipments, uploadScan } from "../services/api";
import { useToast } from "../context/ToastContext";
import { DETECTION_IS_MOCK } from "../utils/constants";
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
import RiskScore from "../components/RiskScore";
import AnalysisMetrics from "../components/AnalysisMetrics";
import InvoiceComparison from "../components/InvoiceComparison";
import DecisionPanel from "../components/DecisionPanel";

const TABS = [
  { id: "detections", label: "Detections" },
  { id: "risk", label: "Risk assessment" },
  { id: "documents", label: "Documents" },
];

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
  const [analysis, setAnalysis] = useState(null);
  const [analysisPreview, setAnalysisPreview] = useState(null);
  const [error, setError] = useState(null);

  const [tab, setTab] = useState("detections");
  const [selectedDetection, setSelectedDetection] = useState(null);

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

    try {
      // Current backend API accepts only shipment ID and primary X-ray.
      // Invoice and reference X-ray are retained on the frontend.
      const result = await uploadScan(shipmentId, file);

      setAnalysis(result);
      setAnalysisPreview(previewUrl);
      setSelectedDetection(null);
      setTab("detections");

      toast.success("X-ray analysis complete", "Scan processed");
    } catch (err) {
      setError(err.message || "Unable to analyze this image.");

      toast.error(
        err.message || "Analysis failed",
        "Upload failed"
      );
    } finally {
      setAnalyzing(false);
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
    setError(null);
    setSelectedDetection(null);
    setTab("detections");

    navigate("/analyze", {
      replace: true,
      state: null,
    });
  };

  const risk = analysis?.risk_assessment;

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

      {DETECTION_IS_MOCK && (
        <InlineAlert tone="warning">
          <span className="flex items-start gap-2">
            <FlaskConical size={16} className="mt-0.5 shrink-0" />

            <span>
              <strong>Demonstration detector.</strong> The backend currently
              returns simulated detections. YOLOv8 is not connected yet, so
              detected objects and risk scores are not real inspection findings.
            </span>
          </span>
        </InlineAlert>
      )}

      {(invoiceFile || refXrayFile) && (
        <div className="flex items-start gap-3 rounded-xl border border-cyan-500/20 bg-cyan-500/5 p-4 text-sm text-cyan-100">
          <Info size={17} className="mt-0.5 shrink-0 text-cyan-300" />

          <div>
            <p className="font-semibold">
              Supporting files selected
            </p>

            {invoiceFile && (
              <p className="mt-1 text-slate-300">
                Invoice: {invoiceFile.name}
              </p>
            )}

            {refXrayFile && (
              <p className="mt-1 text-slate-300">
                Reference X-ray: {refXrayFile.name}
              </p>
            )}

            <p className="mt-2 text-xs text-slate-400">
              These files are retained in this page, but invoice OCR and
              reference-image comparison are not connected to the backend yet.
            </p>
          </div>
        </div>
      )}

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

                  Uploading the image and running detection and risk assessment...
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
                  accept=".pdf,.png,.jpg,.jpeg,.doc,.docx"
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
                The current scan API accepts the primary X-ray only. The
                invoice and reference X-ray are not uploaded or processed by
                this API yet.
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
            <AnalysisMetrics analysis={analysis} />

            <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">

              {/* X-RAY PREVIEW */}
              <Card className="xl:col-span-3" padded={false}>
                <div className="border-b border-slate-700 px-5 py-4">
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

                <div className="p-4">
                  {analysisPreview ? (
                    <XrayPreview
                      src={analysisPreview}
                      detections={analysis.detections}
                      selectedId={selectedDetection}
                      onSelect={setSelectedDetection}
                    />
                  ) : (
                    <p className="text-sm text-slate-400">
                      Image preview unavailable.
                    </p>
                  )}

                  <p className="mt-3 text-xs text-slate-500">
                    This preview uses the image selected in this session.
                    The backend does not yet expose a URL for stored scan images.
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
                    <DetectionResults
                      detections={analysis.detections}
                      selectedId={selectedDetection}
                      onSelect={setSelectedDetection}
                    />
                  )}

                  {tab === "risk" && risk && (
                    <div className="space-y-5">
                      <RiskScore
                        level={risk.risk_level}
                        score={risk.risk_score}
                      />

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

                  {tab === "documents" && (
                    <div className="space-y-4">
                      <InvoiceComparison
                        shipment={analysis.shipment}
                        detections={analysis.detections}
                        inconsistencies={risk?.inconsistencies || []}
                        invoiceFileName={invoiceFile?.name}
                      />

                      {refXrayFile && (
                        <div className="rounded-xl border border-slate-700 bg-slate-900 p-3">
                          <p className="text-sm font-semibold text-slate-200">
                            Reference X-ray selected
                          </p>

                          <p className="mt-1 text-xs text-slate-400">
                            {refXrayFile.name}
                          </p>

                          <p className="mt-2 text-xs text-amber-300">
                            SSIM comparison is not connected to the backend yet.
                          </p>
                        </div>
                      )}
                    </div>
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
