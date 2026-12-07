
import { useEffect, useId } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { X } from "lucide-react";

function Modal({
  open,
  onClose,
  title,
  subtitle,
  children,
  footer,
  size = "max-w-lg",
}) {
  const titleId = useId();

  useEffect(() => {
    if (!open) return undefined;

    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };

    document.addEventListener("keydown", onKey);

    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-4">

          {/* BACKDROP */}
          <motion.div
            className="absolute inset-0 bg-[#020b16]/80 backdrop-blur-sm"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />

          {/* MODAL PANEL */}
          <motion.div
            role="dialog"
            aria-modal="true"
            aria-labelledby={titleId}
            className={`
              relative flex max-h-[92vh] w-full flex-col
              overflow-hidden rounded-t-2xl
              border border-slate-700
              bg-[#0c2035] shadow-2xl shadow-black/40
              sm:rounded-2xl
              ${size}
            `}
            initial={{ opacity: 0, y: 30, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 30, scale: 0.98 }}
            transition={{ duration: 0.2 }}
          >

            {/* HEADER */}
            <div className="flex items-start justify-between gap-4 border-b border-slate-700 bg-[#102943] px-6 py-4">

              <div className="min-w-0">
                <h2
                  id={titleId}
                  className="text-lg font-bold text-white"
                >
                  {title}
                </h2>

                {subtitle && (
                  <p className="mt-1 text-sm text-slate-400">
                    {subtitle}
                  </p>
                )}
              </div>

              <button
                type="button"
                onClick={onClose}
                aria-label="Close dialog"
                className="
                  shrink-0 rounded-lg border border-slate-700
                  bg-slate-800/60 p-2 text-slate-400
                  transition hover:border-cyan-500/30
                  hover:bg-cyan-500/10 hover:text-cyan-300
                "
              >
                <X size={18} />
              </button>
            </div>

            {/* BODY */}
            <div className="overflow-y-auto px-6 py-5 text-slate-200">
              {children}
            </div>

            {/* FOOTER */}
            {footer && (
              <div className="border-t border-slate-700 bg-[#081a2c] px-6 py-4">
                {footer}
              </div>
            )}

          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

export default Modal;
