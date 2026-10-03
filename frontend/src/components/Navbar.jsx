import { useState } from "react";
import { Users, ChevronDown, LogOut } from "lucide-react";
import { useAuth } from "../context/AuthContext";

function Navbar() {
  const { officer, logout } = useAuth();
  const [open, setOpen] = useState(false);

  return (
    <div className="relative flex items-center justify-end gap-3 border-b border-slate-200 bg-white px-8 py-3">
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-3"
      >
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-blue-600 text-white">
          <Users size={16} />
        </div>
        <span className="text-sm font-semibold text-slate-700">
          {officer?.full_name || "Customs Officer"}
        </span>
        <ChevronDown size={16} className="text-slate-400" />
      </button>

      {open && (
        <div className="absolute right-8 top-14 z-10 w-44 rounded-xl border border-slate-200 bg-white py-2 shadow-lg">
          <div className="px-4 py-2 text-xs text-slate-400">{officer?.email}</div>
          <button
            onClick={logout}
            className="flex w-full items-center gap-2 px-4 py-2 text-sm font-medium text-red-600 hover:bg-red-50"
          >
            <LogOut size={16} />
            Log out
          </button>
        </div>
      )}
    </div>
  );
}

export default Navbar;
