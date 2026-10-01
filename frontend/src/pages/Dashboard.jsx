import {
  Package,
  ShieldCheck,
  AlertTriangle,
  ShieldAlert,
  Upload,
  FileText,
  Image,
  ArrowRight,
  Clock,
  Users,
  Home,
  Search,
  History,
  HelpCircle,
  ChevronDown,
  Container,
  Bell,
  Calendar,
  Activity,
  BarChart3,
  PackageOpen,
} from "lucide-react";

function Sidebar() {
  const navItems = [
    { label: "Dashboard", icon: Home, active: true },
    { label: "Analyze", icon: Search, active: false },
    { label: "History", icon: History, active: false },
    { label: "Help", icon: HelpCircle, active: false },
  ];

  return (
    <aside className="flex h-full w-64 shrink-0 flex-col justify-between bg-[#0B2545] text-white">
      <div>
        {/* BRAND */}
        <div className="flex items-center gap-3 px-6 py-6">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-500/20 text-blue-300 ring-1 ring-blue-400/30">
            <ShieldCheck size={24} />
          </div>
          <div>
            <p className="text-lg font-bold leading-tight text-white">
              CargoGuard
            </p>
            <p className="text-xs leading-tight text-blue-200/70">
              Secure Borders
              <br />
              Safer Tomorrow
            </p>
          </div>
        </div>

        {/* NAV */}
        <nav className="mt-2 flex flex-col gap-1 px-4">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.label}
                className={`flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-semibold transition ${
                  item.active
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-blue-100/80 hover:bg-white/5 hover:text-white"
                }`}
              >
                <Icon size={18} />
                {item.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* FOOTER */}
      <div className="relative overflow-hidden px-6 pb-8 pt-6">
        <Container
          size={140}
          className="pointer-events-none absolute -bottom-6 -left-6 text-white/5"
        />
        <p className="relative text-sm font-medium leading-snug text-blue-100/70">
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

function TopBar() {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-8 py-4">
      {/* SEARCH */}
      <div className="flex w-full max-w-md items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5">
        <div className="flex items-center gap-2 text-slate-400">
          <Search size={18} />
          <span className="text-sm">Search anything...</span>
        </div>
        <span className="rounded-md border border-slate-200 bg-white px-1.5 py-0.5 text-xs font-medium text-slate-400">
          Ctrl + K
        </span>
      </div>

      {/* RIGHT SIDE */}
      <div className="flex items-center gap-5">
        <button className="relative text-blue-700">
          <Bell size={22} />
          <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full bg-red-500 ring-2 ring-white" />
        </button>

        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-blue-600 text-white">
            <Users size={18} />
          </div>
          <div className="leading-tight">
            <p className="text-sm font-bold text-slate-800">
              Customs Officer
            </p>
            <p className="text-xs text-slate-400">Officer ID: CG001</p>
          </div>
          <ChevronDown size={16} className="text-slate-400" />
        </div>
      </div>
    </div>
  );
}

