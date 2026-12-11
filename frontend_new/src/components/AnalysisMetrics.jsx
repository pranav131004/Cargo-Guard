import {
  ScanSearch,
  ShieldAlert,
  Boxes,
  Gauge,
  Cpu,
  FileSearch,
  ShieldCheck,
} from "lucide-react";

import { Badge, RiskBadge, VerdictBadge } from "./ui/Badge";
import { formatDateTime, formatNumber } from "../utils/helpers";
import {
  model1Status,
  model2Status,
  model2Detections,
} from "../utils/detections";

// =====================================================
// INDIVIDUAL METRIC TILE
// =====================================================

function Tile({ icon: Icon, label, value, tone, hint }) {
  return (
    <div className="
      rounded-xl border border-slate-700
      bg-[#0c2035] p-4
      shadow-lg shadow-black/10
      transition duration-200
      hover:border-cyan-400/30
    ">
      <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
        <Icon size={16} className={tone} />
        {label}
      </div>

      <div className="mt-3 break-words text-xl font-bold leading-snug text-white">
        {value}
      </div>

      {hint && (
        <p className="mt-1 text-xs leading-snug text-slate-500" title={hint}>
          <span className="line-clamp-2">{hint}</span>
        </p>
      )}
    </div>
  );
}

function invoiceTile(comparison) {
  if (!comparison || comparison.status === "no_invoice") {
    return { value: "No invoice", hint: "Nothing to compare against the scan." };
  }
  if (comparison.status !== "success") {
    return { value: "Failed", hint: (comparison.notes || []).join(" ") };
  }
  const s = comparison.summary || {};
  const flagged = (s.undeclared || 0) + (s.possible_undeclared || 0);
  return {
    value: `${s.matched ?? 0} matched`,
    hint: `${flagged} undeclared · ${s.needs_verification ?? 0} need verification`,
  };
}

// =====================================================
// UNIFIED INSPECTION SUMMARY
// One row of facts for the whole scan, from both models.
// All values come from AnalysisResult; nothing is estimated.
// Model 2 counts are shown, but only Model 1 feeds the risk
// score and the verdict.
// =====================================================

function AnalysisMetrics({ analysis }) {
  const model1 = analysis?.detections ?? [];
  const model2 = model2Detections(analysis);

  const prohibited = model1.filter((d) => d.is_prohibited).length;
  const total = model1.length + model2.length;

  const m1 = model1Status(analysis);
  const m2 = model2Status(analysis);
  const invoice = invoiceTile(analysis?.invoice_comparison);
  const risk = analysis?.risk_assessment;

  return (
    <section aria-label="Unified inspection summary" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-cyan-400">
          Unified inspection summary
        </h2>
        <p className="text-xs text-slate-500">
          {analysis?.scan?.uploaded_at
            ? `Scan ${analysis.scan.status ?? ""} · ${formatDateTime(analysis.scan.uploaded_at)} · `
            : ""}
          AI-generated evidence. Risk and verdict use Model 1 only.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile
          icon={ScanSearch}
          label="Total objects detected"
          value={total}
          tone="text-cyan-400"
          hint={`${model1.length} by Model 1 · ${model2.length} by Model 2`}
        />

        <Tile
          icon={ShieldAlert}
          label="Prohibited objects (Model 1)"
          value={prohibited}
          tone={prohibited ? "text-red-400" : "text-emerald-400"}
        />

        <Tile
          icon={Boxes}
          label="General cargo (Model 2)"
          value={model2.length}
          tone="text-amber-400"
        />

        <Tile
          icon={Gauge}
          label="Risk assessment"
          value={
            risk ? (
              <span className="flex flex-wrap items-center gap-2">
                <span>
                  {formatNumber(risk.risk_score, 1)}
                  <span className="text-sm font-medium text-slate-400"> / 100</span>
                </span>
                <RiskBadge level={risk.risk_level} />
              </span>
            ) : (
              "—"
            )
          }
          tone="text-blue-400"
        />

        <Tile
          icon={Cpu}
          label="Model 1 status"
          value={<Badge tone={m1.tone}>{m1.label}</Badge>}
          tone="text-cyan-400"
          hint={m1.detail}
        />

        <Tile
          icon={Cpu}
          label="Model 2 status"
          value={<Badge tone={m2.tone}>{m2.label}</Badge>}
          tone="text-amber-400"
          hint={m2.detail}
        />

        <Tile
          icon={FileSearch}
          label="Invoice comparison"
          value={invoice.value}
          tone="text-cyan-400"
          hint={invoice.hint}
        />

        <Tile
          icon={ShieldCheck}
          label="Final verdict"
          value={
            analysis?.verdict ? <VerdictBadge verdict={analysis.verdict} /> : "—"
          }
          tone="text-emerald-400"
        />
      </div>
    </section>
  );
}

export default AnalysisMetrics;
