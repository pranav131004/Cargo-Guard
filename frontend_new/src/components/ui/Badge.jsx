
import { RISK_META, DECISION_META, VERDICT_META } from "../../utils/constants";
import { humanize } from "../../utils/helpers";

// Dark maritime badge colors
const TONE = {
  green:
    "border border-emerald-500/30 bg-emerald-500/10 text-emerald-400",

  amber:
    "border border-amber-500/30 bg-amber-500/10 text-amber-400",

  red:
    "border border-red-500/30 bg-red-500/10 text-red-400",

  blue:
    "border border-blue-500/30 bg-blue-500/10 text-blue-400",

  slate:
    "border border-slate-600 bg-slate-700/40 text-slate-300",
};

// =====================================================
// GENERAL BADGE
// =====================================================

export function Badge({
  tone = "slate",
  children,
  className = "",
}) {
  return (
    <span
      className={`
        inline-flex items-center gap-1
        whitespace-nowrap rounded-full
        border px-2.5 py-1
        text-xs font-bold uppercase tracking-wide
        ${TONE[tone] || TONE.slate}
        ${className}
      `}
    >
      {children}
    </span>
  );
}

// =====================================================
// RISK BADGE
// =====================================================

export function RiskBadge({ level }) {
  const meta = RISK_META[String(level || "").toLowerCase()];

  if (!meta) {
    return (
      <Badge tone="slate">
        {level ? humanize(level) : "Unknown"}
      </Badge>
    );
  }

  return (
    <Badge tone={meta.tone}>
      {meta.label}
    </Badge>
  );
}

// =====================================================
// SCREENING VERDICT BADGE (SAFE / SUSPICIOUS / MANUAL_INSPECTION)
// =====================================================

export function VerdictBadge({ verdict }) {
  const meta = VERDICT_META[String(verdict || "").toUpperCase()];

  return (
    <Badge tone={meta?.tone || "slate"}>
      {meta?.label || (verdict ? humanize(verdict) : "No verdict")}
    </Badge>
  );
}

// =====================================================
// INSPECTION DECISION BADGE
// =====================================================

export function DecisionBadge({ decision }) {
  const meta = DECISION_META[decision];

  if (!meta) {
    return (
      <Badge tone="slate">
        {humanize(decision) || "—"}
      </Badge>
    );
  }

  return (
    <Badge tone={meta.tone}>
      {meta.label}
    </Badge>
  );
}
