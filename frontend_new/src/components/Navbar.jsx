
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useLocation, Link } from "react-router-dom";
import {
  Search,
  Bell,
  ChevronDown,
  LogOut,
  Menu,
  X,
  Clock,
  CalendarDays,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const searchItems = [
  { label: "Dashboard", description: "Overview and statistics", path: "/" },
  { label: "Analyze", description: "Inspect cargo X-ray images", path: "/analyze" },
  { label: "Shipments", description: "Manage cargo shipments", path: "/shipments" },
  { label: "Smart Containers", description: "Monitor container sensors", path: "/containers" },
  { label: "Inspection History", description: "View previous inspections", path: "/history" },
  { label: "Officer Profile", description: "View officer account details", path: "/profile" },
  { label: "Help", description: "Guides and support", path: "/help" },
];

function Navbar({ onOpenMenu }) {
  const navigate = useNavigate();
  const location = useLocation();
  const { officer, logout } = useAuth();

  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [profileOpen, setProfileOpen] = useState(false);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [currentTime, setCurrentTime] = useState(new Date());

  const searchRef = useRef(null);
  const searchInputRef = useRef(null);
  const profileRef = useRef(null);
  const notificationRef = useRef(null);

  const officerName =
    officer?.full_name ||
    officer?.name ||
    officer?.username ||
    "Officer";

  const officerEmail = officer?.email || "Officer account";

  const officerRole =
    officer?.role ||
    officer?.designation ||
    "Customs Officer";

  const initials = officerName
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();

  const filteredResults = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    if (!query) return searchItems;

    return searchItems.filter(
      (item) =>
        item.label.toLowerCase().includes(query) ||
        item.description.toLowerCase().includes(query)
    );
  }, [searchQuery]);

  // Live clock
  useEffect(() => {
    const timer = setInterval(() => {
      setCurrentTime(new Date());
    }, 1000);

    return () => clearInterval(timer);
  }, []);

  // Close dropdowns when clicking outside
  useEffect(() => {
    function handleOutsideClick(event) {
      if (!profileRef.current?.contains(event.target)) {
        setProfileOpen(false);
      }

      if (!notificationRef.current?.contains(event.target)) {
        setNotificationsOpen(false);
      }

      if (!searchRef.current?.contains(event.target)) {
        setSearchOpen(false);
      }
    }

    document.addEventListener("mousedown", handleOutsideClick);

    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
    };
  }, []);

  // Keyboard shortcuts
  useEffect(() => {
    function handleKeyboard(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();

        setSearchOpen(true);
        setProfileOpen(false);
        setNotificationsOpen(false);

        setTimeout(() => searchInputRef.current?.focus(), 0);
      }

      if (event.key === "Escape") {
        setSearchOpen(false);
        setProfileOpen(false);
        setNotificationsOpen(false);
      }
    }

    document.addEventListener("keydown", handleKeyboard);

    return () => {
      document.removeEventListener("keydown", handleKeyboard);
    };
  }, []);

  // Close search and profile dropdown after route changes
  useEffect(() => {
    setSearchOpen(false);
    setSearchQuery("");
    setProfileOpen(false);
    setNotificationsOpen(false);
  }, [location.pathname]);

  function handleSearchSubmit(event) {
    event.preventDefault();

    if (filteredResults.length > 0) {
      navigate(filteredResults[0].path);
      setSearchOpen(false);
      setSearchQuery("");
    }
  }

  function handleResultClick(path) {
    navigate(path);
    setSearchOpen(false);
    setSearchQuery("");
  }

  async function handleLogout() {
    setProfileOpen(false);

    try {
      await logout();
    } catch (error) {
      console.error("Logout failed:", error);
    }
  }

  return (
    <header className="relative z-40 w-full shrink-0 border-b border-cyan-900/40 bg-[#061a30]/95 shadow-lg shadow-black/10 backdrop-blur-xl">

      {/* MAIN NAVBAR */}
      <div className="flex min-h-[88px] w-full items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">

        {/* LEFT SECTION */}
        <div className="flex min-w-0 shrink-0 items-center gap-3">

          <button
            onClick={onOpenMenu}
            aria-label="Open navigation menu"
            className="rounded-xl border border-cyan-900/40 bg-white/5 p-2.5 text-cyan-200 transition hover:bg-white/10 lg:hidden"
          >
            <Menu size={21} />
          </button>

          <div className="hidden min-w-0 sm:block">
            <p className="font-heading text-base font-bold leading-tight tracking-tight text-white">
              CargoGuard Control Center
            </p>

            <p className="mt-1 text-xs font-medium leading-relaxed text-blue-200/65">
              AI-Powered Cargo Inspection System
            </p>
          </div>
        </div>

        {/* CENTER SEARCH */}
        <div
          ref={searchRef}
          className="relative hidden min-w-[180px] max-w-md flex-1 sm:block"
        >
          <form onSubmit={handleSearchSubmit}>
            <div className="relative">

              <Search
                size={18}
                className="absolute left-3.5 top-1/2 -translate-y-1/2 text-cyan-300/70"
              />

              <input
                ref={searchInputRef}
                type="text"
                value={searchQuery}
                onFocus={() => setSearchOpen(true)}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search pages..."
                className="w-full rounded-xl border border-cyan-900/50 bg-[#0b2945]/80 py-3 pl-11 pr-16 text-sm font-medium text-white outline-none transition placeholder:text-blue-200/45 focus:border-cyan-400/60 focus:ring-2 focus:ring-cyan-400/10"
              />

              <span className="absolute right-3 top-1/2 -translate-y-1/2 rounded-md border border-cyan-800/50 bg-white/5 px-1.5 py-1 text-[10px] font-semibold text-blue-200/65">
                Ctrl K
              </span>
            </div>
          </form>

          {searchOpen && (
            <div className="absolute left-0 right-0 top-full mt-2 overflow-hidden rounded-xl border border-cyan-800/50 bg-[#092039] shadow-2xl">

              <div className="border-b border-cyan-900/40 px-4 py-3">
                <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-cyan-300/70">
                  Navigation
                </p>
              </div>

              <div className="max-h-72 overflow-y-auto p-2">
                {filteredResults.length > 0 ? (
                  filteredResults.map((item) => (
                    <button
                      key={item.path}
                      onClick={() => handleResultClick(item.path)}
                      className="flex w-full flex-col rounded-lg px-3 py-2.5 text-left transition hover:bg-white/5"
                    >
                      <span className="text-sm font-semibold text-white">
                        {item.label}
                      </span>

                      <span className="mt-0.5 text-xs text-blue-200/55">
                        {item.description}
                      </span>
                    </button>
                  ))
                ) : (
                  <p className="px-3 py-5 text-center text-sm text-blue-200/55">
                    No matching pages found.
                  </p>
                )}
              </div>
            </div>
          )}
        </div>

        {/* RIGHT SECTION */}
        <div className="flex shrink-0 items-center gap-2 sm:gap-3 lg:gap-4">

          {/* DATE AND TIME */}
          <div className="hidden items-center gap-3 border-r border-cyan-900/40 pr-4 xl:flex">

            <div className="flex items-center gap-2">
              <CalendarDays size={16} className="text-cyan-300" />

              <span className="text-xs font-semibold text-blue-100/75">
                {currentTime.toLocaleDateString("en-IN", {
                  day: "2-digit",
                  month: "short",
                  year: "numeric",
                })}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <Clock size={16} className="text-cyan-300" />

              <span className="min-w-[76px] text-xs font-semibold tabular-nums text-blue-100/75">
                {currentTime.toLocaleTimeString("en-IN", {
                  hour: "2-digit",
                  minute: "2-digit",
                  second: "2-digit",
                })}
              </span>
            </div>
          </div>

          {/* NOTIFICATIONS */}
          <div ref={notificationRef} className="relative">

            <button
              onClick={() => {
                setNotificationsOpen(!notificationsOpen);
                setProfileOpen(false);
                setSearchOpen(false);
              }}
              aria-label="Notifications"
              className="relative rounded-xl border border-cyan-900/50 bg-white/5 p-2.5 text-blue-100/80 transition hover:bg-white/10 hover:text-cyan-300"
            >
              <Bell size={19} />

              <span className="absolute right-2 top-2 h-2 w-2 rounded-full border border-[#061a30] bg-cyan-400" />
            </button>

            {notificationsOpen && (
              <div className="absolute right-0 top-full mt-3 w-[280px] overflow-hidden rounded-xl border border-cyan-800/50 bg-[#092039] shadow-2xl">

                <div className="border-b border-cyan-900/40 px-4 py-3">
                  <p className="text-sm font-bold text-white">
                    Notifications
                  </p>

                  <p className="mt-1 text-[11px] text-blue-200/55">
                    System notification center
                  </p>
                </div>

                <div className="px-4 py-6 text-center">
                  <Bell
                    size={25}
                    className="mx-auto mb-2 text-cyan-300/50"
                  />

                  <p className="text-sm font-semibold text-blue-100/85">
                    No notifications available
                  </p>

                  <p className="mt-1 text-xs text-blue-200/45">
                    Notification feed is not connected yet.
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* OFFICER PROFILE */}
          <div ref={profileRef} className="relative">

            <button
              onClick={() => {
                setProfileOpen(!profileOpen);
                setNotificationsOpen(false);
                setSearchOpen(false);
              }}
              aria-label="Officer profile"
              aria-expanded={profileOpen}
              className="flex items-center gap-2 rounded-xl border border-cyan-900/50 bg-white/5 p-1.5 pr-2.5 transition hover:bg-white/10"
            >
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 to-cyan-500 text-xs font-extrabold text-white">
                {initials || "O"}
              </div>

              <div className="hidden text-left md:block">
                <p className="max-w-[110px] truncate text-xs font-bold text-white">
                  {officerName}
                </p>

                <p className="text-[10px] font-medium text-blue-200/60">
                  {officerRole}
                </p>
              </div>

              <ChevronDown
                size={15}
                className="hidden text-blue-200/70 sm:block"
              />
            </button>

            {profileOpen && (
              <div className="absolute right-0 top-full mt-3 w-[250px] overflow-hidden rounded-xl border border-cyan-800/50 bg-[#092039] shadow-2xl">

                {/* PROFILE DETAILS */}
                <div className="border-b border-cyan-900/40 p-4">

                  <div className="flex items-center gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-cyan-500 font-bold text-white">
                      {initials || "O"}
                    </div>

                    <div className="min-w-0">
                      <p className="truncate text-sm font-bold text-white">
                        {officerName}
                      </p>

                      <p className="truncate text-xs text-blue-200/55">
                        {officerEmail}
                      </p>
                    </div>
                  </div>

                  <div className="mt-3 flex items-center gap-2 rounded-lg bg-cyan-400/5 px-3 py-2">
                    <ShieldCheck size={15} className="text-cyan-300" />

                    <span className="text-xs font-semibold text-cyan-200/85">
                      {officerRole}
                    </span>
                  </div>
                </div>

                {/* PROFILE NAVIGATION AND LOGOUT */}
                <div className="p-2">

                  <Link
                    to="/profile"
                    onClick={() => setProfileOpen(false)}
                    className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold text-blue-100/85 transition hover:bg-cyan-400/10 hover:text-cyan-300"
                  >
                    <UserRound size={17} />
                    Officer Profile
                  </Link>

                  <button
                    onClick={handleLogout}
                    className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold text-red-300 transition hover:bg-red-500/10"
                  >
                    <LogOut size={17} />
                    Sign Out
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* MOBILE SEARCH */}
      <div className="px-4 pb-3 sm:hidden">

        <button
          onClick={() => {
            setSearchOpen(!searchOpen);
            setProfileOpen(false);
            setNotificationsOpen(false);
          }}
          className="flex w-full items-center gap-3 rounded-xl border border-cyan-900/50 bg-[#0b2945]/80 px-3 py-2.5 text-left text-sm font-medium text-blue-200/65"
        >
          <Search size={17} />
          Search pages...
        </button>

        {searchOpen && (
          <div className="mt-2 rounded-xl border border-cyan-800/50 bg-[#092039] p-2">

            <form
              onSubmit={handleSearchSubmit}
              className="mb-2 flex gap-2"
            >
              <input
                type="text"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder="Search pages..."
                autoFocus
                className="min-w-0 flex-1 rounded-lg border border-cyan-900/50 bg-[#061a30] px-3 py-2 text-sm text-white outline-none focus:border-cyan-400/60"
              />

              <button
                type="button"
                onClick={() => setSearchOpen(false)}
                aria-label="Close search"
                className="rounded-lg p-2 text-blue-200/70 hover:bg-white/5"
              >
                <X size={17} />
              </button>
            </form>

            {filteredResults.map((item) => (
              <button
                key={item.path}
                onClick={() => handleResultClick(item.path)}
                className="block w-full rounded-lg px-3 py-2.5 text-left text-sm font-medium text-blue-100 hover:bg-white/5"
              >
                {item.label}
              </button>
            ))}

            {filteredResults.length === 0 && (
              <p className="px-3 py-3 text-center text-xs text-blue-200/55">
                No matching pages found.
              </p>
            )}
          </div>
        )}
      </div>
    </header>
  );
}

export default Navbar;
