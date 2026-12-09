
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ShieldCheck,
  ScanSearch,
  FileText,
  Container,
  Mail,
  Lock,
  Eye,
  EyeOff,
  ArrowRight,
  Loader2,
  AlertCircle,
} from "lucide-react";

import { useAuth } from "../context/AuthContext";
import CargoImage from "../components/ui/CargoImage";
import { IMAGES } from "../utils/constants";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const FEATURES = [
  { icon: ScanSearch, title: "Detect", text: "Suspicious objects in X-ray images" },
  { icon: FileText, title: "Verify", text: "Declared cargo against scan results" },
  { icon: Container, title: "Monitor", text: "Container sensor and digital-twin data" },
];

function LoginPage() {
  const { login, sessionExpired, serverUnreachable } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const registered = location.state?.registered;
  const registeredEmail = location.state?.email || "";

  const [email, setEmail] = useState(registeredEmail);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [touched, setTouched] = useState({
    email: false,
    password: false,
  });

  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const emailError = !email.trim()
    ? "Email is required"
    : !EMAIL_RE.test(email.trim())
      ? "Enter a valid email address"
      : null;

  const passwordError = !password
    ? "Password is required"
    : null;

  async function handleSubmit(event) {
    event.preventDefault();

    setTouched({ email: true, password: true });
    setError("");

    if (emailError || passwordError) return;

    setSubmitting(true);

    try {
      await login(email.trim().toLowerCase(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message || "Login failed. Check your credentials.");
    } finally {
      setSubmitting(false);
    }
  }

  const fieldClass = (hasError) =>
    `flex items-center gap-3 rounded-xl border bg-slate-50 px-4 py-3.5 transition focus-within:bg-white focus-within:ring-4 ${
      hasError
        ? "border-red-400 focus-within:border-red-400 focus-within:ring-red-100"
        : "border-slate-200 focus-within:border-cyan-500 focus-within:ring-cyan-100"
    }`;

  // Force readable text even when Chrome autofills saved credentials.
  const inputStyle = {
    color: "#334155",
    WebkitTextFillColor: "#334155",
    caretColor: "#075985",
    backgroundColor: "transparent",
    opacity: 1,
  };

  return (
    <div className="flex min-h-screen w-full bg-cg-bg lg:h-screen lg:overflow-hidden">

      {/* FIX INPUT AUTOFILL COLORS */}
      <style>{`
        #email,
        #password {
          color: #334155 !important;
          -webkit-text-fill-color: #334155 !important;
          caret-color: #075985 !important;
          opacity: 1 !important;
        }

        #email:-webkit-autofill,
        #email:-webkit-autofill:hover,
        #email:-webkit-autofill:focus,
        #password:-webkit-autofill,
        #password:-webkit-autofill:hover,
        #password:-webkit-autofill:focus {
          -webkit-text-fill-color: #334155 !important;
          caret-color: #075985 !important;
          box-shadow: 0 0 0 1000px #f8fafc inset !important;
          transition: background-color 99999s ease-out;
        }

        #email::placeholder,
        #password::placeholder {
          color: #94a3b8 !important;
          -webkit-text-fill-color: #94a3b8 !important;
          opacity: 1;
        }
      `}</style>

      {/* LEFT BRAND PANEL */}
      <CargoImage
        urls={IMAGES.loginHero}
        overlay="bg-gradient-to-br from-cg-deep/90 via-cg-navy/70 to-cg-ocean/40"
        className="hidden flex-col justify-between p-10 text-white lg:flex lg:w-[62%]"
        label="Container terminal with gantry cranes"
      >
        <div className="relative z-10 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-cg-cyan/15 ring-1 ring-cg-cyan/40">
            <ShieldCheck size={28} className="text-cg-cyan" />
          </div>

          <div>
            <p className="text-2xl font-bold leading-tight">
              Cargo<span className="text-cg-cyan">Guard</span>
            </p>
            <p className="text-sm text-blue-100/80">
              AI-Driven Cargo Inspection System
            </p>
          </div>
        </div>

        <motion.div
          className="relative z-10 max-w-2xl"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
        >
          <div className="mb-5 flex items-center gap-3">
            <span className="h-0.5 w-9 bg-cg-cyan" />
            <span className="text-xs font-bold tracking-widest text-cyan-200">
              MARITIME CARGO INSPECTION
            </span>
          </div>

          <h1 className="text-5xl font-extrabold leading-[1.08] xl:text-6xl">
            Inspect smarter.
            <br />
            <span className="text-cg-cyan">Clear containers faster.</span>
          </h1>

          <p className="mt-6 max-w-xl text-base leading-7 text-white/90 xl:text-lg">
            CargoGuard helps port inspection officers find suspicious or
            undeclared objects in shipping containers using X-ray analysis,
            declared-cargo checks and container monitoring.
          </p>

          <div className="mt-8 grid max-w-xl grid-cols-1 gap-4 sm:grid-cols-3">
            {FEATURES.map((feature) => {
              const Icon = feature.icon;

              return (
                <div
                  key={feature.title}
                  className="rounded-xl bg-white/10 p-4 ring-1 ring-white/15 backdrop-blur-sm"
                >
                  <Icon size={20} className="text-cg-cyan" />
                  <p className="mt-2 text-sm font-bold">{feature.title}</p>
                  <p className="mt-0.5 text-xs leading-snug text-blue-100/80">
                    {feature.text}
                  </p>
                </div>
              );
            })}
          </div>
        </motion.div>

        <p className="relative z-10 text-xs text-blue-100/70">
          © 2026 CargoGuard · Authorized personnel only
        </p>
      </CargoImage>

      {/* RIGHT LOGIN FORM */}
      <div className="relative flex w-full flex-1 flex-col items-center justify-center px-5 py-8 sm:px-8">

        <div className="mb-8 flex items-center gap-3 lg:hidden">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-cg-navy text-cg-cyan">
            <ShieldCheck size={24} />
          </div>

          <div>
            <p className="text-xl font-bold leading-tight text-cg-navy">
              CargoGuard
            </p>
            <p className="text-xs text-slate-500">
              AI-Driven Cargo Inspection
            </p>
          </div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="w-full max-w-[430px] rounded-2xl bg-white p-7 shadow-xl ring-1 ring-slate-100 xl:p-8"
        >
          <p className="text-xs font-bold tracking-widest text-cg-ocean">
            OFFICER SIGN IN
          </p>

          <h2 className="mt-2 text-3xl font-extrabold leading-tight text-slate-900">
            Welcome back
          </h2>

          <p className="mt-2 text-sm text-slate-500">
            Sign in to access the inspection dashboard.
          </p>

          {/* REGISTRATION SUCCESS MESSAGE */}
          {registered && (
            <div
              role="status"
              className="mt-5 rounded-lg border border-green-200 bg-green-50 px-3 py-3 text-sm text-green-800"
            >
              Account created successfully. Please sign in with your new
              email and password.
            </div>
          )}

          {/* SESSION EXPIRED MESSAGE */}
          {sessionExpired && !error && (
            <div
              role="status"
              className="mt-5 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800"
            >
              Your session has expired. Please sign in again.
            </div>
          )}

          {/* SERVER UNREACHABLE ON SESSION RESTORE */}
          {serverUnreachable && !sessionExpired && !error && (
            <div
              role="status"
              className="mt-5 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
            >
              Cannot reach the CargoGuard server. Check that the backend is
              running, then refresh this page to continue your session.
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate>

            {/* EMAIL */}
            <div className="mt-6">
              <label
                htmlFor="email"
                className="mb-2 block text-sm font-bold text-slate-800"
              >
                Officer email
              </label>

              <div className={fieldClass(touched.email && emailError)}>
                <Mail size={18} className="shrink-0 text-slate-400" />

                <input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="username"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  onBlur={() =>
                    setTouched((previous) => ({
                      ...previous,
                      email: true,
                    }))
                  }
                  placeholder="officer@example.com"
                  aria-invalid={!!(touched.email && emailError)}
                  className="w-full min-w-0 border-0 bg-transparent text-sm font-medium text-slate-700 outline-none placeholder:text-slate-400 focus:ring-0"
                  style={inputStyle}
                />
              </div>

              {touched.email && emailError && (
                <p className="mt-1.5 text-xs text-red-600">
                  {emailError}
                </p>
              )}
            </div>

            {/* PASSWORD */}
            <div className="mt-5">
              <label
                htmlFor="password"
                className="mb-2 block text-sm font-bold text-slate-800"
              >
                Password
              </label>

              <div className={fieldClass(touched.password && passwordError)}>
                <Lock size={18} className="shrink-0 text-slate-400" />

                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  onBlur={() =>
                    setTouched((previous) => ({
                      ...previous,
                      password: true,
                    }))
                  }
                  placeholder="Enter your password"
                  aria-invalid={!!(touched.password && passwordError)}
                  className="w-full min-w-0 border-0 bg-transparent text-sm font-medium text-slate-700 outline-none placeholder:text-slate-400 focus:ring-0"
                  style={inputStyle}
                />

                <button
                  type="button"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((value) => !value)}
                  className="shrink-0 text-slate-400 transition hover:text-cg-ocean"
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>

              {touched.password && passwordError && (
                <p className="mt-1.5 text-xs text-red-600">
                  {passwordError}
                </p>
              )}
            </div>

            {/* LOGIN ERROR */}
            {error && (
              <div
                role="alert"
                className="mt-5 flex items-start gap-2 rounded-lg border border-red-100 bg-red-50 px-3 py-2.5 text-sm text-red-700"
              >
                <AlertCircle size={16} className="mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {/* SIGN IN BUTTON */}
            <motion.button
              whileTap={{ scale: 0.98 }}
              type="submit"
              disabled={submitting}
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-cg-ocean py-3.5 font-bold text-white shadow-md transition hover:bg-cg-navy hover:shadow-lg disabled:cursor-not-allowed disabled:opacity-70"
            >
              {submitting ? (
                <>
                  <Loader2 size={18} className="animate-spin" />
                  Signing in...
                </>
              ) : (
                <>
                  Sign In
                  <ArrowRight size={18} />
                </>
              )}
            </motion.button>
          </form>

          <div className="my-6 border-t border-slate-100" />

          {/* CREATE ACCOUNT LINK */}
          <p className="text-center text-sm text-slate-600">
            Don't have an account?{" "}
            <Link
              to="/register"
              className="font-bold text-cg-ocean transition hover:text-cg-navy hover:underline"
            >
              Create account
            </Link>
          </p>

          {/* LIGHT CARGOGUARD SECURE ACCESS PANEL */}
          <div className="mt-6 flex items-start gap-3 rounded-xl border border-blue-100 bg-gradient-to-r from-blue-50 to-cyan-50 p-4">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-blue-100 bg-white shadow-sm">
              <ShieldCheck size={20} className="text-cg-ocean" />
            </div>

            <div>
              <p className="text-sm font-bold text-slate-800">
                Secure access
              </p>

              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Authorized inspection officers only. Passwords are verified
                securely by the CargoGuard backend.
              </p>

              <div className="mt-2 flex items-center gap-1.5">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                  Protected by CargoGuard
                </span>
              </div>
            </div>
          </div>

        </motion.div>
      </div>
    </div>
  );
}

export default LoginPage;
