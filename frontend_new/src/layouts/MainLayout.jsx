
import { useState, useEffect } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import Sidebar from "../components/Sidebar";
import Navbar from "../components/Navbar";
import PageTransition from "../components/ui/PageTransition";
import { useAuth } from "../context/AuthContext";

function MainLayout() {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();

  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem("sidebarCollapsed") === "true";
    } catch {
      return false;
    }
  });

  const [mobileOpen, setMobileOpen] = useState(false);

  // Close mobile sidebar whenever the route changes
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const toggleSidebar = () => {
    setSidebarCollapsed((previous) => {
      const next = !previous;

      try {
        localStorage.setItem("sidebarCollapsed", String(next));
      } catch {
        // Ignore unavailable local storage.
      }

      return next;
    });
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#061426] text-cyan-400">
        Loading CargoGuard...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  return (
    <div className="relative min-h-screen bg-[#061426] text-white print:bg-white">

      {/* FIXED FULL-SCREEN CARGO SHIP BACKGROUND */}
      <div
        className="pointer-events-none fixed inset-0 z-0 overflow-hidden print:hidden"
        aria-hidden="true"
      >
        <img
          src="/cargo-ship-bg.png"
          alt=""
          draggable="false"
          className="absolute inset-0 h-full w-full object-cover object-center"
          style={{
            imageRendering: "auto",
            filter: "none",
          }}
        />
      </div>

      {/* DARK OVERLAY - IMPROVES TEXT VISIBILITY */}
      <div
        className="pointer-events-none fixed inset-0 z-0 bg-[#031225]/55 print:hidden"
        aria-hidden="true"
      />

      {/* NAVY GRADIENT */}
      <div
        className="pointer-events-none fixed inset-0 z-0 bg-gradient-to-b from-[#041426]/35 via-[#041426]/20 to-[#041426]/45 print:hidden"
        aria-hidden="true"
      />

      {/* APPLICATION LAYOUT */}
      <div className="relative z-10 flex min-h-screen">

        <div className="contents print:hidden">
        <Sidebar
          collapsed={sidebarCollapsed}
          onToggleCollapse={toggleSidebar}
          mobileOpen={mobileOpen}
          onCloseMobile={() => setMobileOpen(false)}
        />
        </div>

        <div className="flex min-h-screen min-w-0 flex-1 flex-col">

          <div className="print:hidden">
            <Navbar onOpenMenu={() => setMobileOpen(true)} />
          </div>

          <main className="relative min-h-0 flex-1 p-4 sm:p-6 lg:p-8">
            <PageTransition>
              <Outlet />
            </PageTransition>
          </main>

        </div>
      </div>
    </div>
  );
}

export default MainLayout;
