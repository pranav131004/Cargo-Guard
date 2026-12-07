
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ShieldCheck,
  UserRound,
  Mail,
  Lock,
  Eye,
  EyeOff,
  ArrowRight,
  Loader2,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";

import { register as registerApi } from "../services/api";
import CargoImage from "../components/ui/CargoImage";
import { IMAGES } from "../utils/constants";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function Register() {
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [touched, setTouched] = useState({});
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const nameError = !fullName.trim()
    ? "Full name is required"
    : fullName.trim().length < 3
      ? "Name must contain at least 3 characters"
      : !/^[\p{L}\s.'-]+$/u.test(fullName.trim())
        ? "Enter a valid name"
        : null;

  const emailError = !email.trim()
    ? "Email is required"
    : !EMAIL_RE.test(email.trim())
      ? "Enter a valid email address"
      : null;

  const passwordError = !password
    ? "Password is required"
    : password.length < 8
      ? "Password must contain at least 8 characters"
      : !/[A-Z]/.test(password)
        ? "Include at least one uppercase letter"
        : !/[a-z]/.test(password)
          ? "Include at least one lowercase letter"
          : !/[0-9]/.test(password)
            ? "Include at least one number"
            : !/[^A-Za-z0-9]/.test(password)
              ? "Include at least one special character"
              : null;

  const confirmError = !confirmPassword
    ? "Please confirm your password"
    : password !== confirmPassword
      ? "Passwords do not match"
      : null;

  const errors = {
    fullName: nameError,
    email: emailError,
    password: passwordError,
    confirmPassword: confirmError,
  };

  const fieldClass = (hasError) =>
    `flex items-center gap-3 rounded-xl border bg-slate-50 px-4 py-3.5 transition focus-within:bg-white focus-within:ring-4 ${
      hasError
        ? "border-red-400 focus-within:border-red-400 focus-within:ring-red-100"
        : "border-slate-200 focus-within:border-cyan-500 focus-within:ring-cyan-100"
    }`;

  // Keep entered text readable, including browser-autofilled values.
  const inputStyle = {
    color: "#334155",
    WebkitTextFillColor: "#334155",
    caretColor: "#075985",
    backgroundColor: "transparent",
    opacity: 1,
  };

  const markTouched = (field) => {
    setTouched((previous) => ({ ...previous, [field]: true }));
  };

  async function handleSubmit(event) {
    event.preventDefault();

    setTouched({
      fullName: true,
      email: true,
      password: true,
      confirmPassword: true,
    });

    setError("");

    if (Object.values(errors).some(Boolean)) return;

    setSubmitting(true);

    try {
      await registerApi(
        fullName.trim(),
        email.trim().toLowerCase(),
        password
      );

      navigate("/login", {
        replace: true,
        state: {
          registered: true,
          email: email.trim().toLowerCase(),
        },
      });
    } catch (err) {
      setError(err.message || "Account registration failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen w-full bg-cg-bg lg:h-screen lg:overflow-hidden">
      <style>{`
        #fullName,
        #email,
        #password,
        #confirmPassword {
          color: #334155 !important;
          -webkit-text-fill-color: #334155 !important;
          caret-color: #075985 !important;
          opacity: 1 !important;
        }

        #fullName:-webkit-autofill,
        #email:-webkit-autofill,
        #password:-webkit-autofill,
        #confirmPassword:-webkit-autofill,
        #fullName:-webkit-autofill:hover,
        #email:-webkit-autofill:hover,
        #password:-webkit-autofill:hover,
        #confirmPassword:-webkit-autofill:hover,
        #fullName:-webkit-autofill:focus,
        #email:-webkit-autofill:focus,
        #password:-webkit-autofill:focus,
        #confirmPassword:-webkit-autofill:focus {
          -webkit-text-fill-color: #334155 !important;
          caret-color: #075985 !important;
          box-shadow: 0 0 0 1000px #f8fafc inset !important;
          transition: background-color 99999s ease-out;
        }

        #fullName::placeholder,
        #email::placeholder,
        #password::placeholder,
        #confirmPassword::placeholder {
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
        label="Cargo containers at a shipping port"
      >
        <div className="relative z-10 flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-cg-cyan/15 ring-1 ring-cg-cyan/40">
            <ShieldCheck size={28} className="text-cg-cyan" />
          </div>

          <div>
            <p className="text-2xl font-bold">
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
          <p className="mb-5 text-xs font-bold tracking-[0.2em] text-cyan-200">
            SECURE PORT OPERATIONS
          </p>

          <h1 className="text-5xl font-extrabold leading-tight xl:text-6xl">
            Join the smarter
            <br />
            <span className="text-cg-cyan">
              cargo inspection system.
            </span>
          </h1>

          <p className="mt-6 max-w-xl text-lg leading-8 text-white/85">
            Create your officer account to access cargo inspection,
            shipment verification and smart container monitoring.
          </p>
        </motion.div>

        <p className="relative z-10 text-xs text-blue-100/70">
          © 2026 CargoGuard · Authorized personnel only
        </p>
      </CargoImage>

      {/* RIGHT REGISTER FORM */}
      <div className="flex w-full flex-1 items-center justify-center overflow-y-auto px-5 py-8 sm:px-8">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35 }}
          className="w-full max-w-[450px] rounded-2xl bg-white p-7 shadow-xl ring-1 ring-slate-100 xl:p-8"
        >
          <div className="mb-6 flex items-center gap-3 lg:hidden">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-cg-navy text-cg-cyan">
              <ShieldCheck size={24} />
            </div>
            <div>
              <p className="text-xl font-bold text-cg-navy">CargoGuard</p>
              <p className="text-xs text-slate-500">
                AI-Driven Cargo Inspection
              </p>
            </div>
          </div>

          <p className="text-xs font-bold tracking-widest text-cg-ocean">
            OFFICER REGISTRATION
          </p>

          <h2 className="mt-2 text-3xl font-extrabold text-slate-900">
            Create your account
          </h2>

          <p className="mt-2 text-sm text-slate-500">
            Enter your details to register as a CargoGuard officer.
          </p>

          <form onSubmit={handleSubmit} noValidate>
            {/* FULL NAME */}
            <div className="mt-6">
              <label
                htmlFor="fullName"
                className="mb-2 block text-sm font-bold text-slate-800"
              >
                Full name
              </label>

              <div className={fieldClass(touched.fullName && nameError)}>
                <UserRound size={18} className="shrink-0 text-slate-400" />

                <input
                  id="fullName"
                  name="name"
                  type="text"
                  autoComplete="name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  onBlur={() => markTouched("fullName")}
                  placeholder="Enter your full name"
                  className="w-full min-w-0 border-0 bg-transparent text-sm font-medium text-slate-700 outline-none placeholder:text-slate-400 focus:ring-0"
                  style={inputStyle}
                />
              </div>

              {touched.fullName && nameError && (
                <p className="mt-1.5 text-xs text-red-600">{nameError}</p>
              )}
            </div>

            {/* EMAIL */}
            <div className="mt-4">
              <label
                htmlFor="email"
                className="mb-2 block text-sm font-bold text-slate-800"
              >
                Email address
              </label>

              <div className={fieldClass(touched.email && emailError)}>
                <Mail size={18} className="shrink-0 text-slate-400" />

                <input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  onBlur={() => markTouched("email")}
                  placeholder="officer@example.com"
                  className="w-full min-w-0 border-0 bg-transparent text-sm font-medium text-slate-700 outline-none placeholder:text-slate-400 focus:ring-0"
                  style={inputStyle}
                />
              </div>

              {touched.email && emailError && (
                <p className="mt-1.5 text-xs text-red-600">{emailError}</p>
              )}
            </div>

            {/* PASSWORD */}
            <div className="mt-4">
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
                  name="new-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onBlur={() => markTouched("password")}
                  placeholder="Create a strong password"
                  className="w-full min-w-0 border-0 bg-transparent text-sm font-medium text-slate-700 outline-none placeholder:text-slate-400 focus:ring-0"
                  style={inputStyle}
                />

                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="shrink-0 text-slate-400 hover:text-cg-ocean"
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>

              {touched.password && passwordError && (
                <p className="mt-1.5 text-xs text-red-600">{passwordError}</p>
              )}

              <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
                Minimum 8 characters, including uppercase, lowercase,
                number and special character.
              </p>
            </div>

            {/* CONFIRM PASSWORD */}
            <div className="mt-4">
              <label
                htmlFor="confirmPassword"
                className="mb-2 block text-sm font-bold text-slate-800"
              >
                Confirm password
              </label>

              <div className={fieldClass(touched.confirmPassword && confirmError)}>
                <Lock size={18} className="shrink-0 text-slate-400" />

                <input
                  id="confirmPassword"
                  name="confirm-password"
                  type={showConfirmPassword ? "text" : "password"}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  onBlur={() => markTouched("confirmPassword")}
                  placeholder="Re-enter your password"
                  className="w-full min-w-0 border-0 bg-transparent text-sm font-medium text-slate-700 outline-none placeholder:text-slate-400 focus:ring-0"
                  style={inputStyle}
                />

                <button
                  type="button"
                  onClick={() => setShowConfirmPassword((value) => !value)}
                  aria-label={showConfirmPassword ? "Hide password" : "Show password"}
                  className="shrink-0 text-slate-400 hover:text-cg-ocean"
                >
                  {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>

              {touched.confirmPassword && confirmError && (
                <p className="mt-1.5 text-xs text-red-600">{confirmError}</p>
              )}
            </div>

            {/* REGISTRATION ERROR */}
            {error && (
              <div
                role="alert"
                className="mt-5 flex items-start gap-2 rounded-lg border border-red-100 bg-red-50 px-3 py-2.5 text-sm text-red-700"
              >
                <AlertCircle size={16} className="mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {/* CREATE ACCOUNT BUTTON */}
            <motion.button
              whileTap={{ scale: 0.98 }}
              type="submit"
              disabled={submitting}
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-cg-ocean py-3.5 font-bold text-white shadow-md transition hover:bg-cg-navy disabled:cursor-not-allowed disabled:opacity-70"
            >
              {submitting ? (
                <>
                  <Loader2 size={18} className="animate-spin" />
                  Creating account...
                </>
              ) : (
                <>
                  Create Account
                  <ArrowRight size={18} />
                </>
              )}
            </motion.button>
          </form>

          <div className="my-6 border-t border-slate-100" />

          <p className="text-center text-sm text-slate-600">
            Already have an account?{" "}
            <Link
              to="/login"
              className="font-bold text-cg-ocean hover:underline"
            >
              Sign in
            </Link>
          </p>

          {/* LIGHT THEMED SECURITY PANEL */}
          <div className="mt-5 flex items-start gap-3 rounded-xl border border-blue-100 bg-gradient-to-r from-blue-50 to-cyan-50 p-4">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-blue-100 bg-white shadow-sm">
              <CheckCircle2 size={18} className="text-cg-ocean" />
            </div>

            <div>
              <p className="text-sm font-bold text-slate-800">
                Your account security
              </p>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Your password is securely hashed by the backend. It is never
                stored as plain text.
              </p>
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  );
}

export default Register;
