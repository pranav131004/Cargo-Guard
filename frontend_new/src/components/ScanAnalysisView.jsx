// One scan's analysis (POST /scans/upload result): verdict, both models'
// detections on the image, risk explanation, SSIM and invoice comparison.
// Extracted unchanged from the original Analyze page so the officer sees
// the same per-scan view in the guided inspection.
import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import { AlertTriangle, Boxes, ShieldAlert } from "lucide-react";

import { storageUrl } from "../services/api";
import { Card } from "./ui/Card";
import XrayPreview from "./XrayPreview";
import DetectionResults from "./DetectionResults";
import CargoDetectionResults from "./CargoDetectionResults";
import { MODEL_LABEL, MODEL1, MODEL2, model1Detections, model2Detections } from "../utils/detections";
import RiskScore from "./RiskScore";
import AnalysisMetrics from "./AnalysisMetrics";
import InvoiceComparison from "./InvoiceComparison";
import VerdictBanner from "./VerdictBanner";
import RiskExplanation from "./RiskExplanation";
import SsimComparison from "./SsimComparison";

const TABS = [
  { id: "detections", label: "Detections" },
  { id: "risk", label: "Risk & explanation" },
  { id: "ssim", label: "SSIM comparison" },
  { id: "documents", label: "Invoice" },
];

function ScanAnalysisView({ analysis, previewUrl = null, title = "", invoiceUpload = null, invoiceError = null, invoiceFileName = null }) {
  const [tab, setTab] = useState("detections");
  const [selectedDetection, setSelectedDetection] = useState(null);
  const [showModel1, setShowModel1] = useState(true);
  const [showModel2, setShowModel2] = useState(true);
  const analysisPreview = previewUrl;
  const invoiceFile = invoiceFileName ? { name: invoiceFileName } : null;

  const risk = analysis?.risk_assessment;
  const model1 = useMemo(() => model1Detections(analysis), [analysis]);
  const model2 = useMemo(() => model2Detections(analysis), [analysis]);
  const visibleBoxes = [
    ...(showModel1 ? model1 : []),
    ...(showModel2 ? model2 : []),
  ];

  return (
    <div className="space-y-6">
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
              {title || "Inspection image"}
            </h2>

            <p className="text-sm text-slate-400">
              Shipment{" "}
              <strong>
                {analysis.shipment.shipment_ref}
              </strong>
              {title ? ` · ${title}` : ""} · Select a detection to inspect it.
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
    </div>
  );
}

export default ScanAnalysisView;
