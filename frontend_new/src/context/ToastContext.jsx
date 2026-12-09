
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { AnimatePresence, motion } from "framer-motion";

import {
  CheckCircle2,
  AlertCircle,
  Info,
  X,
} from "lucide-react";

const ToastContext = createContext(null);

const STYLES = {
  success: {
    icon: CheckCircle2,
    bar: "bg-emerald-400",
    text: "text-emerald-400",
    border: "border-emerald-500/30",
    iconBg: "bg-emerald-500/10",
  },

  error: {
    icon: AlertCircle,
    bar: "bg-red-400",
    text: "text-red-400",
    border: "border-red-500/30",
    iconBg: "bg-red-500/10",
  },

  info: {
    icon: Info,
    bar: "bg-cyan-400",
    text: "text-cyan-400",
    border: "border-cyan-500/30",
    iconBg: "bg-cyan-500/10",
  },
};

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const timers = useRef(new Map());

  const dismiss = useCallback((id) => {
    setToasts((current) =>
      current.filter((toast) => toast.id !== id)
    );

    const timer = timers.current.get(id);

    if (timer) {
      clearTimeout(timer);
      timers.current.delete(id);
    }
  }, []);

  const push = useCallback(
    (type, message, title) => {
      const id = `${Date.now()}-${Math.random()
        .toString(36)
        .slice(2, 7)}`;

      setToasts((current) => [
        ...current.slice(-3),
        { id, type, message, title },
      ]);

      timers.current.set(
        id,
        setTimeout(
          () => dismiss(id),
          type === "error" ? 7000 : 4500
        )
      );
    },
    [dismiss]
  );

  // Clear timers when provider unmounts.
  useEffect(() => {
    const map = timers.current;

    return () => {
      map.forEach((timer) => clearTimeout(timer));
      map.clear();
    };
  }, []);

  const api = useMemo(
    () => ({
      success: (message, title) =>
        push("success", message, title),

      error: (message, title) =>
        push("error", message, title),

      info: (message, title) =>
        push("info", message, title),
    }),
    [push]
  );

  return (
    <ToastContext.Provider value={api}>
      {children}

      <div
        className="
          pointer-events-none fixed right-4 top-4 z-[100]
          flex w-[calc(100%-2rem)] max-w-sm flex-col gap-3
        "
        aria-live="polite"
      >
        <AnimatePresence>
          {toasts.map((toast) => {
            const style = STYLES[toast.type] || STYLES.info;
            const Icon = style.icon;

            return (
              <motion.div
                key={toast.id}
                layout
                initial={{ opacity: 0, x: 40, scale: 0.96 }}
                animate={{ opacity: 1, x: 0, scale: 1 }}
                exit={{ opacity: 0, x: 40, scale: 0.96 }}
                transition={{ duration: 0.2 }}
                role={toast.type === "error" ? "alert" : "status"}
                className={`
                  pointer-events-auto flex overflow-hidden
                  rounded-xl border ${style.border}
                  bg-[#0c2035] shadow-xl shadow-black/30
                `}
              >
                {/* Colored status indicator */}
                <div className={`w-1 shrink-0 ${style.bar}`} />

                <div className="flex flex-1 items-start gap-3 p-4">

                  <div className={`
                    flex h-9 w-9 shrink-0 items-center
                    justify-center rounded-lg ${style.iconBg}
                  `}>
                    <Icon size={19} className={style.text} />
                  </div>

                  <div className="min-w-0 flex-1">
                    {toast.title && (
                      <p className="text-sm font-semibold text-white">
                        {toast.title}
                      </p>
                    )}

                    <p className="mt-0.5 break-words text-sm leading-relaxed text-slate-300">
                      {toast.message}
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={() => dismiss(toast.id)}
                    aria-label="Dismiss notification"
                    className="
                      rounded-md p-1 text-slate-500
                      transition hover:bg-slate-700/50
                      hover:text-white
                    "
                  >
                    <X size={16} />
                  </button>

                </div>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export const useToast = () => useContext(ToastContext);
