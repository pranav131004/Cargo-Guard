
import { NavLink } from "react-router-dom";
import {
  ShieldCheck,
  Home,
  Search,
  History,
  HelpCircle,
  Container,
} from "lucide-react";

const navItems = [
  { label: "Dashboard", icon: Home, to: "/" },
  { label: "Analyze", icon: Search, to: "/analyze" },
  { label: "Smart Containers", icon: Container, to: "/containers" },
  { label: "History", icon: History, to: "/history" },
  { label: "Help", icon: HelpCircle, to: "/help" },
];

function Sidebar() {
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

        {/* NAVIGATION */}
        <nav className="mt-2 flex flex-col gap-1 px-4">
          {navItems.map((item) => {
            const Icon = item.icon;

            return (
              <NavLink
                key={item.label}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-semibold transition ${
                    isActive
                      ? "bg-blue-600 text-white shadow-sm"
                      : "text-blue-100/80 hover:bg-white/5 hover:text-white"
                  }`
                }
              >
                <Icon size={18} />
                {item.label}
              </NavLink>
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

export default Sidebar;
