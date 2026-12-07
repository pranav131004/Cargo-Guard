
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import { Button } from "./Card";

// =====================================================
// EMPTY STATE
// =====================================================

export function EmptyState({
  icon: Icon = Inbox,
  title,
  description,
  action,
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl px-6 py-12 text-center">

      <div className="
        flex h-14 w-14 items-center justify-center
        rounded-2xl border border-slate-700
        bg-[#102943] text-cyan-400
      ">
        <Icon size={26} />
      </div>

      <p className="mt-4 font-semibold text-white">
        {title}
      </p>

      {description && (
        <p className="mt-1 max-w-md text-sm leading-relaxed text-slate-400">
          {description}
        </p>
      )}

      {action && (
        <div className="mt-4">
          {action}
        </div>
      )}

    </div>
  );
}

// =====================================================
// ERROR STATE
// =====================================================

export function ErrorState({
  title = "Something went wrong",
  message,
  onRetry,
}) {
  return (
    <div
      role="alert"
      className="
        rounded-2xl border border-red-500/30
        bg-red-500/10 p-6
      "
    >
      <div className="flex items-center gap-3 text-red-400">
        <AlertCircle size={22} />

        <h2 className="font-semibold">
          {title}
        </h2>
      </div>

      {message && (
        <p className="mt-2 text-sm leading-relaxed text-red-300/90">
          {message}
        </p>
      )}

      {onRetry && (
        <Button
          variant="danger"
          icon={RefreshCw}
          onClick={onRetry}
          className="mt-4"
        >
          Try again
        </Button>
      )}
    </div>
  );
}

// =====================================================
// INLINE ALERT
// =====================================================

export function InlineAlert({
  tone = "error",
  children,
}) {
  const styles = {
    error:
      "border-red-500/30 bg-red-500/10 text-red-300",

    warning:
      "border-amber-500/30 bg-amber-500/10 text-amber-300",

    info:
      "border-sky-500/30 bg-sky-500/10 text-sky-300",

    success:
      "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  };

  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`
        rounded-xl border px-4 py-3 text-sm leading-relaxed
        ${styles[tone] || styles.error}
      `}
    >
      {children}
    </div>
  );
}

// =====================================================
// SKELETON LOADING ROWS
// =====================================================

export function SkeletonRows({ rows = 4 }) {
  return (
    <div
      className="space-y-3 p-5"
      aria-hidden="true"
    >
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="
            h-10 animate-pulse rounded-lg
            border border-slate-700/50
            bg-slate-700/40
          "
        />
      ))}
    </div>
  );
}
