
import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  ShieldAlert,
  ShieldCheck,
  ChevronDown,
  PackageOpen,
} from "lucide-react";

import { humanize } from "../utils/helpers";

function DetectionResults({
  detections = [],
  selectedId,
  onSelect,
  emptyText = "The detector did not flag any items in this scan.",
}) {
  const [expanded, setExpanded] = useState(null);

  if (detections.length === 0) {
    return (
      <div className="
        flex flex-col items-center
        rounded-xl border border-slate-700
        bg-[#081a2c]
        px-6 py-10 text-center
      ">
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-slate-700/40 text-slate-400">
          <PackageOpen size={26} />
        </div>

        <p className="mt-3 font-semibold text-white">
          No objects detected
        </p>

        <p className="mt-1 text-sm text-slate-400">
          {emptyText}
        </p>
      </div>
    );
  }

  return (
    <ul className="space-y-3">
      {detections.map((d, i) => {
        const pct = Math.round(Number(d.confidence) * 100);
        const open = expanded === d.id;
        const selected = selectedId === d.id;
        const prohibited = Boolean(d.is_prohibited);

        return (
          <motion.li
            key={d.id}
            initial={{ opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.07 }}
            className={`
              overflow-hidden rounded-xl border
              transition duration-200
              ${
                selected
                  ? "border-cyan-400/70 ring-2 ring-cyan-400/15"
                  : "border-slate-700 hover:border-slate-500"
              }
              ${
                prohibited
                  ? "bg-red-950/20"
                  : "bg-[#0c2035]"
              }
            `}
          >
            {/* DETECTION SUMMARY */}
            <button
              type="button"
              aria-expanded={open}
              onClick={() => {
                setExpanded(open ? null : d.id);
                onSelect?.(selected ? null : d.id);
              }}
              className="
                flex w-full items-center gap-3
                px-4 py-3 text-left
                transition hover:bg-white/[0.03]
              "
            >
              {/* STATUS ICON */}
              <span
                className={`
                  flex h-10 w-10 shrink-0
                  items-center justify-center rounded-xl
                  ${
                    prohibited
                      ? "border border-red-400/20 bg-red-400/10 text-red-400"
                      : "border border-emerald-400/20 bg-emerald-400/10 text-emerald-400"
                  }
                `}
              >
                {prohibited ? (
                  <ShieldAlert size={19} />
                ) : (
                  <ShieldCheck size={19} />
                )}
              </span>

              {/* ITEM LABEL AND CONFIDENCE BAR */}
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="block truncate text-sm font-semibold capitalize text-white">
                    {humanize(d.item_label)}
                  </span>

                  {prohibited && (
                    <span className="rounded-md border border-red-400/20 bg-red-400/10 px-2 py-0.5 text-[9px] font-bold uppercase tracking-wide text-red-400">
                      Prohibited
                    </span>
                  )}
                </span>

                <span className="mt-2 block h-1.5 overflow-hidden rounded-full bg-slate-700">
                  <motion.span
                    className={`
                      block h-full rounded-full
                      ${prohibited ? "bg-red-500" : "bg-cyan-400"}
                    `}
                    initial={{ width: 0 }}
                    animate={{ width: `${pct}%` }}
                    transition={{
                      duration: 0.6,
                      delay: 0.1 + i * 0.07,
                    }}
                  />
                </span>
              </span>

              {/* CONFIDENCE */}
              <span className="shrink-0 text-sm font-bold tabular-nums text-slate-200">
                {pct}%
              </span>

              <ChevronDown
                size={17}
                className={`
                  shrink-0 text-slate-400
                  transition-transform duration-200
                  ${open ? "rotate-180 text-cyan-400" : ""}
                `}
              />
            </button>

            {/* EXPANDED DETAILS */}
            <AnimatePresence initial={false}>
              {open && (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  className="overflow-hidden"
                >
                  <dl className="
                    grid grid-cols-2 gap-x-4 gap-y-3
                    border-t border-slate-700
                    bg-[#081a2c]/70
                    px-4 py-4 text-xs
                  ">
                    <div>
                      <dt className="text-slate-500">
                        Prohibited item
                      </dt>

                      <dd className={`
                        mt-1 font-semibold
                        ${prohibited ? "text-red-400" : "text-emerald-400"}
                      `}>
                        {prohibited ? "Yes" : "No"}
                      </dd>
                    </div>

                    <div>
                      <dt className="text-slate-500">
                        Confidence
                      </dt>

                      <dd className="mt-1 font-semibold text-white">
                        {(Number(d.confidence) * 100).toFixed(1)}%
                      </dd>
                    </div>

                    <div className="col-span-2">
                      <dt className="text-slate-500">
                        Bounding box (normalized 0-1)
                      </dt>

                      <dd className="mt-1 break-words font-mono text-cyan-300">
                        x {Number(d.bbox_x).toFixed(3)}
                        {" · "}
                        y {Number(d.bbox_y).toFixed(3)}
                        {" · "}
                        w {Number(d.bbox_width).toFixed(3)}
                        {" · "}
                        h {Number(d.bbox_height).toFixed(3)}
                      </dd>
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

export default DetectionResults;
