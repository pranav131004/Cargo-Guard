
import CargoHero from "../components/ui/CargoHero";
import { useEffect, useRef, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import {
  Package,
  ShieldCheck,
  AlertTriangle,
  ShieldAlert,
  Upload,
  ArrowRight,
  Users,
  Image as ImageIcon,
  FileText,
  CheckCircle2,
  Clock,
  Activity,
  Ship,
  Anchor,
} from "lucide-react";

import { getDashboardSummary, getHistory } from "../services/api";

// =====================================================
// DASHBOARD
// =====================================================

function Dashboard() {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const [inspections, setInspections] = useState([]);
  const [inspectionsError, setInspectionsError] = useState(null);
  const [inspectionsLoading, setInspectionsLoading] = useState(true);

  const navigate = useNavigate();

  // Upload state
  const [xrayFile, setXrayFile] = useState(null);
  const [invoiceFile, setInvoiceFile] = useState(null);
  const [refXrayFile, setRefXrayFile] = useState(null);

  const xrayInputRef = useRef(null);
  const invoiceInputRef = useRef(null);
  const refXrayInputRef = useRef(null);

  // Fetch real backend data
  useEffect(() => {
    getDashboardSummary()
      .then(setSummary)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));

    getHistory()
      .then((data) => {
        const list = Array.isArray(data)
          ? data
          : data?.items ?? data?.results ?? data?.history ?? [];

        setInspections(list.slice(0, 3).map(normalizeInspection));
      })
      .catch((err) => setInspectionsError(err.message))
      .finally(() => setInspectionsLoading(false));
  }, []);

  // Send selected files to Analyze page.
  const handleGoToAnalysis = () => {
    if (!xrayFile || !invoiceFile) return;

    navigate("/analyze", {
      state: {
        xrayFile,
        invoiceFile,
        refXrayFile,
      },
    });
  };

  // Statistics from backend
  const stats = summary
    ? [
        {
          title: "Total Shipments",
          value: summary.total_shipments ?? 0,
          subtitle: "All registered shipments",
          icon: Package,
          color: "text-blue-300",
          iconBg: "bg-blue-500/15",
        },
        {
          title: "Low Risk",
          value: summary.risk_breakdown?.low ?? 0,
          subtitle: "Low-risk shipments",
          icon: ShieldCheck,
          color: "text-emerald-300",
          iconBg: "bg-emerald-500/15",
        },
        {
          title: "Pending Review",
          value: summary.pending_review_count ?? 0,
          subtitle: "Awaiting officer review",
          icon: AlertTriangle,
          color: "text-amber-300",
          iconBg: "bg-amber-500/15",
        },
        {
          title: "High Risk",
          value: summary.high_risk_count ?? 0,
          subtitle: "High / Critical risk",
          icon: ShieldAlert,
          color: "text-rose-300",
          iconBg: "bg-rose-500/15",
        },
      ]
    : [];

  const riskTiers = summary
    ? [
        {
          color: "green",
          label: "LOW RISK",
          sub: "Cleared / low-risk shipments",
          count: summary.risk_breakdown?.low ?? 0,
        },
        {
          color: "yellow",
          label: "MEDIUM RISK",
          sub: "Requires officer review",
          count: summary.risk_breakdown?.medium ?? 0,
        },
        {
          color: "red",
          label: "HIGH / CRITICAL",
          sub: "Inspection recommended",
          count:
            (summary.risk_breakdown?.high ?? 0) +
            (summary.risk_breakdown?.critical ?? 0),
        },
      ]
    : [];

  return (
    <div className="mx-auto max-w-[1600px] space-y-6">

      {/* PAGE HEADER */}

{/* PAGE HEADER */}
<div className="flex flex-col justify-between gap-5 md:flex-row md:items-center">

  <div>
    <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-cyan-300">
      <Anchor size={15} />
      Port Security & Cargo Intelligence
    </div>

    <h1 className="text-2xl font-bold tracking-tight text-white md:text-3xl">
      Customs Officer Dashboard
    </h1>

    <p className="mt-2 text-sm text-blue-100/65 md:text-base">
      AI-assisted X-ray inspection and cargo risk assessment
    </p>
  </div>

  {/* SMALL CARGO SCANNING ANIMATION */}
  <div className="hidden flex-1 items-center justify-center lg:flex">
    <div className="flex items-center gap-3 rounded-xl border border-cyan-400/15 bg-[#08243e]/65 px-5 py-3 backdrop-blur-md">

      <div className="relative flex h-9 w-9 items-center justify-center rounded-full border border-cyan-400/30">
        <span className="absolute h-6 w-6 animate-ping rounded-full border border-cyan-300/40" />
        <span className="h-2 w-2 rounded-full bg-cyan-300 shadow-[0_0_12px_rgba(34,211,238,0.9)]" />
      </div>

      <div>
        <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-cyan-300">
          Cargo Monitoring
        </p>
        <p className="mt-1 text-xs text-blue-100/60">
          Intelligent security system
        </p>
      </div>

      <div className="ml-2 flex h-7 items-end gap-1">
        <span className="h-2 w-1 rounded-full bg-cyan-400/70 animate-pulse" />
        <span className="h-4 w-1 rounded-full bg-cyan-400/70 animate-pulse [animation-delay:150ms]" />
        <span className="h-6 w-1 rounded-full bg-cyan-400/70 animate-pulse [animation-delay:300ms]" />
        <span className="h-3 w-1 rounded-full bg-cyan-400/70 animate-pulse [animation-delay:450ms]" />
      </div>

    </div>
  </div>

  <Link
    to="/analyze"
    className="inline-flex items-center justify-center gap-2 self-start rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-950/30 transition hover:bg-blue-500"
  >
    <Activity size={17} />
    Open Analysis
    <ArrowRight size={16} />
  </Link>

</div>


      {/* CARGO HERO */}
      <CargoHero />

      {/* LOADING AND ERROR */}
      {loading && (
        <p className="text-sm text-blue-200/60">
          Loading dashboard statistics...
        </p>
      )}

      {error && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          Couldn't load dashboard data: {error}
        </div>
      )}

      {/* MAIN DASHBOARD */}
      {summary && (
        <>
          {/* STAT CARDS */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {stats.map((stat) => {
              const Icon = stat.icon;

              return (
                <div
                  key={stat.title}
                  className="cg-panel rounded-2xl p-5 transition duration-200 hover:-translate-y-1 hover:border-cyan-400/40"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <p className="text-sm font-medium text-blue-100/60">
                        {stat.title}
                      </p>

                      <p className="mt-3 text-3xl font-bold text-white">
                        {stat.value}
                      </p>

                      <p className="mt-2 text-xs text-blue-100/45">
                        {stat.subtitle}
                      </p>
                    </div>

                    <div
                      className={`flex h-12 w-12 items-center justify-center rounded-xl ${stat.iconBg} ${stat.color}`}
                    >
                      <Icon size={23} />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* MAIN CONTENT */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">

            {/* START NEW INSPECTION */}
            <section className="cg-panel rounded-2xl p-5 md:p-6 xl:col-span-2">

              <div className="flex items-start gap-3">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-500/15 text-cyan-300">
                  <Upload size={23} />
                </div>

                <div>
                  <h2 className="text-xl font-bold text-white">
                    Start New Inspection
                  </h2>

                  <p className="mt-1 text-sm text-blue-100/55">
                    Upload cargo X-ray and supporting documents for inspection.
                  </p>
                </div>
              </div>

              {/* THREE UPLOAD BOXES */}
              <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3">

                <UploadBox
                  label="X-Ray Image"
                  requiredLabel="Required"
                  Icon={ImageIcon}
                  file={xrayFile}
                  inputRef={xrayInputRef}
                  accept="image/*"
                  onChange={setXrayFile}
                  buttonLabel="Upload X-ray"
                  required
                />

                <UploadBox
                  label="Invoice / Declaration"
                  requiredLabel="Required"
                  Icon={FileText}
                  file={invoiceFile}
                  inputRef={invoiceInputRef}
                  accept=".pdf,.doc,.docx,image/*"
                  onChange={setInvoiceFile}
                  buttonLabel="Upload Invoice"
                  required
                />

                <UploadBox
                  label="Reference X-Ray"
                  requiredLabel="Optional"
                  requiredMuted
                  Icon={ImageIcon}
                  file={refXrayFile}
                  inputRef={refXrayInputRef}
                  accept="image/*"
                  onChange={setRefXrayFile}
                  buttonLabel="Upload Reference"
                />

              </div>

              <div className="mt-5 flex flex-col justify-between gap-3 border-t border-cyan-900/30 pt-5 sm:flex-row sm:items-center">
                <p className="text-xs text-blue-100/45">
                  X-ray image and invoice are mandatory. Reference X-ray is optional.
                </p>

                <button
                  onClick={handleGoToAnalysis}
                  disabled={!xrayFile || !invoiceFile}
                  className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-950/30 transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Go to Analysis
                  <ArrowRight size={17} />
                </button>
              </div>
            </section>

            {/* RISK SUMMARY */}
            <section className="cg-panel rounded-2xl p-5 md:p-6">

              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-500/15 text-amber-300">
                  <AlertTriangle size={21} />
                </div>

                <div>
                  <h2 className="text-lg font-bold text-white">
                    Risk Summary
                  </h2>
                  <p className="text-xs text-blue-100/45">
                    Shipment risk distribution
                  </p>
                </div>
              </div>

              <div className="mt-6 space-y-3">
                {riskTiers.map((tier) => (
                  <RiskRow key={tier.label} {...tier} />
                ))}
              </div>

            </section>
          </div>

          {/* RECENT INSPECTIONS */}
          <section className="cg-panel overflow-hidden rounded-2xl">

            <div className="flex flex-col justify-between gap-4 border-b border-cyan-900/30 p-5 md:flex-row md:items-center md:p-6">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-500/15 text-cyan-300">
                  <Clock size={22} />
                </div>

                <div>
                  <h2 className="text-xl font-bold text-white">
                    Recent Inspections
                  </h2>

                  <p className="mt-1 text-sm text-blue-100/45">
                    Latest customs inspection activity
                  </p>
                </div>
              </div>

              <Link
                to="/history"
                className="inline-flex items-center gap-2 self-start rounded-xl border border-cyan-800/40 px-4 py-2 text-sm font-semibold text-cyan-200 transition hover:bg-cyan-400/10"
              >
                View All
                <ArrowRight size={16} />
              </Link>
            </div>

            <div className="overflow-x-auto p-5 md:p-6">

              {inspectionsLoading && (
                <p className="py-4 text-sm text-blue-100/50">
                  Loading recent inspections...
                </p>
              )}

              {inspectionsError && (
                <p className="py-4 text-sm text-rose-300">
                  Couldn't load recent inspections: {inspectionsError}
                </p>
              )}

              {!inspectionsLoading &&
                !inspectionsError &&
                inspections.length === 0 && (
                  <div className="py-8 text-center">
                    <Ship
                      size={34}
                      className="mx-auto mb-3 text-blue-300/40"
                    />
                    <p className="text-sm font-medium text-blue-100/70">
                      No inspections yet
                    </p>
                    <p className="mt-1 text-xs text-blue-100/40">
                      New inspection activity will appear here.
                    </p>
                  </div>
                )}

              {!inspectionsLoading &&
                !inspectionsError &&
                inspections.length > 0 && (
                  <table className="w-full min-w-[680px] text-left text-sm">
                    <thead>
                      <tr className="border-b border-cyan-900/40 text-xs uppercase tracking-wider text-blue-200/50">
                        <th className="pb-4 pr-4">ID</th>
                        <th className="pb-4 pr-4">Shipment</th>
                        <th className="pb-4 pr-4">Detected Objects</th>
                        <th className="pb-4 pr-4">Risk</th>
                        <th className="pb-4 pr-4">Status</th>
                        <th className="pb-4">Date & Time</th>
                      </tr>
                    </thead>

                    <tbody>
                      {inspections.map((row) => (
                        <tr
                          key={row.id}
                          className="border-b border-cyan-900/20 last:border-0 hover:bg-white/[0.025]"
                        >
                          <td className="py-4 pr-4 font-mono text-xs text-cyan-200">
                            {String(row.id).slice(0, 10)}
                          </td>

                          <td className="py-4 pr-4 text-blue-100/80">
                            {row.shipment}
                          </td>

                          <td className="py-4 pr-4 text-blue-100/60">
                            {row.detected_objects}
                          </td>

                          <td className="py-4 pr-4">
                            <Badge tone={riskTone(row.risk)}>
                              {row.risk}
                            </Badge>
                          </td>

                          <td className="py-4 pr-4">
                            <Badge tone={riskTone(row.status)}>
                              {row.status}
                            </Badge>
                          </td>

                          <td className="py-4 text-xs text-blue-100/45">
                            {formatDate(row.date ?? row.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}

            </div>
          </section>

          {/* HUMAN IN THE LOOP */}
          <section className="flex flex-col gap-4 rounded-2xl border border-blue-400/20 bg-gradient-to-r from-blue-950/70 to-cyan-950/30 p-5 md:flex-row md:items-center md:justify-between">

            <div className="flex items-start gap-3">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-500/15 text-cyan-300">
                <Users size={22} />
              </div>

              <div>
                <h3 className="font-bold text-white">
                  Human-in-the-Loop Decision Support
                </h3>

                <p className="mt-1 max-w-2xl text-sm leading-relaxed text-blue-100/55">
                  AI provides detection, mismatch and risk evidence.
                  The customs officer retains the final decision-making authority.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 font-semibold text-cyan-300">
              <ShieldCheck size={21} />
              <span className="whitespace-nowrap text-sm">
                AI supports, officer decides.
              </span>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

// =====================================================
// HELPERS
// =====================================================

function normalizeInspection(row) {
  return {
    id: row.id ?? row.shipment_id ?? row.scan_id ?? "—",
    shipment:
      row.shipment ??
      row.shipment_name ??
      row.shipment_type ??
      row.cargo_type ??
      "—",
    detected_objects:
      row.detected_objects ??
      row.detections?.map((d) => d.label ?? d.name).join(", ") ??
      row.top_detection ??
      "—",
    risk: row.risk ?? row.risk_level ?? row.risk_color ?? "—",
    status:
      row.status ??
      row.decision ??
      row.inspection_status ??
      "—",
    date:
      row.date ??
      row.created_at ??
      row.timestamp ??
      row.scanned_at ??
      "—",
  };
}

function formatDate(value) {
  if (!value || value === "—") return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return "—";

  return date.toLocaleString();
}

function riskTone(value) {
  const risk = String(value || "").toLowerCase();

  if (risk.includes("green") || risk.includes("low") || risk.includes("clear")) {
    return "green";
  }

  if (
    risk.includes("yellow") ||
    risk.includes("review") ||
    risk.includes("medium") ||
    risk.includes("pending")
  ) {
    return "yellow";
  }

  return "red";
}

// =====================================================
// REUSABLE COMPONENTS
// =====================================================

function UploadBox({
  label,
  requiredLabel,
  requiredMuted = false,
  Icon,
  file,
  inputRef,
  accept,
  onChange,
  buttonLabel,
}) {
  return (
    <div className="cg-input-tile flex min-w-0 flex-col items-center p-4 text-center">

      <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-blue-500/15 text-cyan-300">
        <Icon size={24} />
      </div>

      <p className="mt-3 text-sm font-semibold text-white">
        {label}
      </p>

      <p
        className={`mt-1 text-xs font-semibold ${
          requiredMuted ? "text-blue-100/40" : "text-cyan-300"
        }`}
      >
        {requiredLabel}
      </p>

      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => onChange(e.target.files?.[0] ?? null)}
      />

      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        className="mt-4 flex min-h-11 w-full min-w-0 items-center justify-center gap-2 rounded-xl border border-blue-400/20 bg-blue-500/10 px-3 py-2 text-xs font-semibold text-blue-100 transition hover:border-cyan-400/40 hover:bg-blue-500/20"
      >
        {file ? (
          <>
            <CheckCircle2 size={15} className="shrink-0 text-emerald-400" />
            <span className="truncate">{file.name}</span>
          </>
        ) : (
          <>
            <Upload size={15} className="shrink-0" />
            <span>{buttonLabel}</span>
          </>
        )}
      </button>

      {file && (
        <button
          type="button"
          onClick={() => {
            onChange(null);
            if (inputRef.current) inputRef.current.value = "";
          }}
          className="mt-2 text-xs text-rose-300 hover:text-rose-200"
        >
          Remove file
        </button>
      )}
    </div>
  );
}

function Badge({ tone, children }) {
  const styles = {
    green: "border-emerald-400/20 bg-emerald-500/10 text-emerald-300",
    yellow: "border-amber-400/20 bg-amber-500/10 text-amber-300",
    red: "border-rose-400/20 bg-rose-500/10 text-rose-300",
  };

  return (
    <span
      className={`inline-block whitespace-nowrap rounded-full border px-3 py-1 text-[10px] font-bold uppercase tracking-wide ${
        styles[tone] || styles.red
      }`}
    >
      {children}
    </span>
  );
}

function RiskRow({ color, label, sub, count }) {
  const palette = {
    green: {
      bg: "border-emerald-400/15 bg-emerald-500/[0.07]",
      dot: "bg-emerald-400",
      text: "text-emerald-300",
    },
    yellow: {
      bg: "border-amber-400/15 bg-amber-500/[0.07]",
      dot: "bg-amber-400",
      text: "text-amber-300",
    },
    red: {
      bg: "border-rose-400/15 bg-rose-500/[0.07]",
      dot: "bg-rose-400",
      text: "text-rose-300",
    },
  }[color];

  return (
    <div className={`flex items-center justify-between gap-3 rounded-xl border p-4 ${palette.bg}`}>
      <div className="flex min-w-0 items-center gap-3">
        <div className={`h-3 w-3 shrink-0 rounded-full ${palette.dot}`} />

        <div className="min-w-0">
          <p className={`text-xs font-bold tracking-wide ${palette.text}`}>
            {label}
          </p>

          <p className="mt-1 text-xs text-blue-100/45">
            {sub}
          </p>
        </div>
      </div>

      <span className={`text-2xl font-bold ${palette.text}`}>
        {count}
      </span>
    </div>
  );
}

export default Dashboard;
