
import { NavLink } from "react-router-dom";
import {
  ShieldCheck,
  LayoutDashboard,
  ScanSearch,
  Package,
  History,
  HelpCircle,
  Container,
  ChevronLeft,
  ChevronRight,
  X,
  UserRound,
} from "lucide-react";

const navItems = [
  { label: "Dashboard", icon: LayoutDashboard, to: "/" },
  { label: "Analyze", icon: ScanSearch, to: "/analyze" },
  { label: "Shipments", icon: Package, to: "/shipments" },
  { label: "Smart Containers", icon: Container, to: "/containers" },
  { label: "History", icon: History, to: "/history" },
  { label: "Officer Profile", icon: UserRound, to: "/profile" },
  { label: "Help", icon: HelpCircle, to: "/help" },
];

function Sidebar({
  collapsed = false,
  onToggleCollapse,
  mobileOpen = false,
  onCloseMobile,
}) {
  const sidebarContent = (
    <>
      {/* BRAND */}
      <div
        className={`flex h-[76px] items-center border-b border-cyan-900/30 ${
          collapsed ? "justify-center px-2" : "gap-3 px-5"
        }`}
      >
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-blue-500/15 text-cyan-300 ring-1 ring-cyan-400/30">
          <ShieldCheck size={25} />
        </div>

        {!collapsed && (
          <div className="min-w-0">
            <p className="text-lg font-extrabold tracking-tight text-white">
              Cargo<span className="text-cyan-300">Guard</span>
            </p>
            <p className="text-[10px] text-blue-200/60">
              Secure Borders · Safer Tomorrow
            </p>
          </div>
        )}
      </div>

      {/* NAVIGATION */}
      <nav className="flex-1 space-y-1 px-3 py-5">
        {navItems.map(({ label, icon: Icon, to }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={onCloseMobile}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              `group flex items-center rounded-xl py-3 text-sm font-semibold transition-all duration-200 ${
                collapsed ? "justify-center px-2" : "gap-3 px-4"
              } ${
                isActive
                  ? "bg-blue-600 text-white shadow-lg shadow-blue-950/40"
                  : "text-blue-100/70 hover:bg-white/5 hover:text-white"
              }`
            }
          >
            <Icon size={19} className="shrink-0" />
            {!collapsed && <span>{label}</span>}
          </NavLink>
        ))}
      </nav>

      {/* CLEAN FOOTER - DECORATIVE ICON REMOVED */}
      {!collapsed && (
        <div className="border-t border-cyan-900/30 px-5 py-6">
          <p className="text-xs font-semibold leading-relaxed text-blue-100/75">
            <span className="text-cyan-300">AI Powered</span>
            <br />
            Customs Inspection
            <br />
            for a Safer World
          </p>
        </div>
      )}
    </>
  );

  return (
    <>
      {/* DESKTOP SIDEBAR */}
      <aside
        className={`sticky top-0 hidden h-screen shrink-0 flex-col border-r border-cyan-900/30 bg-[#041629]/95 backdrop-blur-xl transition-all duration-300 lg:flex ${
          collapsed ? "w-[76px]" : "w-[218px]"
        }`}
      >
        {sidebarContent}

        {onToggleCollapse && (
          <button
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="absolute -right-3 top-7 z-10 flex h-7 w-7 items-center justify-center rounded-full border border-cyan-800/50 bg-[#0b2945] text-cyan-200 shadow-lg hover:bg-blue-600"
          >
            {collapsed ? (
              <ChevronRight size={15} />
            ) : (
              <ChevronLeft size={15} />
            )}
          </button>
        )}
      </aside>

      {/* MOBILE SIDEBAR */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            aria-label="Close navigation"
            onClick={onCloseMobile}
            className="absolute inset-0 bg-black/70"
          />

          <aside className="relative flex h-full w-[270px] flex-col border-r border-cyan-800/40 bg-[#041629] shadow-2xl">
            <button
              onClick={onCloseMobile}
              aria-label="Close sidebar"
              className="absolute right-3 top-5 z-10 rounded-lg p-2 text-blue-100 hover:bg-white/10"
            >
              <X size={19} />
            </button>

            {sidebarContent}
          </aside>
        </div>
      )}
    </>
  );
}

export default Sidebar;
