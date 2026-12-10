
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { MotionConfig } from "framer-motion";

import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";

import MainLayout from "./layouts/MainLayout";
import AuthLayout from "./layouts/AuthLayout";

import Login from "./pages/Login";
import Register from "./pages/Register";

import Dashboard from "./pages/Dashboard";
import Shipments from "./pages/Shipments";
import Analyze from "./pages/Analyze";
import History from "./pages/History";
import Help from "./pages/Help";
import ContainerMonitoring from "./pages/ContainerMonitoring";
import OfficerProfile from "./pages/OfficerProfile";
import ShipmentLifecycle from "./pages/ShipmentLifecycle";

function App() {
  return (
    <BrowserRouter>
      <MotionConfig reducedMotion="user">
        <AuthProvider>
          <ToastProvider>
            <Routes>

              {/* PUBLIC AUTHENTICATION PAGES */}
              <Route element={<AuthLayout />}>
                <Route path="/login" element={<Login />} />
                <Route path="/register" element={<Register />} />
              </Route>

              {/* PROTECTED APPLICATION PAGES */}
              <Route element={<MainLayout />}>
                <Route path="/" element={<Dashboard />} />
                <Route path="/dashboard" element={<Dashboard />} />
                <Route path="/shipments" element={<Shipments />} />
                <Route path="/shipments/:id" element={<ShipmentLifecycle />} />
                <Route path="/analyze" element={<Analyze />} />
                <Route path="/history" element={<History />} />
                <Route path="/help" element={<Help />} />
                <Route path="/containers" element={<ContainerMonitoring />} />
                <Route path="/profile" element={<OfficerProfile />} />
              </Route>

              {/* UNKNOWN ROUTES */}
              <Route path="*" element={<Navigate to="/login" replace />} />

            </Routes>
          </ToastProvider>
        </AuthProvider>
      </MotionConfig>
    </BrowserRouter>
  );
}

export default App;
