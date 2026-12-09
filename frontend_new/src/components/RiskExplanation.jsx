import { Info } from "lucide-react";

// Shows why the risk score is what it is: each rule's share of the
// score (Shapley values over the backend risk rules).

function RiskExplanation({ explanation }) {
  if (!explanation) {
    return (
      <p className="text-sm text-slate-400">
        No score explanation was returned for this scan.
      </p>
    );
  }

  const items = explanation.contributions || [];

  return (
    <div>
      <h3 className="mb-2 text-sm font-semibold text-slate-100">
        Why this score
      </h3>

      {items.length === 0 ? (
        <p className="text-sm text-slate-400">
          No risk rule fired, so the score stays at {explanation.base_score ?? 0}.
        </p>
      ) : (
        <ul className="space-y-3">
          {items.map((c) => {
            const pct = Math.min(Math.max(Number(c.percent_of_score) || 0, 0), 100);
            return (
              <li key={c.signal}>
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="text-slate-200">{c.label}</span>
                  <span className="shrink-0 font-semibold tabular-nums text-white">
                    +{Number(c.contribution).toFixed(1)}
                    <span className="ml-1 text-xs font-normal text-slate-400">
                      ({pct.toFixed(0)}%)
                    </span>
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-700">
                  <div
                    className="h-full rounded-full bg-amber-400"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {explanation.note && (
        <p className="mt-3 flex items-start gap-2 text-xs leading-relaxed text-slate-500">
          <Info size={13} className="mt-0.5 shrink-0" />
          {explanation.note}
        </p>
      )}
    </div>
  );
}

export default RiskExplanation;
