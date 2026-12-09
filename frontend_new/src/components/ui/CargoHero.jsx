
import { motion } from "framer-motion";
import { ShieldCheck, ScanSearch, Ship } from "lucide-react";

function CargoHero() {
  return (
    <motion.section
      initial={{ opacity: 0, y: 15 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, ease: "easeOut" }}
      className="relative mb-7 overflow-hidden rounded-2xl border border-cyan-400/20 bg-[#08243e]/85 shadow-xl shadow-blue-950/30 backdrop-blur-md"
    >
      {/* SUBTLE BACKGROUND GLOW */}
      <div className="pointer-events-none absolute -right-20 -top-28 h-64 w-64 rounded-full bg-cyan-400/[0.07] blur-3xl" />
      <div className="pointer-events-none absolute -bottom-32 left-1/3 h-64 w-64 rounded-full bg-blue-500/[0.08] blur-3xl" />

      <div className="relative px-6 py-8 md:px-9 md:py-10">

        <div className="max-w-3xl">

          {/* STATUS LABEL */}
          <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-cyan-300/20 bg-cyan-300/10 px-3 py-1.5">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
            </span>

            <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-cyan-200">
              Intelligent Cargo Security
            </span>
          </div>

          {/* HERO TITLE */}
          <h2 className="text-2xl font-extrabold leading-tight tracking-tight text-white sm:text-3xl lg:text-4xl">
            Secure Every Shipment.
            <br />
            <span className="text-cyan-300">
              Inspect with Confidence.
            </span>
          </h2>

          <p className="mt-4 max-w-2xl text-sm leading-6 text-blue-100/75">
            AI-powered cargo inspection combining X-ray analysis,
            intelligent risk assessment and smart container monitoring
            for safer global trade.
          </p>

          {/* FEATURES */}
          <div className="mt-6 flex flex-wrap gap-3">

            <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-3 py-2">
              <ScanSearch size={16} className="text-cyan-300" />
              <span className="text-xs font-semibold text-blue-100/90">
                AI Inspection
              </span>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-3 py-2">
              <ShieldCheck size={16} className="text-cyan-300" />
              <span className="text-xs font-semibold text-blue-100/90">
                Risk Assessment
              </span>
            </div>

            <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-3 py-2">
              <Ship size={16} className="text-cyan-300" />
              <span className="text-xs font-semibold text-blue-100/90">
                Cargo Security
              </span>
            </div>

          </div>
        </div>
      </div>
    </motion.section>
  );
}

export default CargoHero;
