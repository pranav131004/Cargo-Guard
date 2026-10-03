import { useEffect, useRef, useState } from "react";
import {
  Package, ShieldCheck, AlertTriangle, ShieldAlert, Upload, FileText, Image,
  ArrowRight, Clock, Home, Search, History, HelpCircle, ChevronDown,
  ChevronLeft, ChevronRight, Bell, Calendar, BarChart3, PackageOpen, User,
  Settings, Info, Zap, Trash2, UserRound,
} from "lucide-react";

/* =========================================================
   DATA HELPERS  (no dummy data - everything comes from storage)
   Each inspection saved by your Analysis page should look like:
   { id, container, shipment, objects: ["Laptop"], risk: "low|review|high",
     status: "Cleared|In Review|Flagged", date: ISOString }
========================================================= */

const read = (key, fallback) => {
  try {
    const v = localStorage.getItem(key);
    return v ? JSON.parse(v) : fallback;
  } catch {
    return fallback;
  }
};

const RISK = {
  low:    { label: "Low",    dot: "bg-green-500",  text: "text-green-400",  color: "#22c55e", badge: "bg-green-500/15 text-green-400" },
  review: { label: "Review", dot: "bg-yellow-500", text: "text-yellow-400", color: "#eab308", badge: "bg-yellow-500/15 text-yellow-400" },
  high:   { label: "High",   dot: "bg-red-500",    text: "text-red-400",    color: "#ef4444", badge: "bg-red-500/15 text-red-400" },
};


/* =========================================================
   PORT SCENE - night harbour backdrop (SVG).
   If /public/images/<file> exists, the real photo covers the SVG.
========================================================= */

function PortScene({ src, className = "" }) {
  const stacks = [[10,3],[44,5],[78,2],[112,4],[146,3],[180,5],[214,2],[248,4],[282,3],[316,5],[350,2],[384,4],[418,3],[452,5],[486,2],[520,4],[554,3]];
  const cols = ["#9a3412", "#1d4ed8", "#0f766e", "#b45309", "#475569", "#9f1239"];
  const crane = (x) => (
    <g key={x} stroke="#0a1a38" strokeWidth="3.5" fill="none" strokeLinecap="round">
      <path d={`M${x} 250 L${x + 8} 70 M${x + 44} 250 L${x + 36} 70 M${x + 6} 160 L${x + 38} 160 M${x + 8} 70 L${x + 36} 70`} />
      <path d={`M${x - 110} 88 L${x + 150} 72 M${x + 22} 40 L${x - 110} 88 M${x + 22} 40 L${x + 150} 72 M${x + 22} 40 L${x + 22} 70`} strokeWidth="2.5" />
      <circle cx={x - 110} cy="88" r="3" fill="#fbbf24" stroke="none" />
      <circle cx={x + 150} cy="72" r="3" fill="#fbbf24" stroke="none" />
      <circle cx={x + 22} cy="38" r="2.5" fill="#f87171" stroke="none" />
    </g>
  );
  return (
    <div className={`pointer-events-none absolute overflow-hidden ${className}`}>
      <svg viewBox="0 0 600 300" preserveAspectRatio="xMidYMax slice" className="h-full w-full">
        <defs>
          <linearGradient id="portSky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#040b1a" />
            <stop offset=".55" stopColor="#0f2a5e" />
            <stop offset="1" stopColor="#b45309" stopOpacity=".6" />
          </linearGradient>
        </defs>
        <rect width="600" height="300" fill="url(#portSky)" />
        {crane(90)}
        {crane(380)}
        {stacks.map(([x, n], i) =>
          Array.from({ length: n }).map((_, j) => (
            <rect key={`${i}-${j}`} x={x} y={296 - (j + 1) * 15} width="30" height="14"
                  fill={cols[(i + j * 2) % cols.length]} opacity={0.85 - j * 0.05} />
          ))
        )}
        {[60, 200, 330, 470, 560].map((x) => (
          <circle key={x} cx={x} cy={248} r="2" fill="#fde68a" style={{ filter: "drop-shadow(0 0 4px #fbbf24)" }} />
        ))}
      </svg>
      {src && (
        <img src={src} alt="" onError={(e) => (e.currentTarget.style.display = "none")}
             className="absolute inset-0 h-full w-full object-cover" />
      )}
    </div>
  );
}

