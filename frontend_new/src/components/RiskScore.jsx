
import { motion } from "framer-motion";
import { RiskBadge } from "./ui/Badge";

const COLORS = {
  low: "#16a36a",
  medium: "#f4a62a",
  high: "#ef4444",
  critical: "#b91c1c",
};

const TRACK_COLOR = "#263b50";

function RiskScore({ level, score }) {
  const value = Math.min(
    Math.max(Number(score) || 0, 0),
    100
  );

  const normalizedLevel = String(level || "").toLowerCase();
  const color = COLORS[normalizedLevel] || "#64748b";

  const r = 52;
  const circ = 2 * Math.PI * r;

  return (
    <div className="
      flex flex-col items-center gap-5
      rounded-2xl border border-slate-700
      bg-[#081a2c]/60 p-5
      sm:flex-row sm:items-center
    ">
      {/* CIRCULAR RISK INDICATOR */}
      <div className="relative h-32 w-32 shrink-0">
        <svg
          viewBox="0 0 120 120"
          className="h-full w-full -rotate-90"
          role="img"
          aria-label={`Risk score ${value} out of 100`}
        >
          {/* BACKGROUND TRACK */}
          <circle
            cx="60"
            cy="60"
            r={r}
            fill="none"
            stroke={TRACK_COLOR}
            strokeWidth="10"
          />

          {/* ANIMATED RISK ARC */}
          <motion.circle
            cx="60"
            cy="60"
            r={r}
            fill="none"
            stroke={color}
            strokeWidth="10"
            strokeLinecap="round"
            strokeDasharray={circ}
            initial={{ strokeDashoffset: circ }}
            animate={{
              strokeDashoffset: circ * (1 - value / 100),
            }}
            transition={{
              duration: 0.9,
              ease: "easeOut",
            }}
          />
        </svg>

        {/* SCORE TEXT */}
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-3xl font-extrabold text-white">
            {value}
          </span>

          <span className="text-[11px] font-medium text-slate-400">
            / 100
          </span>
        </div>
      </div>

      {/* RISK LEVEL */}
      <div className="min-w-0 text-center sm:text-left">
        <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">
          Overall risk level
        </p>

        <div className="mt-2">
          <RiskBadge level={level} />
        </div>

        <p className="mt-3 text-xs leading-relaxed text-slate-400">
          Cargo inspection risk assessment based on the available scan results.
        </p>
      </div>
    </div>
  );
}

export default RiskScore;
