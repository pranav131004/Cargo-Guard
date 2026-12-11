import {
  FileSearch,
  CheckCircle2,
  AlertTriangle,
  Info,
  ScanSearch,
} from "lucide-react";

import { Badge } from "./ui/Badge";
import {
  MATCH_STATUS_META,
  INVOICE_VALIDATION_META,
} from "../utils/constants";
import { formatCurrency, formatNumber, humanize } from "../utils/helpers";
import { SOURCE_LABEL } from "../utils/detections";

// =====================================================
// INVOICE EXTRACTION + INVOICE vs X-RAY COMPARISON
// All data comes from the backend:
//   invoiceUpload  = POST /shipments/{id}/invoice/upload response
//   comparison     = AnalysisResult.invoice_comparison
// Invoice results are information for the officer only; they never
// change the risk score or verdict.
// =====================================================

const BOX = "rounded-xl border border-slate-700 bg-[#0c2035] p-4";
const HEADING = "text-xs font-semibold uppercase tracking-wider text-cyan-400";

function StatusBadge({ status }) {
  const meta = MATCH_STATUS_META[status];
  return <Badge tone={meta?.tone || "slate"}>{meta?.label || humanize(status)}</Badge>;
}

function Declared({ shipment }) {
  const rows = [
    ["Category", shipment?.declared_category || "Not declared"],
    ["Contents", shipment?.declared_contents || "Not declared"],
    ["Weight", shipment?.declared_weight_kg != null ? `${formatNumber(shipment.declared_weight_kg, 2)} kg` : "Not declared"],
    ["Value", shipment?.declared_value != null ? formatCurrency(shipment.declared_value) : "Not declared"],
  ];
  return (
    <div className={BOX}>
      <p className={HEADING}>Declared shipment details</p>
      <dl className="mt-3 space-y-2 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-3">
            <dt className="text-slate-400">{k}</dt>
            <dd className="text-right font-medium text-white">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Extraction({ invoiceUpload, invoiceError, invoiceFileName }) {
  if (invoiceError) {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-200">
        <AlertTriangle size={16} className="mt-0.5 shrink-0 text-red-400" />
        <span>
          <strong>Invoice could not be read{invoiceFileName ? ` (${invoiceFileName})` : ""}.</strong>{" "}
          {invoiceError} The comparison below uses the invoice already saved
          for this shipment, if there is one.
        </span>
      </div>
    );
  }

  if (!invoiceUpload) {
    return (
      <p className="flex items-start gap-2 text-sm text-slate-400">
        <Info size={15} className="mt-0.5 shrink-0" />
        No invoice was uploaded in this session.
      </p>
    );
  }

  const ex = invoiceUpload.extraction || {};
  const data = ex.invoice_data || {};
  const validation = ex.validation || {};
  const vMeta = INVOICE_VALIDATION_META[validation.overall_status];
  const items = data.items?.length ? data.items : invoiceUpload.invoice?.items || [];
  const warnings = [
    ...(invoiceUpload.item_warnings || []),
    ...(ex.ocr_warnings || []),
    ...(validation.warnings || []),
  ];

  return (
    <div className={BOX}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className={HEADING}>Invoice extraction (OCR + Gemini)</p>
        {validation.overall_status && (
          <Badge tone={vMeta?.tone || "slate"}>{vMeta?.label || humanize(validation.overall_status)}</Badge>
        )}
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        <div><dt className="text-xs text-slate-400">Invoice no.</dt><dd className="text-white">{data.invoice_number || "—"}</dd></div>
        <div><dt className="text-xs text-slate-400">Date</dt><dd className="text-white">{data.invoice_date || "—"}</dd></div>
        <div><dt className="text-xs text-slate-400">Vendor</dt><dd className="text-white">{data.vendor_name || "—"}</dd></div>
        <div><dt className="text-xs text-slate-400">Total</dt><dd className="text-white">{data.total != null ? `${formatCurrency(data.total)} ${data.currency || ""}` : "—"}</dd></div>
      </dl>

      {validation.summary && (
        <p className="mt-3 text-xs text-slate-400">
          {validation.summary.passed_checks ?? 0} of {validation.summary.total_checks ?? 0} arithmetic checks passed
          {validation.summary.mismatches ? `, ${validation.summary.mismatches} mismatches` : ""}.
        </p>
      )}

      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="text-slate-400">
            <tr>
              <th className="py-1.5 pr-3">Item</th>
              <th className="py-1.5 pr-3">Qty</th>
              <th className="py-1.5 pr-3">Amount</th>
            </tr>
          </thead>
          <tbody className="text-slate-200">
            {items.length === 0 && (
              <tr><td colSpan={3} className="py-2 text-slate-400">No items were extracted.</td></tr>
            )}
            {items.map((it, i) => (
              <tr key={i} className="border-t border-slate-800">
                <td className="py-1.5 pr-3">
                  {it.item_name || it.name || it.description || "—"}
                  {it.description && it.item_name && (
                    <span className="block text-slate-500">{it.description}</span>
                  )}
                </td>
                <td className="py-1.5 pr-3 tabular-nums">
                  {it.quantity != null ? formatNumber(it.quantity, 2) : "—"} {it.unit || ""}
                </td>
                <td className="py-1.5 pr-3 tabular-nums">
                  {it.amount != null ? formatCurrency(it.amount) : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {warnings.length > 0 && (
        <details className="mt-3 text-xs text-amber-200">
          <summary className="cursor-pointer text-amber-300">
            {warnings.length} extraction warning{warnings.length === 1 ? "" : "s"}
          </summary>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {warnings.map((w, i) => (
              <li key={i}>{typeof w === "string" ? w : w.message || JSON.stringify(w)}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

export function Matching({ comparison }) {
  if (!comparison || comparison.status === "no_invoice") {
    return (
      <p className="flex items-start gap-2 text-sm text-slate-400">
        <Info size={15} className="mt-0.5 shrink-0" />
        No invoice is saved for this shipment, so there is nothing to match against the scan.
      </p>
    );
  }

  if (comparison.status !== "success") {
    return (
      <p className="flex items-start gap-2 text-sm text-amber-200">
        <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-400" />
        Invoice comparison failed. {(comparison.notes || []).join(" ")}
      </p>
    );
  }

  const lines = comparison.lines || [];
  const undeclared = comparison.undeclared || [];
  const discrepancies = comparison.discrepancies || [];
  const low = comparison.low_confidence || [];
  const sources = comparison.detection_sources || [];

  return (
    <div className="space-y-4">
      {comparison.summary?.text && (
        <p className="text-sm font-medium text-slate-200">{comparison.summary.text}</p>
      )}

      {sources.length > 0 && (
        <p className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
          Detections used:
          {sources.map((s) => (
            <Badge key={s} tone={s === "CARGO_MODEL" ? "amber" : "blue"}>
              {SOURCE_LABEL[s] || humanize(s)}
            </Badge>
          ))}
        </p>
      )}

      {undeclared.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold text-red-300">Seen in the X-ray but not on the invoice</p>
          <ul className="space-y-2">
            {undeclared.map((u, i) => (
              <li key={i} className="rounded-xl border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-white">{humanize(u.detected?.name)}</span>
                  <StatusBadge status={u.status} />
                  {u.detected?.confidence != null && (
                    <span className="text-xs text-slate-300">{Math.round(u.detected.confidence * 100)}% confidence</span>
                  )}
                </div>
                <p className="mt-1 text-xs text-red-100/80">{u.reason}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <p className="mb-2 text-sm font-semibold text-white">Invoice lines</p>
        {lines.length === 0 ? (
          <p className="text-sm text-slate-400">The invoice has no lines.</p>
        ) : (
          <ul className="space-y-2">
            {lines.map((l, i) => (
              <li key={i} className="rounded-xl border border-slate-700 bg-[#081a2c] px-3 py-2 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-white">
                    {l.item}
                    {l.quantity != null && <span className="ml-1 text-xs text-slate-400">× {formatNumber(l.quantity, 2)}</span>}
                  </span>
                  <StatusBadge status={l.status} />
                </div>
                <p className="mt-1 text-xs text-slate-400">{l.reason}</p>
              </li>
            ))}
          </ul>
        )}
      </div>

      {discrepancies.length > 0 && (
        <div>
          <p className="mb-2 text-sm font-semibold text-amber-300">Quantity / weight differences</p>
          <ul className="space-y-1 text-sm text-amber-200">
            {discrepancies.map((d, i) => (
              <li key={i} className="flex items-start gap-2">
                <AlertTriangle size={14} className="mt-0.5 shrink-0 text-amber-400" />
                {d.message}
              </li>
            ))}
          </ul>
        </div>
      )}

      {low.length > 0 && (
        <p className="text-xs text-slate-400">
          Low-confidence detections not used for matching:{" "}
          {low.map((d) => `${humanize(d.name)} (${Math.round((d.confidence || 0) * 100)}%)`).join(", ")}.
        </p>
      )}

      {(comparison.notes || []).length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-xs text-slate-500">
          {comparison.notes.map((n, i) => <li key={i}>{n}</li>)}
        </ul>
      )}
    </div>
  );
}

function InvoiceComparison({
  shipment,
  invoiceUpload,
  invoiceError,
  invoiceFileName,
  comparison,
  inconsistencies = [],
}) {
  return (
    <div className="space-y-5">
      <Extraction
        invoiceUpload={invoiceUpload}
        invoiceError={invoiceError}
        invoiceFileName={invoiceFileName}
      />

      <div>
        <p className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <ScanSearch size={16} className="text-cyan-300" />
          Invoice vs X-ray
        </p>
        <Matching comparison={comparison} />
      </div>

      <Declared shipment={shipment} />

      <div>
        <p className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
          <FileSearch size={16} className="text-cyan-300" />
          Declaration check
          <span className="text-xs font-normal text-slate-400">(risk engine)</span>
        </p>

        {inconsistencies.length === 0 ? (
          <div className="flex items-start gap-2 rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300">
            <CheckCircle2 size={17} className="mt-0.5 shrink-0" />
            No inconsistencies between the declaration and the scan.
          </div>
        ) : (
          <ul className="space-y-2">
            {inconsistencies.map((t, i) => (
              <li key={i} className="flex items-start gap-2 rounded-xl border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
                <AlertTriangle size={17} className="mt-0.5 shrink-0 text-amber-400" />
                {t}
              </li>
            ))}
          </ul>
        )}
      </div>

      <p className="text-xs text-slate-500">
        Invoice results are information for the officer. They do not change the risk score or verdict.
      </p>
    </div>
  );
}

export default InvoiceComparison;
