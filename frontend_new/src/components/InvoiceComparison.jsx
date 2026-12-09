
import {
  FileSearch,
  CheckCircle2,
  AlertTriangle,
  PlugZap,
} from "lucide-react";

import { REQUIRED_BACKEND_APIS } from "../utils/constants";
import {
  formatCurrency,
  formatNumber,
  humanize,
} from "../utils/helpers";

// =====================================================
// INVOICE AND DECLARATION COMPARISON
// Uses only actual backend data.
// OCR integration is not yet available.
// =====================================================

function InvoiceComparison({
  shipment,
  detections = [],
  inconsistencies = [],
  invoiceFileName,
}) {
  const labels = [
    ...new Set(detections.map((d) => humanize(d.item_label))),
  ];

  return (
    <div className="space-y-5">

      {/* DECLARED VS DETECTED */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">

        {/* DECLARED SHIPMENT DETAILS */}
        <div className="rounded-xl border border-slate-700 bg-[#0c2035] p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
            Declared Shipment Details
          </p>

          <dl className="mt-4 space-y-3 text-sm">

            <div className="flex justify-between gap-3">
              <dt className="text-slate-400">Category</dt>
              <dd className="text-right font-medium text-white">
                {shipment?.declared_category || "Not declared"}
              </dd>
            </div>

            <div className="flex justify-between gap-3">
              <dt className="text-slate-400">Contents</dt>
              <dd className="text-right font-medium text-white">
                {shipment?.declared_contents || "Not declared"}
              </dd>
            </div>

            <div className="flex justify-between gap-3">
              <dt className="text-slate-400">Weight</dt>
              <dd className="text-right font-medium text-white">
                {shipment?.declared_weight_kg != null
                  ? `${formatNumber(shipment.declared_weight_kg, 2)} kg`
                  : "Not declared"}
              </dd>
            </div>

            <div className="flex justify-between gap-3">
              <dt className="text-slate-400">Value</dt>
              <dd className="text-right font-medium text-white">
                {shipment?.declared_value != null
                  ? formatCurrency(shipment.declared_value)
                  : "Not declared"}
              </dd>
            </div>

          </dl>
        </div>

        {/* X-RAY DETECTIONS */}
        <div className="rounded-xl border border-slate-700 bg-[#0c2035] p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
            Detected in X-ray
          </p>

          {labels.length === 0 ? (
            <p className="mt-4 text-sm text-slate-400">
              No objects detected.
            </p>
          ) : (
            <div className="mt-4 flex flex-wrap gap-2">
              {detections.map((d) => (
                <span
                  key={d.id}
                  className={`rounded-full border px-3 py-1.5 text-xs font-semibold capitalize ${
                    d.is_prohibited
                      ? "border-red-500/30 bg-red-500/10 text-red-400"
                      : "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
                  }`}
                >
                  {humanize(d.item_label)}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* DECLARATION CHECK */}
      <div>
        <p className="mb-3 text-sm font-semibold text-white">
          Declaration Check
          <span className="ml-2 text-xs font-normal text-slate-400">
            (Risk Engine)
          </span>
        </p>

        {inconsistencies.length === 0 ? (
          <div className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300">
            <CheckCircle2 size={17} className="mt-0.5 shrink-0" />
            <span>
              No inconsistencies were reported between the declaration and the scan.
            </span>
          </div>
        ) : (
          <ul className="space-y-2">
            {inconsistencies.map((t, i) => (
              <li
                key={i}
                className="flex items-start gap-2 rounded-xl border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-200"
              >
                <AlertTriangle
                  size={17}
                  className="mt-0.5 shrink-0 text-amber-400"
                />
                {t}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* OCR INTEGRATION STATUS */}
      <div className="rounded-xl border border-dashed border-slate-600 bg-[#081a2c] p-5">
        <div className="flex items-start gap-3">

          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-cyan-500/20 bg-cyan-500/10 text-cyan-400">
            <FileSearch size={20} />
          </div>

          <div className="min-w-0 flex-1">

            <p className="font-semibold text-white">
              Invoice OCR and Item Comparison
            </p>

            <p className="mt-1 inline-flex items-center gap-1.5 text-xs font-semibold text-amber-400">
              <PlugZap size={14} />
              Awaiting Backend Integration
            </p>

            <p className="mt-3 text-sm leading-relaxed text-slate-400">
              Extracted invoice text, matched items and missing or unexpected
              items will appear here once the OCR and comparison endpoints exist.
              No invoice data is being processed or shown at the moment.

              {invoiceFileName && (
                <>
                  {" "}
                  The file{" "}
                  <strong className="break-all text-slate-200">
                    {invoiceFileName}
                  </strong>{" "}
                  you selected was not uploaded.
                </>
              )}
            </p>

            <p className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-300">
              Backend APIs Required
            </p>

            <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-slate-400">
              {REQUIRED_BACKEND_APIS.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>

          </div>
        </div>
      </div>

    </div>
  );
}

export default InvoiceComparison;
