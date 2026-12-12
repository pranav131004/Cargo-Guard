
import { BrowserRouter, Routes, Route, Navigate, useParams } from "react-router-dom";
import { MotionConfig } from "framer-motion";

import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";

import MainLayout from "./layouts/MainLayout";
import AuthLayout from "./layouts/AuthLayout";

import Login from "./pages/Login";
import Register from "./pages/Register";

import Dashboard from "./pages/Dashboard";
import Containers from "./pages/Containers";
import Inspections from "./pages/Inspections";
import Analyze from "./pages/Analyze";
import History from "./pages/History";
import Help from "./pages/Help";
import ContainerMonitoring from "./pages/ContainerMonitoring";
import OfficerProfile from "./pages/OfficerProfile";
import InspectionResults from "./pages/InspectionResults";

// Old /shipments/:id links open the same inspection case
function LegacyShipmentRedirect() {
  const { id } = useParams();
  return <Navigate to={`/inspections/${id}`} replace />;
}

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
                <Route path="/containers" element={<Containers />} />
                <Route path="/containers/:id" element={<ContainerMonitoring />} />
                <Route path="/smart-container" element={<ContainerMonitoring />} />
                <Route path="/inspections" element={<Inspections />} />
                <Route path="/inspections/:id" element={<InspectionResults />} />
                <Route path="/analyze" element={<Analyze />} />
                <Route path="/history" element={<History />} />
                <Route path="/help" element={<Help />} />
                {/* Old addresses: shipments are inspection cases now */}
                <Route path="/shipments" element={<Navigate to="/inspections" replace />} />
                <Route path="/shipments/:id" element={<LegacyShipmentRedirect />} />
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
