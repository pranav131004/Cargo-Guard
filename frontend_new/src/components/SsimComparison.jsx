import { GitCompare, AlertTriangle, Info } from "lucide-react";

import { storageUrl } from "../services/api";
import { formatNumber } from "../utils/helpers";

// SSIM comparison of this scan with a reference scan (Ram's module).
// Supporting evidence only: it never changes the risk score or verdict.

function Stat({ label, value }) {
  return (
    <div className="rounded-xl border border-slate-700 bg-[#0c2035] p-3">
      <p className="text-xs text-slate-400">{label}</p>
      <p className="mt-1 text-lg font-bold text-white tabular-nums">{value}</p>
    </div>
  );
}

function SsimComparison({ comparison, note }) {
  if (!comparison) {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-slate-700 bg-[#081a2c] p-4 text-sm text-slate-400">
        <Info size={16} className="mt-0.5 shrink-0" />
        <span>
          No SSIM comparison for this scan. Add a reference X-ray, or scan the
          same shipment again, to compare against an earlier image.
        </span>
      </div>
    );
  }

  if (comparison.status === "skipped") {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-slate-700 bg-[#081a2c] p-4 text-sm text-slate-300">
        <Info size={16} className="mt-0.5 shrink-0 text-slate-400" />
        <span>
          SSIM comparison was skipped{comparison.message ? `: ${comparison.message}` : "."}{" "}
          Add a reference X-ray to compare against an expected image.
        </span>
      </div>
    );
  }

  if (comparison.status !== "success") {
    return (
      <div className="flex items-start gap-2 rounded-xl border border-amber-500/20 bg-amber-500/10 p-4 text-sm text-amber-200">
        <AlertTriangle size={16} className="mt-0.5 shrink-0 text-amber-400" />
        <span>
          SSIM comparison {comparison.status === "skipped" ? "was skipped" : "failed"}
          {comparison.message ? `: ${comparison.message}` : "."}
        </span>
      </div>
    );
  }

  const regions = comparison.difference_regions || [];
  // The highlight image can be missing if storing it failed; the
  // difference map is the next best picture of what changed.
  const highlightUrl = storageUrl(comparison.highlighted_image_path);
  const highlight = highlightUrl || storageUrl(comparison.difference_map_path);
  const imageCaption = highlightUrl
    ? "Changed regions highlighted. Click to open full size."
    : "Difference map (brighter = more change). Click to open full size.";
  const pct = Number(comparison.similarity_percentage);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-sm text-slate-300">
        <GitCompare size={16} className="text-cyan-300" />
        Compared with{" "}
        {comparison.reference_source === "uploaded"
          ? "the uploaded reference X-ray"
          : comparison.reference_source === "baseline_scan"
            ? "this shipment's first baseline scan"
            : "this shipment's earlier scan"}
        {comparison.was_resized ? " (resized to match)" : ""}.
      </div>

      <div className="grid grid-cols-3 gap-3">
        <Stat label="Similarity" value={Number.isFinite(pct) ? `${pct.toFixed(1)}%` : "—"} />
        <Stat label="SSIM score" value={formatNumber(comparison.ssim_score, 4)} />
        <Stat label="Changed regions" value={comparison.changed_region_count ?? regions.length} />
      </div>

      {highlight && (
        <a href={highlight} target="_blank" rel="noreferrer" className="block">
          <img
            src={highlight}
            alt="SSIM comparison image of the current scan"
            className="max-h-72 w-full rounded-xl border border-slate-700 object-contain"
          />
          <span className="mt-1 block text-xs text-slate-500">
            {imageCaption}
          </span>
        </a>
      )}

      {regions.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400">
              <tr>
                <th className="py-1.5 pr-3">#</th>
                <th className="py-1.5 pr-3">Position (px)</th>
                <th className="py-1.5 pr-3">Size (px)</th>
                <th className="py-1.5 pr-3">Mean diff</th>
              </tr>
            </thead>
            <tbody className="text-slate-200">
              {regions.slice(0, 10).map((r, i) => (
                <tr key={i} className="border-t border-slate-800">
                  <td className="py-1.5 pr-3">{i + 1}</td>
                  <td className="py-1.5 pr-3 font-mono">{r.x}, {r.y}</td>
                  <td className="py-1.5 pr-3 font-mono">{r.width} × {r.height}</td>
                  <td className="py-1.5 pr-3 tabular-nums">{formatNumber(r.mean_diff, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {regions.length > 10 && (
            <p className="mt-1 text-xs text-slate-500">
              Showing 10 of {regions.length} regions.
            </p>
          )}
        </div>
      )}

      <p className="text-xs text-slate-500">
        {note || "SSIM is supporting evidence only. It does not change the risk score or verdict."}
      </p>
    </div>
  );
}

export default SsimComparison;
