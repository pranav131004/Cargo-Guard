import { useState } from "react";
import { useLocation } from "react-router-dom";
import { ShieldAlert, ShieldCheck, AlertTriangle, Info, CheckCircle2 } from "lucide-react";
import { createShipment, uploadScan, recordDecision } from "../services/api";

const RISK_STYLES = {
  low: "bg-green-100 text-green-700",
  medium: "bg-yellow-100 text-yellow-700",
  high: "bg-orange-100 text-orange-700",
  critical: "bg-red-100 text-red-700",
};

const DECISIONS = [
  { value: "cleared", label: "Clear Shipment", style: "bg-green-600 hover:bg-green-700" },
  { value: "flagged", label: "Flag for Review", style: "bg-yellow-500 hover:bg-yellow-600" },
  { value: "seized", label: "Seize", style: "bg-red-600 hover:bg-red-700" },
  { value: "rejected", label: "Reject Shipment", style: "bg-slate-700 hover:bg-slate-800" },
];

function Analyze() {
  const location = useLocation();
  const passedFiles = location.state ?? {};

  // Step 1: shipment details
  const [shipmentRef, setShipmentRef] = useState("");
  const [declaredCategory, setDeclaredCategory] = useState("");
  const [declaredContents, setDeclaredContents] = useState("");
  const [declaredWeight, setDeclaredWeight] = useState("");
  const [shipment, setShipment] = useState(null);
  const [shipmentError, setShipmentError] = useState(null);
  const [creatingShipment, setCreatingShipment] = useState(false);

  // X-ray comes only from the Dashboard upload
  const [imageFile] = useState(passedFiles.xrayFile ?? null);
  const [analysis, setAnalysis] = useState(null);
  const [uploadError, setUploadError] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);

  // Officer's final decision — this is what actually populates Inspection History
  const [decisionNotes, setDecisionNotes] = useState("");
  const [recordedDecision, setRecordedDecision] = useState(null);
  const [decisionError, setDecisionError] = useState(null);
  const [recordingDecision, setRecordingDecision] = useState(null); // holds which decision value is in flight

  // The invoice file and reference X-ray from the Dashboard aren't sent anywhere yet —
  // there's no backend endpoint for them in services/api.js. We just surface that they
  // were carried over so nothing looks silently lost.
  const carriedOverInvoice = passedFiles.invoiceFile ?? null;
  const carriedOverRefXray = passedFiles.refXrayFile ?? null;

  const handleCreateShipment = async (e) => {
    e.preventDefault();
    setShipmentError(null);
    setCreatingShipment(true);
    try {
      const result = await createShipment({
        shipment_ref: shipmentRef,
        declared_category: declaredCategory || null,
        declared_contents: declaredContents || null,
        declared_weight_kg: declaredWeight ? parseFloat(declaredWeight) : null,
      });
      setShipment(result);

      // No separate upload step anymore — run analysis right away using
      // whichever X-ray was picked on the Dashboard, if any.
      if (imageFile) {
        setUploadError(null);
        setAnalyzing(true);
        try {
          const analysisResult = await uploadScan(result.id, imageFile);
          setAnalysis(analysisResult);
        } catch (err) {
          setUploadError(err.message);
        } finally {
          setAnalyzing(false);
        }
      }
    } catch (err) {
      setShipmentError(err.message);
    } finally {
      setCreatingShipment(false);
    }
  };

  const handleRecordDecision = async (decisionValue) => {
    if (!shipment) return;
    setDecisionError(null);
    setRecordingDecision(decisionValue);
    try {
      const result = await recordDecision(shipment.id, decisionValue, decisionNotes || null);
      setRecordedDecision(result);
    } catch (err) {
      setDecisionError(err.message);
    } finally {
      setRecordingDecision(null);
    }
  };

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-2xl font-bold text-slate-900 md:text-3xl">New Inspection</h1>
      <p className="mt-1 text-sm text-slate-500 md:text-base">
        Enter shipment details to run AI analysis on the X-ray uploaded from the Dashboard.
      </p>

      {(carriedOverInvoice || carriedOverRefXray) && (
        <div className="mt-4 flex items-start gap-2 rounded-lg bg-blue-50 px-3 py-2.5 text-sm text-blue-800">
          <Info size={16} className="mt-0.5 shrink-0" />
          <span>
            {carriedOverInvoice && (
              <>
                Invoice <strong>{carriedOverInvoice.name}</strong> was selected on the Dashboard, but
                there's no backend endpoint yet to process it — enter the declared details manually below.
              </>
            )}
            {carriedOverInvoice && carriedOverRefXray && <br />}
            {carriedOverRefXray && (
              <>
                Reference X-ray <strong>{carriedOverRefXray.name}</strong> was also selected, but isn't
                used by the analysis yet.
              </>
            )}
          </span>
        </div>
      )}

      {/* STEP 1: SHIPMENT DETAILS */}
      <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-bold text-slate-900">1. Shipment Details</h2>

        {!shipment ? (
          <form onSubmit={handleCreateShipment} className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Shipment Reference *
              </label>
              <input
                required
                value={shipmentRef}
                onChange={(e) => setShipmentRef(e.target.value)}
                placeholder="e.g. CONT-2026-0913"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Declared Category
              </label>
              <input
                value={declaredCategory}
                onChange={(e) => setDeclaredCategory(e.target.value)}
                placeholder="e.g. electronics"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-blue-500"
              />
            </div>

            <div>
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Declared Weight (kg)
              </label>
              <input
                type="number"
                step="0.01"
                value={declaredWeight}
                onChange={(e) => setDeclaredWeight(e.target.value)}
                placeholder="e.g. 450"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-blue-500"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-sm font-medium text-slate-700">
                Declared Contents
              </label>
              <textarea
                value={declaredContents}
                onChange={(e) => setDeclaredContents(e.target.value)}
                placeholder="Description from the invoice / manifest"
                rows={3}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-blue-500"
              />
            </div>

            {shipmentError && (
              <div className="sm:col-span-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
                {shipmentError}
              </div>
            )}

            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={creatingShipment}
                className="rounded-xl bg-blue-700 px-6 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-800 disabled:opacity-60"
              >
                {creatingShipment ? "Saving..." : "Save Shipment & Continue"}
              </button>
            </div>
          </form>
        ) : (
          <div className="mt-4 rounded-lg bg-green-50 px-4 py-3 text-sm text-green-800">
            Shipment <strong>{shipment.shipment_ref}</strong> saved.
            {analyzing && " Running analysis…"}
          </div>
        )}

        {uploadError && (
          <div className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{uploadError}</div>
        )}
      </div>

      {/* RESULTS */}
      {analysis && (
        <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-bold text-slate-900">Analysis Results</h2>

          <div className="mt-4 flex items-center gap-3">
            <span
              className={`rounded-full px-4 py-1.5 text-sm font-bold uppercase ${
                RISK_STYLES[analysis.risk_assessment.risk_level] || "bg-slate-100 text-slate-700"
              }`}
            >
              {analysis.risk_assessment.risk_level} risk
            </span>
            <span className="text-sm text-slate-500">
              Score: {analysis.risk_assessment.risk_score} / 100
            </span>
          </div>

          {/* DETECTIONS */}
          <div className="mt-5">
            <h3 className="text-sm font-semibold text-slate-700">Detected Items</h3>
            {analysis.detections.length === 0 ? (
              <p className="mt-2 text-sm text-slate-400">No items detected in this scan.</p>
            ) : (
              <ul className="mt-2 space-y-2">
                {analysis.detections.map((d) => (
                  <li
                    key={d.id}
                    className={`flex items-center justify-between rounded-lg px-3 py-2 text-sm ${
                      d.is_prohibited ? "bg-red-50 text-red-800" : "bg-slate-50 text-slate-700"
                    }`}
                  >
                    <span className="flex items-center gap-2">
                      {d.is_prohibited ? <ShieldAlert size={16} /> : <ShieldCheck size={16} />}
                      {d.item_label.replaceAll("_", " ")}
                    </span>
                    <span className="text-xs font-medium">{Math.round(d.confidence * 100)}%</span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* REASONS */}
          <div className="mt-5">
            <h3 className="text-sm font-semibold text-slate-700">Risk Reasons</h3>
            <ul className="mt-2 space-y-1">
              {analysis.risk_assessment.reasons.map((r, i) => (
                <li key={i} className="flex items-start gap-2 text-sm text-slate-600">
                  <AlertTriangle size={14} className="mt-0.5 shrink-0 text-slate-400" />
                  {r}
                </li>
              ))}
            </ul>
          </div>

          {/* INCONSISTENCIES */}
          {analysis.risk_assessment.inconsistencies.length > 0 && (
            <div className="mt-5">
              <h3 className="text-sm font-semibold text-slate-700">Document Inconsistencies</h3>
              <ul className="mt-2 space-y-1">
                {analysis.risk_assessment.inconsistencies.map((r, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm text-yellow-700">
                    <AlertTriangle size={14} className="mt-0.5 shrink-0 text-yellow-500" />
                    {r}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* OFFICER DECISION — this is what writes to Inspection History */}
          <div className="mt-6 border-t border-slate-100 pt-5">
            <h3 className="text-sm font-semibold text-slate-700">Officer Decision</h3>

            {recordedDecision ? (
              <div className="mt-3 flex items-center gap-2 rounded-lg bg-green-50 px-4 py-3 text-sm text-green-800">
                <CheckCircle2 size={16} className="shrink-0" />
                Decision <strong className="uppercase">{recordedDecision.decision}</strong> recorded.
                It'll now show up in Recent Inspections and History.
              </div>
            ) : (
              <>
                <textarea
                  value={decisionNotes}
                  onChange={(e) => setDecisionNotes(e.target.value)}
                  placeholder="Optional notes for the audit trail"
                  rows={2}
                  className="mt-3 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-blue-500"
                />

                {decisionError && (
                  <div className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
                    {decisionError}
                  </div>
                )}

                <div className="mt-3 flex flex-wrap gap-2">
                  {DECISIONS.map((d) => (
                    <button
                      key={d.value}
                      onClick={() => handleRecordDecision(d.value)}
                      disabled={recordingDecision !== null}
                      className={`rounded-xl px-4 py-2 text-sm font-semibold text-white transition disabled:opacity-60 ${d.style}`}
                    >
                      {recordingDecision === d.value ? "Saving..." : d.label}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default Analyze;