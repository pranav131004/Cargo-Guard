
import { Loader2, ShieldCheck } from "lucide-react";

function LoadingSpinner({
  label = "Loading...",
  size = 28,
  className = "",
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`
        flex flex-col items-center justify-center
        gap-3 py-12 text-slate-400
        ${className}
      `}
    >
      <div className="
        flex h-14 w-14 items-center justify-center
        rounded-2xl border border-cyan-500/20
        bg-cyan-500/10
      ">
        <Loader2
          size={size}
          className="animate-spin text-cyan-400"
        />
      </div>

      {label && (
        <div className="flex items-center gap-2">
          <ShieldCheck size={14} className="text-cyan-500" />
          <p className="text-sm font-medium text-slate-300">
            {label}
          </p>
        </div>
      )}
    </div>
  );
}

export default LoadingSpinner;