/* =========================================================
   SIDEBAR
========================================================= */

function Sidebar() {
  const nav = [
    { label: "Dashboard", icon: Home, active: true },
    { label: "Analyze", icon: Search },
    { label: "History", icon: History },
    { label: "Reports", icon: BarChart3 },
    { label: "Officer Profile", icon: User },
    { label: "Settings", icon: Settings },
    { label: "Help", icon: HelpCircle },
  ];

  return (
    <aside className="relative flex h-full w-64 shrink-0 flex-col justify-between overflow-hidden border-r border-slate-700/40 bg-gradient-to-b from-[#06142A] to-[#06142A] text-white">
      <PortScene src="/images/port-sidebar.jpg" className="inset-x-0 bottom-0 h-80" />
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-80 bg-gradient-to-b from-[#06142A] via-[#06142A]/30 to-[#06142A]/60" />
      <div className="relative z-10">
        <div className="flex items-center justify-between px-5 py-6">
          <div className="flex items-center gap-3">
            <ShieldCheck size={38} className="text-blue-400" />
            <div>
              <p className="text-xl font-bold leading-tight">
                Cargo<span className="text-blue-400">Guard</span>
              </p>
              <p className="text-[11px] text-blue-200/70">Secure Borders • Safer Tomorrow</p>
            </div>
          </div>
          <ChevronLeft size={16} className="text-slate-400" />
        </div>

        <nav className="mt-2 flex flex-col gap-1 px-4">
          {nav.map(({ label, icon: Icon, active }) => (
            <button
              key={label}
              className={`flex items-center gap-4 rounded-xl px-4 py-3 text-sm font-semibold transition ${
                active
                  ? "bg-[#0B5FFF] text-white shadow-lg shadow-blue-900/40"
                  : "text-blue-100/80 hover:bg-white/10 hover:text-white"
              }`}
            >
              <Icon size={18} className={active ? "" : "text-sky-400"} />
              {label}
            </button>
          ))}
        </nav>
      </div>

      <div className="relative z-10 m-4 flex items-center gap-3 p-2">
        <Package size={34} className="shrink-0 text-sky-400" />
        <p className="text-sm font-medium leading-snug text-blue-100/80">
          AI Powered
          <br />
          Customs Inspection
          <br />
          for a Safer World
        </p>
      </div>
    </aside>
  );
}

/* =========================================================
   TOP BAR
========================================================= */

function TopBar({ name, id, notifications }) {
  return (
    <div className="flex items-center justify-between gap-4 relative z-10 border-b border-slate-700/40 px-8 py-4 text-white backdrop-blur">
      <div className="flex w-full max-w-xl items-center justify-between rounded-xl border border-slate-600/60 bg-[#102A4A] px-4 py-2.5">
        <div className="flex items-center gap-2 text-slate-400">
          <Search size={18} />
          <span className="text-sm">Search inspections, container ID, status...</span>
        </div>
        <span className="rounded-md border border-slate-600 bg-slate-800 px-1.5 py-0.5 text-xs text-slate-400">
          Ctrl + K
        </span>
      </div>

      <div className="flex items-center gap-5">
        <button className="relative text-blue-300 hover:text-blue-200">
          <Bell size={22} />
          {notifications > 0 && (
            <span className="absolute -right-2 -top-2 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
              {notifications}
            </span>
          )}
        </button>

        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-full bg-[#0B5FFF] shadow-lg shadow-blue-900/30">
            <UserRound size={20} />
          </div>
          <div className="leading-tight">
            <p className="text-sm font-bold">{name}</p>
            <p className="text-xs text-blue-200/70">Customs Officer</p>
            <p className="text-[11px] text-blue-200/50">Officer ID: {id}</p>
          </div>
          <ChevronDown size={16} className="text-blue-200/60" />
        </div>
      </div>
    </div>
  );
}

/* =========================================================
   SMALL PIECES
========================================================= */

function StatCard({ title, value, icon: Icon, iconBox, line, hasData }) {
  return (
    <div className="flex items-center gap-4 rounded-2xl border border-slate-700 bg-[#0A1C36]/70 backdrop-blur-md p-5 shadow-lg transition hover:border-blue-500/40">
      <div className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-xl ${iconBox}`}>
        <Icon size={28} fill="currentColor" fillOpacity={0.2} />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-slate-300">{title}</p>
        <p className="text-3xl font-bold text-white">{hasData ? value : "—"}</p>
        <p className="text-xs text-slate-500">{hasData ? "All time" : "No data yet"}</p>
      </div>
      {/* flat placeholder trend line until real data exists */}
      <svg viewBox="0 0 100 30" className="hidden h-8 w-24 xl:block">
        <line x1="0" y1="15" x2="100" y2="15" stroke={line} strokeWidth="2.5" strokeLinecap="round"
              strokeDasharray={hasData ? "0" : "2 6"} opacity={hasData ? 1 : 0.7}
              style={{ filter: `drop-shadow(0 0 4px ${line})` }} />
      </svg>
    </div>
  );
}

function UploadBox({ icon: Icon, title, tag, tagStyle, button, hint, file, onPick }) {
  const ref = useRef(null);
  return (
    <div className="rounded-xl border border-dashed border-slate-600 bg-[#102A4A]/70 p-5 text-center transition hover:border-blue-500 hover:bg-blue-500/5">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-blue-500/15 text-sky-400 ring-1 ring-blue-400/30">
        <Icon size={26} fill="currentColor" fillOpacity={0.15} />
      </div>
      <h3 className="mt-3 text-sm font-semibold text-white">{title}</h3>
      <span className={`mt-1 inline-block rounded px-2 py-0.5 text-[11px] font-medium ${tagStyle}`}>{tag}</span>

      <input ref={ref} type="file" hidden onChange={(e) => onPick(e.target.files[0] || null)} />
      <button
        onClick={() => ref.current?.click()}
        className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg bg-[#0B5FFF] px-3 py-2.5 text-sm font-medium text-white transition hover:bg-blue-500"
      >
        <Upload size={16} fill="currentColor" fillOpacity={0.3} />
        {file ? "Change file" : button}
      </button>
      <p className="mt-2 truncate text-[11px] text-slate-500">{file ? file.name : hint}</p>
    </div>
  );
}

function Donut({ counts, total }) {
  const r = 52, c = 2 * Math.PI * r;
  let offset = 0;
  return (
    <svg viewBox="0 0 140 140" className="h-36 w-36 -rotate-90 drop-shadow-[0_0_10px_rgba(59,130,246,0.35)]">
      <circle cx="70" cy="70" r={r} fill="none" stroke="#1e3a5f" strokeWidth="16" />
      {total > 0 &&
        ["low", "review", "high"].map((k) => {
          const len = (counts[k] / total) * c;
          const el = (
            <circle key={k} cx="70" cy="70" r={r} fill="none" stroke={RISK[k].color}
                    strokeWidth="16" strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-offset} />
          );
          offset += len;
          return el;
        })}
    </svg>
  );
}

/* =========================================================
   DASHBOARD
========================================================= */

export default function Dashboard() {
  const name = localStorage.getItem("cargoGuardOfficerName") || "Customs Officer";
  const officerId = localStorage.getItem("cargoGuardOfficerId") || "CG001";

  const [inspections] = useState(() => read("cargoGuardInspections", []));
  const [files, setFiles] = useState({ xray: null, invoice: null, reference: null });
  const [now, setNow] = useState(new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  /* derived numbers */
  const total = inspections.length;
  const counts = {
    low: inspections.filter((i) => i.risk === "low").length,
    review: inspections.filter((i) => i.risk === "review").length,
    high: inspections.filter((i) => i.risk === "high").length,
  };
  const pct = (n) => (total ? Math.round((n / total) * 100) : 0);
  const recent = [...inspections].sort((a, b) => new Date(b.date) - new Date(a.date)).slice(0, 5);
  const canAnalyze = files.xray && files.invoice;

  const date = now.toLocaleDateString("en-IN", { weekday: "long", day: "2-digit", month: "short", year: "numeric" });
  const time = now.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true });

  const stats = [
    { title: "Total Inspections", value: total, icon: Package, iconBox: "bg-gradient-to-br from-blue-500 to-blue-700 text-white shadow-lg shadow-blue-500/40", line: "#60a5fa" },
    { title: "Low Risk", value: counts.low, icon: ShieldCheck, iconBox: "border border-green-500/40 bg-gradient-to-br from-green-950 to-green-900 text-green-400 shadow-lg shadow-green-500/25", line: "#22c55e" },
    { title: "Review Required", value: counts.review, icon: AlertTriangle, iconBox: "border border-yellow-500/40 bg-gradient-to-br from-yellow-950 to-yellow-900 text-yellow-400 shadow-lg shadow-yellow-500/25", line: "#eab308" },
    { title: "High Risk", value: counts.high, icon: ShieldAlert, iconBox: "border border-red-500/40 bg-gradient-to-br from-red-950 to-red-900 text-red-400 shadow-lg shadow-red-500/25", line: "#ef4444" },
  ];

  const quick = [
    { label: "View Reports", icon: BarChart3, tone: "text-sky-400" },
    { label: "Inspection History", icon: Clock, tone: "text-violet-400" },
    { label: "Officer Profile", icon: User, tone: "text-emerald-400" },
    { label: "System Settings", icon: Settings, tone: "text-amber-400" },
  ];

  return (
    <div className="flex h-screen w-full bg-[#071B36] text-white">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col relative overflow-y-auto bg-[#06142A]">
        <PortScene src="/images/port-hero.jpg" className="inset-x-0 top-0 h-[470px]" />
        <div className="pointer-events-none absolute inset-x-0 top-0 h-[470px] bg-gradient-to-r from-[#06142A] via-[#06142A]/55 to-[#06142A]/10" />
        <div className="pointer-events-none absolute inset-x-0 top-0 h-[470px] bg-gradient-to-t from-[#06142A] via-transparent to-[#06142A]/70" />
        <TopBar name={name} id={officerId} notifications={counts.high} />

        {/* HERO (port-style gradient background, no image needed) */}
        <div className="relative z-10 px-8 pb-6 pt-6">
          <div className="mb-6 flex items-start justify-between gap-4">
            <div>
              <h1 className="text-3xl font-bold tracking-tight">
                Welcome back, <span className="text-[#1493FF]">{name}</span>
              </h1>
              <p className="mt-1 text-slate-300">
                Monitor cargo inspections, analyze X-ray scans and ensure safer borders.
              </p>
            </div>
            <div className="flex items-center gap-3 rounded-xl border border-slate-700 bg-[#0A1C36]/70 backdrop-blur-md px-4 py-2.5 shadow-lg">
              <Calendar size={20} className="text-blue-400" />
              <div className="leading-tight">
                <p className="text-sm font-semibold">{date}</p>
                <p className="text-xs text-slate-400">{time}</p>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-4">
            {stats.map((s) => (
              <StatCard key={s.title} {...s} hasData={total > 0} />
            ))}
          </div>
        </div>

        <div className="relative z-10 grid grid-cols-3 gap-6 px-8 pb-8">
          {/* LEFT COLUMN */}
          <div className="col-span-2 space-y-6">
            {/* START INSPECTION */}
            <div className="rounded-2xl border border-slate-700 bg-[#0A1C36]/80 backdrop-blur-md p-6 shadow-xl">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-blue-700 shadow-lg shadow-blue-500/40">
                    <FileText size={22} />
                  </div>
                  <div>
                    <h2 className="text-xl font-bold">Start New Inspection</h2>
                    <p className="mt-1 text-sm text-slate-400">
                      Upload X-ray, invoice/declaration and optional reference X-ray for AI-powered analysis.
                    </p>
                  </div>
                </div>
                <button className="flex shrink-0 items-center gap-2 rounded-lg border border-slate-600 px-3 py-2 text-xs text-slate-300 hover:bg-white/5">
                  <Info size={14} /> View Instructions
                </button>
              </div>

              <div className="mt-5 grid grid-cols-3 gap-4">
                <UploadBox icon={Image} title="X-Ray Image" tag="Required" tagStyle="bg-red-500/15 text-red-300"
                  button="Upload Image" hint="Supports JPG, PNG (Max 10MB)"
                  file={files.xray} onPick={(f) => setFiles((p) => ({ ...p, xray: f }))} />
                <UploadBox icon={FileText} title="Invoice / Declaration" tag="Required" tagStyle="bg-red-500/15 text-red-300"
                  button="Upload Document" hint="Supports PDF, JPG, PNG (Max 10MB)"
                  file={files.invoice} onPick={(f) => setFiles((p) => ({ ...p, invoice: f }))} />
                <UploadBox icon={Image} title="Reference X-Ray" tag="Optional" tagStyle="bg-slate-600/40 text-slate-300"
                  button="Upload Image" hint="Supports JPG, PNG (Max 10MB)"
                  file={files.reference} onPick={(f) => setFiles((p) => ({ ...p, reference: f }))} />
              </div>

              <div className="mt-5 flex gap-4">
                <button
                  disabled={!canAnalyze}
                  title={canAnalyze ? "" : "Upload the X-ray and invoice first"}
                  className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#0B5FFF] px-6 py-3 font-semibold shadow-lg shadow-blue-900/30 transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <BarChart3 size={18} /> Go to Analysis <ArrowRight size={18} />
                </button>
                <button
                  onClick={() => setFiles({ xray: null, invoice: null, reference: null })}
                  className="flex items-center gap-2 rounded-xl border border-blue-500/50 px-6 py-3 text-sm font-medium text-slate-200 hover:bg-white/5"
                >
                  <Trash2 size={16} /> Clear All
                </button>
              </div>
            </div>

            {/* RECENT INSPECTIONS */}
            <div className="rounded-2xl border border-slate-700 bg-[#0A1C36]/80 backdrop-blur-md shadow-xl">
              <div className="flex items-center justify-between border-b border-slate-700 p-5">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-500/15 text-sky-400 ring-1 ring-blue-400/30">
                    <Clock size={21} />
                  </div>
                  <div>
                    <h2 className="text-lg font-bold">Recent Inspections</h2>
                    <p className="text-sm text-slate-400">Latest cargo inspection activity</p>
                  </div>
                </div>
                <button className="rounded-lg border border-blue-500/50 px-4 py-2 text-sm font-medium text-blue-300 hover:bg-white/5">
                  View All
                </button>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[700px] text-left text-sm">
                  <thead className="bg-[#102A4A] text-slate-400">
                    <tr>
                      {["ID", "Container ID", "Shipment", "Detected Objects", "Risk", "Status", "Date & Time", "Action"].map((h) => (
                        <th key={h} className="px-4 py-3 font-semibold">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {recent.map((i) => {
                      const r = RISK[i.risk] || RISK.low;
                      return (
                        <tr key={i.id} className="border-t border-slate-700/60">
                          <td className="px-4 py-3">{i.id}</td>
                          <td className="px-4 py-3">{i.container}</td>
                          <td className="px-4 py-3">{i.shipment}</td>
                          <td className="px-4 py-3">{(i.objects || []).join(", ")}</td>
                          <td className="px-4 py-3">
                            <span className={`flex items-center gap-2 ${r.text}`}>
                              <span className={`h-2.5 w-2.5 rounded-full ${r.dot}`} /> {r.label}
                            </span>
                          </td>
                          <td className="px-4 py-3">
                            <span className={`rounded-full px-3 py-1 text-xs font-medium ${r.badge}`}>{i.status}</span>
                          </td>
                          <td className="px-4 py-3 text-slate-300">
                            {new Date(i.date).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })}
                          </td>
                          <td className="px-4 py-3">
                            <button className="rounded-md bg-blue-600/20 px-4 py-1 text-blue-300 hover:bg-blue-600/40">View</button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {recent.length === 0 && (
                <div className="flex flex-col items-center gap-3 px-6 py-12">
                  <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-blue-500/10 text-blue-400">
                    <PackageOpen size={32} />
                  </div>
                  <p className="font-bold">No inspections yet</p>
                  <p className="text-sm text-slate-500">
                    Upload an X-ray and invoice above. Completed analyses will appear here.
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* RIGHT COLUMN */}
          <div className="space-y-6">
            {/* RISK SUMMARY */}
            <div className="rounded-2xl border border-slate-700 bg-[#0A1C36]/80 backdrop-blur-md p-5 shadow-xl">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-lg font-bold">
                  <Info size={16} className="text-blue-400" /> Risk Summary
                </h2>
                <button className="flex items-center gap-1 rounded-lg border border-slate-600 px-3 py-1.5 text-xs text-slate-300">
                  This Week <ChevronDown size={14} />
                </button>
              </div>

              <div className="mt-4 flex items-center gap-4">
                <div className="relative shrink-0">
                  <Donut counts={counts} total={total} />
                  <div className="absolute inset-0 flex flex-col items-center justify-center">
                    <span className="text-2xl font-bold">{total}</span>
                    <span className="text-xs text-slate-400">Total</span>
                  </div>
                </div>

                <div className="flex-1 space-y-3 text-sm">
                  {["low", "review", "high"].map((k) => (
                    <div key={k} className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-2 text-slate-200">
                        <span className={`h-2.5 w-2.5 rounded-full ${RISK[k].dot}`} />
                        {k === "review" ? "Review Required" : `${RISK[k].label} Risk`}
                      </span>
                      <span className="font-semibold">{total ? counts[k] : "—"}</span>
                      <span className={`w-9 text-right ${RISK[k].text}`}>{total ? `${pct(counts[k])}%` : ""}</span>
                    </div>
                  ))}
                </div>
              </div>
              {total === 0 && <p className="mt-3 text-center text-xs text-slate-500">No data yet</p>}
            </div>

            {/* QUICK ACTIONS */}
            <div className="rounded-2xl border border-slate-700 bg-[#0A1C36]/80 backdrop-blur-md p-5 shadow-xl">
              <h2 className="flex items-center gap-2 text-lg font-bold">
                <Zap size={18} className="text-sky-400" fill="currentColor" fillOpacity={0.3} /> Quick Actions
              </h2>
              <div className="mt-4 grid grid-cols-2 gap-3">
                {quick.map(({ label, icon: Icon, tone }) => (
                  <button key={label}
                    className="flex items-center justify-between gap-2 rounded-xl border border-slate-700 bg-[#102A4A] px-3 py-3 text-xs font-medium text-slate-200 hover:border-blue-500/50">
                    <span className="flex items-center gap-2"><Icon size={18} className={tone} />{label}</span>
                    <ChevronRight size={14} className="text-slate-500" />
                  </button>
                ))}
              </div>
            </div>

            {/* SYSTEM STATUS */}
            <div className="flex items-center justify-between rounded-2xl border border-slate-700 bg-[#0A1C36]/80 backdrop-blur-md p-5 shadow-xl">
              <h2 className="text-lg font-bold">System Status</h2>
              <span className="flex items-center gap-2 text-sm text-green-400">
                <span className="h-2.5 w-2.5 rounded-full bg-green-500" /> All Systems Operational
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}