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
} from "lucide-react";
import { getDashboardSummary, getHistory } from "../services/api";

function Dashboard() {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const [inspections, setInspections] = useState([]);
  const [inspectionsError, setInspectionsError] = useState(null);
  const [inspectionsLoading, setInspectionsLoading] = useState(true);

  const navigate = useNavigate();

  // Upload state for the "Start New Inspection" card
  const [xrayFile, setXrayFile] = useState(null);
  const [invoiceFile, setInvoiceFile] = useState(null);
  const [refXrayFile, setRefXrayFile] = useState(null);

  const xrayInputRef = useRef(null);
  const invoiceInputRef = useRef(null);
  const refXrayInputRef = useRef(null);

  useEffect(() => {
    getDashboardSummary()
      .then(setSummary)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));

    getHistory()
      .then((data) => {
        // /history may return a bare array or a wrapped { items / results / history: [...] } object —
        // handle both, then take the 3 most recent.
        const list = Array.isArray(data)
          ? data
          : data?.items ?? data?.results ?? data?.history ?? [];
        setInspections(list.slice(0, 3).map(normalizeInspection));
      })
      .catch((err) => setInspectionsError(err.message))
      .finally(() => setInspectionsLoading(false));
  }, []);

  const handleGoToAnalysis = () => {
    navigate("/analyze", {
      state: { xrayFile, invoiceFile, refXrayFile },
    });
  };

  const stats = summary
    ? [
        {
          title: "Total Shipments",
          value: summary.total_shipments,
          subtitle: "All time",
          icon: Package,
          box: "bg-blue-50 border-blue-100",
          iconBox: "bg-blue-100 text-blue-700",
        },
        {
          title: "Low Risk",
          value: summary.risk_breakdown.low ?? 0,
          subtitle: "LOW",
          icon: ShieldCheck,
          box: "bg-green-50 border-green-100",
          iconBox: "bg-green-100 text-green-600",
        },
        {
          title: "Pending Review",
          value: summary.pending_review_count,
          subtitle: "PROCESSING",
          icon: AlertTriangle,
          box: "bg-yellow-50 border-yellow-100",
          iconBox: "bg-yellow-100 text-yellow-600",
        },
        {
          title: "High Risk",
          value: summary.high_risk_count,
          subtitle: "HIGH / CRITICAL",
          icon: ShieldAlert,
          box: "bg-red-50 border-red-100",
          iconBox: "bg-red-100 text-red-600",
        },
      ]
    : [];

  // Collapsed to 3 tiers: RED combines high + critical from the backend breakdown.
  const riskTiers = summary
    ? [
        {
          color: "green",
          label: "GREEN (Low Risk)",
          sub: "Cleared shipments",
          count: summary.risk_breakdown.low ?? 0,
        },
        {
          color: "yellow",
          label: "YELLOW (Review)",
          sub: "Requires officer review",
          count: summary.risk_breakdown.medium ?? 0,
        },
        {
          color: "red",
          label: "RED (High Risk)",
          sub: "Inspection recommended",
          count: (summary.risk_breakdown.high ?? 0) + (summary.risk_breakdown.critical ?? 0),
        },
      ]
    : [];

  return (
    <div>
      {/* PAGE HEADER */}
      <div className="mb-6 flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 md:text-3xl">
            Customs Officer Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-500 md:text-base">
            AI-assisted X-ray inspection and risk assessment
          </p>
        </div>
      </div>

      {loading && <p className="text-sm text-slate-400">Loading dashboard…</p>}
      {error && (
        <div className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          Couldn't load dashboard data: {error}
        </div>
      )}

      {summary && (
        <>
          {/* STAT CARDS */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {stats.map((stat) => {
              const Icon = stat.icon;
              return (
                <div
                  key={stat.title}
                  className={`rounded-2xl border p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md ${stat.box}`}
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm font-medium text-slate-600">{stat.title}</p>
                      <p className="mt-2 text-3xl font-bold text-slate-900">{stat.value}</p>
                      <p className="mt-1 text-xs font-medium text-slate-500">{stat.subtitle}</p>
                    </div>
                    <div className={`flex h-12 w-12 items-center justify-center rounded-full ${stat.iconBox}`}>
                      <Icon size={24} />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* MAIN SECTION */}
          <div className="mt-6 grid grid-cols-1 gap-6 xl:grid-cols-3">
            {/* START INSPECTION */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm xl:col-span-2">
              <div className="flex items-start gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
                  <Upload size={23} />
                </div>
                <div>
                  <h2 className="text-xl font-bold text-slate-900">Start New Inspection</h2>
                  <p className="mt-1 text-sm text-slate-500">
                    Upload X-ray, invoice/declaration and optional reference X-ray for multimodal analysis.
                  </p>
                </div>
              </div>

              {/* THREE UPLOAD BOXES */}
              <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-3">
                <UploadBox
                  label="X-Ray Image"
                  requiredLabel="Required"
                  Icon={ImageIcon}
                  file={xrayFile}
                  inputRef={xrayInputRef}
                  accept="image/*"
                  onChange={setXrayFile}
                />
                <UploadBox
                  label="Invoice / Declaration"
                  requiredLabel="Required"
                  Icon={FileText}
                  file={invoiceFile}
                  inputRef={invoiceInputRef}
                  accept=".pdf,.doc,.docx,image/*"
                  onChange={setInvoiceFile}
                  buttonLabel="Upload Document"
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
                />
              </div>

              <button
                onClick={handleGoToAnalysis}
                disabled={!xrayFile || !invoiceFile}
                className="mt-5 inline-flex items-center justify-center gap-2 rounded-xl bg-blue-700 px-6 py-3 font-semibold text-white shadow-sm transition hover:bg-blue-800 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                Go to Analysis
                <ArrowRight size={18} />
              </button>
            </div>

            {/* RISK SUMMARY (3 tiers) */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
                  <AlertTriangle size={21} />
                </div>
                <h2 className="text-xl font-bold text-slate-900">Risk Summary</h2>
              </div>

              <div className="mt-5 space-y-3">
                {riskTiers.map((tier) => (
                  <RiskRow key={tier.label} {...tier} />
                ))}
              </div>
            </div>
          </div>

          {/* RECENT INSPECTIONS */}
          <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-start gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
                  <Clock size={22} />
                </div>
                <div>
                  <h2 className="text-xl font-bold text-slate-900">Recent Inspections</h2>
                  <p className="mt-1 text-sm text-slate-500">Latest customs inspection activity</p>
                </div>
              </div>
              <Link
                to="/history"
                className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
              >
                View All
                <ArrowRight size={16} />
              </Link>
            </div>

            <div className="mt-5 overflow-x-auto">
              {inspectionsLoading && <p className="px-1 py-4 text-sm text-slate-400">Loading recent inspections…</p>}
              {inspectionsError && (
                <p className="px-1 py-4 text-sm text-red-600">Couldn't load recent inspections: {inspectionsError}</p>
              )}
              {!inspectionsLoading && !inspectionsError && inspections.length === 0 && (
                <p className="px-1 py-4 text-sm text-slate-400">No inspections yet.</p>
              )}
              {!inspectionsLoading && !inspectionsError && inspections.length > 0 && (
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wide text-slate-500">
                      <th className="pb-3 pr-4">ID</th>
                      <th className="pb-3 pr-4">Shipment</th>
                      <th className="pb-3 pr-4">Detected Objects</th>
                      <th className="pb-3 pr-4">Risk</th>
                      <th className="pb-3 pr-4">Status</th>
                      <th className="pb-3">Date &amp; Time</th>
                    </tr>
                  </thead>
                  <tbody>
                    {inspections.map((row) => (
                      <tr key={row.id} className="border-b border-slate-100 last:border-0">
                        <td className="py-4 pr-4 font-semibold text-slate-900">{row.id}</td>
                        <td className="py-4 pr-4 text-slate-700">{row.shipment}</td>
                        <td className="py-4 pr-4 text-slate-700">{row.detected_objects}</td>
                        <td className="py-4 pr-4">
                          <Badge tone={riskTone(row.risk)}>{row.risk}</Badge>
                        </td>
                        <td className="py-4 pr-4">
                          <Badge tone={riskTone(row.risk)}>{row.status}</Badge>
                        </td>
                        <td className="py-4 text-slate-500">{row.date ?? row.created_at}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          {/* HUMAN IN THE LOOP */}
          <div className="mt-6 flex flex-col gap-4 rounded-2xl border border-blue-100 bg-blue-50 p-5 md:flex-row md:items-center md:justify-between">
            <div className="flex items-start gap-3">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-100 text-blue-700">
                <Users size={22} />
              </div>
              <div>
                <h3 className="font-bold text-blue-900">Human-in-the-Loop Decision Support</h3>
                <p className="mt-1 text-sm text-blue-700">
                  AI provides detection, mismatch and risk evidence. The customs officer retains
                  the final decision-making authority.
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 font-bold text-blue-700">
              <ShieldCheck size={22} />
              <span className="whitespace-nowrap">AI supports, officer decides.</span>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

// Maps a raw /history record onto the table's expected shape, trying common
// alternate field names since the exact backend schema isn't confirmed yet.
function normalizeInspection(row) {
  return {
    id: row.id ?? row.shipment_id ?? row.scan_id ?? "—",
    shipment: row.shipment ?? row.shipment_name ?? row.shipment_type ?? row.cargo_type ?? "—",
    detected_objects:
      row.detected_objects ??
      row.detections?.map((d) => d.label ?? d.name).join(", ") ??
      row.top_detection ??
      "—",
    risk: row.risk ?? row.risk_level ?? row.risk_color ?? "—",
    status: row.status ?? row.decision ?? row.inspection_status ?? "—",
    date: row.date ?? row.created_at ?? row.timestamp ?? row.scanned_at ?? "—",
  };
}

function riskTone(risk) {
  const r = (risk || "").toString().toLowerCase();
  if (r.includes("green") || r.includes("low")) return "green";
  if (r.includes("yellow") || r.includes("review") || r.includes("medium")) return "yellow";
  return "red";
}

function Badge({ tone, children }) {
  const styles = {
    green: "bg-green-100 text-green-700",
    yellow: "bg-yellow-100 text-yellow-700",
    red: "bg-red-100 text-red-700",
  }[tone];

  return (
    <span className={`inline-block rounded-full px-3 py-1 text-xs font-bold uppercase tracking-wide ${styles}`}>
      {children}
    </span>
  );
}

function UploadBox({
  label,
  requiredLabel,
  requiredMuted = false,
  Icon,
  file,
  inputRef,
  accept,
  onChange,
  buttonLabel = "Upload Image",
}) {
  return (
    <div className="flex flex-col items-center rounded-2xl border-2 border-dashed border-slate-200 p-5 text-center">
      <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-slate-100 text-slate-500">
        <Icon size={26} />
      </div>
      <p className="mt-3 font-semibold text-slate-900">{label}</p>
      <p className={`mt-1 text-xs font-medium ${requiredMuted ? "text-slate-400" : "text-blue-600"}`}>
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
        className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-slate-100 px-3 py-3 text-sm font-semibold text-slate-700 transition hover:bg-slate-200"
      >
        {file ? (
          <>
            <CheckCircle2 size={16} className="text-green-600" />
            <span className="truncate">{file.name}</span>
          </>
        ) : (
          <>
            <Upload size={16} />
            {buttonLabel}
          </>
        )}
      </button>
    </div>
  );
}

function RiskRow({ color, label, sub, count }) {
  const palette = {
    green: { bg: "bg-green-50", dotRing: "bg-green-500 ring-green-100", text: "text-green-800", sub: "text-green-700", val: "text-green-700" },
    yellow: { bg: "bg-yellow-50", dotRing: "bg-yellow-500 ring-yellow-100", text: "text-yellow-800", sub: "text-yellow-700", val: "text-yellow-700" },
    red: { bg: "bg-red-50", dotRing: "bg-red-500 ring-red-100", text: "text-red-800", sub: "text-red-700", val: "text-red-700" },
  }[color];

  return (
    <div className={`flex items-center justify-between rounded-xl p-4 ${palette.bg}`}>
      <div className="flex items-center gap-3">
        <div className={`h-4 w-4 rounded-full ring-8 ${palette.dotRing}`} />
        <div>
          <p className={`font-semibold ${palette.text}`}>{label}</p>
          <p className={`text-xs ${palette.sub}`}>{sub}</p>
        </div>
      </div>
      <span className={`text-2xl font-bold ${palette.val}`}>{count}</span>
    </div>
  );
}

export default Dashboard;