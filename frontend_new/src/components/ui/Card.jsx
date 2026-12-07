
import { motion } from "framer-motion";

// =====================================================
// CARGOGUARD - SHARED DARK UI COMPONENTS
// Maritime navy / ocean blue / cyan theme
// =====================================================

// CARD
export function Card({
  children,
  className = "",
  padded = true,
  ...rest
}) {
  return (
    <div
      className={`
        rounded-2xl
        border border-slate-700/70
        bg-[#0c2035]
        text-slate-100
        shadow-lg shadow-black/10
        ${padded ? "p-5 md:p-6" : ""}
        ${className}
      `}
      {...rest}
    >
      {children}
    </div>
  );
}

// SECTION HEADER
export function SectionHeader({
  icon: Icon,
  title,
  subtitle,
  action,
}) {
  return (
    <div className="mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
      <div className="flex items-start gap-3">
        {Icon && (
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-cyan-400/15 bg-cyan-400/10 text-cyan-400">
            <Icon size={20} />
          </div>
        )}

        <div>
          <h2 className="text-lg font-bold text-white">
            {title}
          </h2>

          {subtitle && (
            <p className="mt-0.5 text-sm text-slate-400">
              {subtitle}
            </p>
          )}
        </div>
      </div>

      {action}
    </div>
  );
}

// PAGE HEADER
export function PageHeader({
  title,
  subtitle,
  icon: Icon,
  actions,
}) {
  return (
    <div className="mb-6 flex flex-col justify-between gap-4 md:flex-row md:items-center">
      <div className="flex items-center gap-3">
        {Icon && (
          <div className="hidden h-12 w-12 items-center justify-center rounded-2xl border border-cyan-400/15 bg-cyan-400/10 text-cyan-400 sm:flex">
            <Icon size={24} />
          </div>
        )}

        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white md:text-3xl">
            {title}
          </h1>

          {subtitle && (
            <p className="mt-1 text-sm text-slate-400 md:text-base">
              {subtitle}
            </p>
          )}
        </div>
      </div>

      {actions && (
        <div className="flex flex-wrap items-center gap-2">
          {actions}
        </div>
      )}
    </div>
  );
}

// STAT CARD
const TONES = {
  blue: "border-blue-400/20 bg-blue-400/10 text-blue-400",
  green: "border-emerald-400/20 bg-emerald-400/10 text-emerald-400",
  amber: "border-amber-400/20 bg-amber-400/10 text-amber-400",
  red: "border-red-400/20 bg-red-400/10 text-red-400",
  slate: "border-slate-500/20 bg-slate-500/10 text-slate-300",
};

export function StatCard({
  title,
  value,
  subtitle,
  icon: Icon,
  tone = "blue",
  index = 0,
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.06 }}
      whileHover={{ y: -3 }}
      className="
        rounded-2xl
        border border-slate-700/70
        bg-[#0c2035]
        p-5
        shadow-lg shadow-black/10
        transition-shadow
        hover:border-cyan-400/30
        hover:shadow-cyan-950/20
      "
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-400">
            {title}
          </p>

          <p className="mt-2 text-3xl font-bold text-white">
            {value}
          </p>

          {subtitle && (
            <p className="mt-1 text-xs text-slate-500">
              {subtitle}
            </p>
          )}
        </div>

        {Icon && (
          <div
            className={`
              flex h-11 w-11 shrink-0 items-center justify-center
              rounded-xl border
              ${TONES[tone] || TONES.blue}
            `}
          >
            <Icon size={22} />
          </div>
        )}
      </div>
    </motion.div>
  );
}

// BUTTON
const BTN = {
  primary:
    "bg-blue-600 text-white hover:bg-blue-500 shadow-lg shadow-blue-950/20",

  secondary:
    "border border-slate-600 bg-[#102941] text-slate-200 hover:border-cyan-400/40 hover:bg-[#163650]",

  danger:
    "bg-red-600 text-white hover:bg-red-500",

  ghost:
    "text-slate-300 hover:bg-slate-700/60 hover:text-white",
};

export function Button({
  variant = "primary",
  loading = false,
  icon: Icon,
  children,
  className = "",
  disabled,
  ...rest
}) {
  return (
    <motion.button
      whileTap={{ scale: 0.97 }}
      disabled={disabled || loading}
      className={`
        inline-flex items-center justify-center gap-2
        rounded-xl px-4 py-2.5
        text-sm font-semibold
        transition duration-200
        disabled:cursor-not-allowed
        disabled:opacity-50
        ${BTN[variant] || BTN.primary}
        ${className}
      `}
      {...rest}
    >
      {loading ? (
        <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
      ) : (
        Icon && <Icon size={16} />
      )}

      {children}
    </motion.button>
  );
}

// FORM FIELD
export function Field({
  label,
  required,
  hint,
  error,
  children,
  htmlFor,
}) {
  return (
    <div>
      <label
        htmlFor={htmlFor}
        className="mb-1.5 block text-sm font-medium text-slate-200"
      >
        {label}

        {required && (
          <span className="ml-1 text-red-400">
            *
          </span>
        )}
      </label>

      {children}

      {hint && !error && (
        <p className="mt-1 text-xs text-slate-400">
          {hint}
        </p>
      )}

      {error && (
        <p className="mt-1 text-xs text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}

// SHARED INPUT STYLE
export const inputClass = `
  w-full rounded-xl
  border border-slate-600
  bg-[#081a2c]
  px-3.5 py-2.5
  text-sm text-white
  outline-none transition
  placeholder:text-slate-500
  focus:border-cyan-400
  focus:ring-4 focus:ring-cyan-400/10
`;