function Dashboard() {
  const stats = [
    {
      title: "Total Inspections",
      icon: Package,
      box: "bg-blue-50 border-blue-100",
      iconBox: "bg-blue-100 text-blue-700",
    },
    {
      title: "Low Risk",
      icon: ShieldCheck,
      box: "bg-green-50 border-green-100",
      iconBox: "bg-green-100 text-green-600",
    },
    {
      title: "Review Required",
      icon: AlertTriangle,
      box: "bg-yellow-50 border-yellow-100",
      iconBox: "bg-yellow-100 text-yellow-600",
    },
    {
      title: "High Risk",
      icon: ShieldAlert,
      box: "bg-red-50 border-red-100",
      iconBox: "bg-red-100 text-red-600",
    },
  ];

  const riskRows = [
    {
      label: "GREEN (Low Risk)",
      dot: "bg-green-500",
      box: "bg-green-50",
      text: "text-green-700",
      sub: "text-green-600",
    },
    {
      label: "YELLOW (Review)",
      dot: "bg-yellow-500",
      box: "bg-yellow-50",
      text: "text-yellow-700",
      sub: "text-yellow-600",
    },
    {
      label: "RED (High Risk)",
      dot: "bg-red-500",
      box: "bg-red-50",
      text: "text-red-700",
      sub: "text-red-600",
    },
  ];

  return (
    <div className="flex h-screen w-full bg-slate-50">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col overflow-y-auto bg-gradient-to-br from-blue-50/40 via-slate-50 to-slate-50">
        <TopBar />

        <div className="min-h-full p-4 md:p-6 lg:p-8">
          {/* PAGE HEADER */}
          <div className="mb-6 flex flex-row items-start justify-between gap-4">
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900 md:text-3xl">
                Customs Officer Dashboard
              </h1>

              <div className="mt-1 flex items-center gap-2 text-sm text-slate-500 md:text-base">
                <Activity size={16} className="text-blue-500" />
                Welcome back! Manage inspections and monitor security
                insights.
              </div>
            </div>

            <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-2.5 shadow-sm">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
                <Calendar size={18} />
              </div>
              <div className="leading-tight">
                <p className="text-sm font-semibold text-slate-800">
                  Tuesday, 10 Sep 2024
                </p>
                <p className="text-xs text-slate-400">10:24 AM</p>
              </div>
            </div>
          </div>

          {/* STAT CARDS */}
          <div className="grid grid-cols-4 gap-4">
            {stats.map((stat) => {
              const Icon = stat.icon;

              return (
                <div
                  key={stat.title}
                  className={`rounded-2xl border p-5 shadow-sm transition hover:-translate-y-0.5 hover:shadow-md ${stat.box}`}
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm font-medium text-slate-600">
                        {stat.title}
                      </p>

                      <p className="mt-2 text-3xl font-bold text-slate-800">
                        —
                      </p>

                      <p className="mt-1 text-xs font-medium text-slate-400">
                        No data yet
                      </p>
                    </div>

                    <div
                      className={`flex h-12 w-12 items-center justify-center rounded-full ${stat.iconBox}`}
                    >
                      <Icon size={24} />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* MAIN SECTION */}
          <div className="mt-6 grid grid-cols-3 gap-6">
            {/* START INSPECTION */}
            <div className="col-span-2 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-start gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-white">
                  <Upload size={22} />
                </div>

                <div>
                  <h2 className="text-xl font-bold text-slate-900">
                    Start New Inspection
                  </h2>

                  <p className="mt-1 text-sm text-slate-500">
                    Upload X-ray, invoice/declaration and optional reference
                    X-ray for multimodal analysis.
                  </p>
                </div>
              </div>

              {/* UPLOAD BOXES */}
              <div className="mt-6 grid grid-cols-3 gap-4">
                {/* X-RAY */}
                <div className="rounded-xl border-2 border-dashed border-slate-200 p-5 text-center transition hover:border-blue-300 hover:bg-blue-50/30">
                  <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
                    <Image size={28} />
                  </div>

                  <h3 className="mt-3 font-semibold text-slate-800">
                    X-Ray Image
                  </h3>

                  <p className="mt-1 text-xs font-medium text-blue-600">
                    Required
                  </p>

                  <button className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-slate-100 px-3 py-2.5 text-sm font-medium text-blue-700 transition hover:bg-blue-100">
                    <Upload size={16} />
                    Upload Image
                  </button>

                  <p className="mt-2 text-[11px] text-slate-400">
                    Supports JPG, PNG (Max 10MB)
                  </p>
                </div>

                {/* INVOICE */}
                <div className="rounded-xl border-2 border-dashed border-slate-200 p-5 text-center transition hover:border-blue-300 hover:bg-blue-50/30">
                  <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
                    <FileText size={28} />
                  </div>

                  <h3 className="mt-3 font-semibold text-slate-800">
                    Invoice / Declaration
                  </h3>

                  <p className="mt-1 text-xs font-medium text-blue-600">
                    Required
                  </p>

                  <button className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-slate-100 px-3 py-2.5 text-sm font-medium text-blue-700 transition hover:bg-blue-100">
                    <Upload size={16} />
                    Upload Document
                  </button>

                  <p className="mt-2 text-[11px] text-slate-400">
                    Supports PDF, JPG, PNG (Max 10MB)
                  </p>
                </div>

                {/* REFERENCE */}
                <div className="rounded-xl border-2 border-dashed border-slate-200 p-5 text-center transition hover:border-blue-300 hover:bg-blue-50/30">
                  <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
                    <Image size={28} />
                  </div>

                  <h3 className="mt-3 font-semibold text-slate-800">
                    Reference X-Ray
                  </h3>

                  <p className="mt-1 text-xs text-slate-400">Optional</p>

                  <button className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-slate-100 px-3 py-2.5 text-sm font-medium text-blue-700 transition hover:bg-blue-100">
                    <Upload size={16} />
                    Upload Image
                  </button>

                  <p className="mt-2 text-[11px] text-slate-400">
                    Supports JPG, PNG (Max 10MB)
                  </p>
                </div>
              </div>

              {/* ANALYSIS BUTTON */}
              <button className="mt-5 flex items-center justify-center gap-2 rounded-xl bg-blue-700 px-6 py-3 font-semibold text-white shadow-sm transition hover:bg-blue-800">
                Go to Analysis
                <ArrowRight size={18} />
              </button>
            </div>

            {/* RISK SUMMARY */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
                  <BarChart3 size={21} />
                </div>

                <div>
                  <h2 className="text-xl font-bold text-slate-900">
                    Risk Summary
                  </h2>
                  <p className="text-xs text-slate-400">
                    Overview of inspection results
                  </p>
                </div>
              </div>

              <div className="mt-5 space-y-3">
                {riskRows.map((row) => (
                  <div
                    key={row.label}
                    className={`flex items-center justify-between rounded-xl p-4 ${row.box}`}
                  >
                    <div className="flex items-center gap-3">
                      <div
                        className={`h-3.5 w-3.5 rounded-full ${row.dot}`}
                      />

                      <div>
                        <p className={`text-sm font-bold ${row.text}`}>
                          {row.label}
                        </p>
                        <p className={`text-xs ${row.sub}`}>No data yet</p>
                      </div>
                    </div>

                    <span className={`text-xl font-bold ${row.text}`}>—</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* RECENT INSPECTIONS */}
          <div className="mt-6 rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="flex flex-row items-center justify-between gap-3 border-b border-slate-200 p-6">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 text-blue-700">
                  <Clock size={21} />
                </div>

                <div>
                  <h2 className="text-xl font-bold text-slate-900">
                    Recent Inspections
                  </h2>

                  <p className="mt-1 text-sm text-slate-500">
                    Latest customs inspection activity
                  </p>
                </div>
              </div>

              <button className="flex items-center justify-center gap-2 rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
                View All
                <ArrowRight size={16} />
              </button>
            </div>

            {/* TABLE HEADER */}
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-sm">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-6 py-3 font-semibold">ID</th>
                    <th className="px-6 py-3 font-semibold">Shipment</th>
                    <th className="px-6 py-3 font-semibold">
                      Detected Objects
                    </th>
                    <th className="px-6 py-3 font-semibold">Risk</th>
                    <th className="px-6 py-3 font-semibold">Status</th>
                    <th className="px-6 py-3 font-semibold">Date & Time</th>
                  </tr>
                </thead>
              </table>
            </div>

            {/* EMPTY STATE */}
            <div className="flex flex-col items-center justify-center gap-3 px-6 py-16">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-blue-50 text-blue-300">
                <PackageOpen size={32} />
              </div>
              <p className="text-base font-bold text-slate-800">
                No inspections yet
              </p>
              <p className="text-sm text-slate-400">
                Your inspection history will appear here once analysis is
                completed.
              </p>
            </div>
          </div>

          {/* HUMAN IN THE LOOP */}
          <div className="mt-6 flex flex-row items-center justify-between gap-4 rounded-2xl border border-blue-100 bg-blue-50 p-5">
            <div className="flex items-start gap-3">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-100 text-blue-700">
                <Users size={22} />
              </div>

              <div>
                <h3 className="font-bold text-blue-900">
                  Human-in-the-Loop Decision Support
                </h3>

                <p className="mt-1 text-sm text-blue-700">
                  AI provides detection, mismatch and risk evidence. The
                  customs officer retains the final decision-making
                  authority.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 font-bold text-blue-700">
              <ShieldCheck size={22} />
              <span className="whitespace-nowrap">
                AI supports, officer decides.
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default Dashboard;