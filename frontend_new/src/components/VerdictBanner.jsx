import { ShieldCheck, ShieldAlert, ShieldQuestion } from "lucide-react";

import { VERDICT_META } from "../utils/constants";
import { VerdictBadge, RiskBadge } from "./ui/Badge";

// Final screening verdict from the backend (SAFE / SUSPICIOUS /
// MANUAL_INSPECTION) with its reason and the risk score behind it.

const STYLE = {
  green: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  red: "border-red-500/30 bg-red-500/10 text-red-300",
  amber: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  slate: "border-slate-600 bg-slate-800/60 text-slate-300",
};

const ICON = {
  SAFE: ShieldCheck,
  SUSPICIOUS: ShieldAlert,
  MANUAL_INSPECTION: ShieldQuestion,
};

function VerdictBanner({ verdict, reason, risk }) {
  const key = String(verdict || "").toUpperCase();
  const meta = VERDICT_META[key];
  const tone = meta?.tone || "slate";
  const Icon = ICON[key] || ShieldQuestion;

  return (
    <div
      role="status"
      className={`flex flex-col gap-4 rounded-2xl border p-5 sm:flex-row sm:items-center ${STYLE[tone]}`}
    >
      <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-black/20">
        <Icon size={30} />
      </div>

      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">
          Screening verdict
        </p>

        <div className="mt-1 flex flex-wrap items-center gap-2">
          <VerdictBadge verdict={verdict} />
          {risk && <RiskBadge level={risk.risk_level} />}
        </div>

        <p className="mt-2 text-sm text-slate-200">
          {reason || meta?.text || "The backend did not return a verdict for this scan."}
        </p>
      </div>

      {risk && (
        <div className="shrink-0 text-left sm:text-right">
          <p className="text-xs text-slate-400">Risk score</p>
          <p className="text-3xl font-extrabold text-white tabular-nums">
            {Math.round(Number(risk.risk_score) || 0)}
            <span className="text-sm font-medium text-slate-400"> / 100</span>
          </p>
        </div>
      )}
    </div>
  );
}

export default VerdictBanner;
