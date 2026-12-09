
import {
  ScanSearch,
  ShieldAlert,
  Gauge,
  Clock,
} from "lucide-react";

import { formatDateTime } from "../utils/helpers";

// =====================================================
// INDIVIDUAL METRIC TILE
// =====================================================

function Tile({ icon: Icon, label, value, tone }) {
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

      <p className="mt-3 break-words text-xl font-bold leading-snug text-white">
        {value}
      </p>
    </div>
  );
}

// =====================================================
// ANALYSIS METRICS
// All values are derived from AnalysisResult.
// =====================================================

function AnalysisMetrics({ analysis }) {
  const detections = analysis?.detections ?? [];

  const prohibited = detections.filter(
    (d) => d.is_prohibited
  ).length;

  const avg = detections.length
    ? `${Math.round(
        (detections.reduce(
          (sum, d) => sum + Number(d.confidence),
          0
        ) / detections.length) * 100
      )}%`
    : "—";

  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">

      <Tile
        icon={ScanSearch}
        label="Objects detected"
        value={detections.length}
        tone="text-cyan-400"
      />

      <Tile
        icon={ShieldAlert}
        label="Prohibited items"
        value={prohibited}
        tone={prohibited ? "text-red-400" : "text-emerald-400"}
      />

      <Tile
        icon={Gauge}
        label="Avg. confidence"
        value={avg}
        tone="text-blue-400"
      />

      <Tile
        icon={Clock}
        label={`Scan ${analysis?.scan?.status ?? "Status"}`}
        value={
          analysis?.scan?.uploaded_at
            ? formatDateTime(analysis.scan.uploaded_at)
            : "—"
        }
        tone="text-slate-400"
      />

    </div>
  );
}

export default AnalysisMetrics;
