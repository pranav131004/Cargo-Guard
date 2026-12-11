import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Boxes, ChevronDown, PackageOpen, AlertTriangle, Info } from "lucide-react";

import { humanize } from "../utils/helpers";

// =====================================================
// MODEL 2 – GENERAL CARGO DETECTIONS
// Data: AnalysisResult.cargo_detections (CargoModelRunOut).
// These boxes are used for invoice matching only. They never
// change the risk score or the verdict.
// =====================================================

function CargoDetectionResults({ run, detections = [], selectedId, onSelect }) {
  const [expanded, setExpanded] = useState(null);

  if (!run) {
    return (
      <p className="flex items-start gap-2 rounded-xl border border-slate-700 bg-[#081a2c] px-4 py-3 text-sm text-slate-400">
        <Info size={15} className="mt-0.5 shrink-0" />
        Model 2 is switched off on the server, so only prohibited-object
        screening (Model 1) ran for this scan.
      </p>
    );
  }

  if (run.status !== "completed") {
    return (
      <p className="flex items-start gap-2 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-200">
        <AlertTriangle size={15} className="mt-0.5 shrink-0 text-red-400" />
        <span>
          <strong>Model 2 did not finish.</strong>{" "}
          {run.error || "Unknown error."} The scan and the verdict are not
          affected; invoice matching used Model 1 only.
        </span>
      </p>
    );
  }

  if (detections.length === 0) {
    return (
      <div className="flex flex-col items-center rounded-xl border border-slate-700 bg-[#081a2c] px-6 py-8 text-center">
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-slate-700/40 text-slate-400">
          <PackageOpen size={26} />
        </div>
        <p className="mt-3 font-semibold text-white">No general cargo detected</p>
        <p className="mt-1 text-sm text-slate-400">
          {run.model_name} did not find any of the items it knows
          {run.class_names?.length ? ` (${run.class_names.map(humanize).join(", ")})` : ""}.
        </p>
      </div>
    );
  }

  return (
    <ul className="space-y-3">
      {detections.map((d, i) => {
        const pct = Math.round(Number(d.confidence) * 100);
        const open = expanded === d.key;
        const selected = selectedId === d.key;

        return (
          <motion.li
            key={d.key}
            initial={{ opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.07 }}
            className={`overflow-hidden rounded-xl border bg-[#0c2035] transition duration-200 ${
              selected
                ? "border-amber-400/70 ring-2 ring-amber-400/15"
                : "border-slate-700 hover:border-slate-500"
            }`}
          >
            <button
              type="button"
              aria-expanded={open}
              onClick={() => {
                setExpanded(open ? null : d.key);
                onSelect?.(selected ? null : d.key);
              }}
              className="flex w-full items-center gap-3 px-4 py-3 text-left transition hover:bg-white/[0.03]"
            >
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-amber-400/20 bg-amber-400/10 text-amber-300">
                <Boxes size={19} />
              </span>

              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="block truncate text-sm font-semibold capitalize text-white">
                    {humanize(d.item_label)}
                  </span>
                  {d.canonical_name && (
                    <span className="rounded-md border border-amber-400/20 bg-amber-400/10 px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide text-amber-300">
                      {humanize(d.canonical_name)}
                    </span>
                  )}
                </span>

                <span className="mt-2 block h-1.5 overflow-hidden rounded-full bg-slate-700">
                  <motion.span
                    className="block h-full rounded-full bg-amber-400"
                    initial={{ width: 0 }}
                    animate={{ width: `${pct}%` }}
                    transition={{ duration: 0.6, delay: 0.1 + i * 0.07 }}
                  />
                </span>
              </span>

              <span className="shrink-0 text-sm font-bold tabular-nums text-slate-200">
                {pct}%
              </span>

              <ChevronDown
                size={17}
                className={`shrink-0 text-slate-400 transition-transform duration-200 ${
                  open ? "rotate-180 text-amber-300" : ""
                }`}
              />
            </button>

            <AnimatePresence initial={false}>
              {open && (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  className="overflow-hidden"
                >
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-t border-slate-700 bg-[#081a2c]/70 px-4 py-4 text-xs">
                    <div>
                      <dt className="text-slate-500">Cargo category</dt>
                      <dd className="mt-1 font-semibold capitalize text-amber-300">
                        {d.canonical_name ? humanize(d.canonical_name) : "Not mapped to an invoice category"}
                      </dd>
                    </div>

                    <div>
                      <dt className="text-slate-500">Confidence</dt>
                      <dd className="mt-1 font-semibold text-white">
                        {(Number(d.confidence) * 100).toFixed(1)}%
                      </dd>
                    </div>

                    <div className="col-span-2">
                      <dt className="text-slate-500">Bounding box (normalized 0-1)</dt>
                      <dd className="mt-1 break-words font-mono text-amber-200">
                        x {Number(d.bbox_x).toFixed(3)}
                        {" · "}y {Number(d.bbox_y).toFixed(3)}
                        {" · "}w {Number(d.bbox_width).toFixed(3)}
                        {" · "}h {Number(d.bbox_height).toFixed(3)}
                      </dd>
                    </div>

                    <div className="col-span-2 text-slate-500">
                      General cargo item: used to check the invoice, not
                      counted as prohibited.
                    </div>
                  </dl>
                </motion.div>
              )}
            </AnimatePresence>
          </motion.li>
        );
      })}
    </ul>
  );
}

export default CargoDetectionResults;
