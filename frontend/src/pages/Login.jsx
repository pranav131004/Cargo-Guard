import {
  ShieldCheck,
  Search,
  FileText,
  User,
  Lock,
  Eye,
  EyeOff,
  ArrowRight,
  Quote,
} from "lucide-react";

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();

  const [showPassword, setShowPassword] = useState(false);

  // Backend auth is email + password, so "Officer ID" below is bound to email.
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(err.message || "Login failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex h-screen w-full overflow-hidden bg-slate-50">

      {/* =====================================================
          LEFT SIDE — 65%
      ====================================================== */}
      <div
        className="relative hidden w-full flex-col justify-between overflow-hidden p-10 text-white lg:flex lg:w-[65%]"
        style={{
          backgroundImage: `
            linear-gradient(
              90deg,
              rgba(3, 24, 55, 0.55) 0%,
              rgba(3, 35, 75, 0.30) 45%,
              rgba(3, 20, 45, 0.20) 100%
            ),
            url("/port-background.jpeg")
          `,
          backgroundSize: "cover",
          backgroundPosition: "center",
        }}
      >

        {/* =================================================
            TOP BRAND
        ================================================== */}
        <div className="relative z-10 flex items-start justify-between">

          {/* LOGO + BRAND */}
          <div className="flex items-center gap-3">

            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-600/25 ring-1 ring-blue-300/50 backdrop-blur-sm">
              <ShieldCheck
                size={30}
                className="text-blue-300"
              />
            </div>

            <div>
              <p className="text-2xl font-bold leading-tight">
                Cargo<span className="text-sky-400">Guard</span>
              </p>

              <p className="text-sm text-blue-100/85">
                Secure Borders&nbsp;&nbsp;Safer Tomorrow
              </p>
            </div>

          </div>


          {/* TOP NAV WORDS */}
          <div className="hidden items-center gap-3 text-xs font-semibold tracking-widest text-blue-100/90 md:flex">

            <span>AI</span>

            <span className="text-blue-300/50">|</span>

            <span>SECURITY</span>

            <span className="text-blue-300/50">|</span>

            <span>EFFICIENCY</span>

          </div>

        </div>


        {/* =================================================
            MAIN LEFT CONTENT
        ================================================== */}
        <div className="relative z-10 max-w-2xl">

          {/* SECTION LABEL */}
          <div className="mb-5 flex items-center gap-3">

            <span className="h-0.5 w-9 bg-sky-400" />

            <span className="text-xs font-bold tracking-widest text-sky-300">
              INTELLIGENT CUSTOMS INSPECTION
            </span>

          </div>


          {/* MAIN HEADING */}
          <h1 className="text-5xl font-extrabold leading-[1.05] xl:text-6xl">

            <span className="text-white">
              Smarter Borders
            </span>

            <br />

            <span className="text-sky-400">
              Safer Tomorrow
            </span>

          </h1>


          {/* DESCRIPTION */}
          <p className="mt-6 max-w-xl text-base leading-7 text-white/90 xl:text-lg">

            AI-assisted X-ray inspection and multimodal risk
            assessment to detect suspicious objects, identify
            declaration mismatches, and support customs officers.

          </p>


          {/* =================================================
              FEATURES
          ================================================== */}
          <div className="mt-8 flex flex-wrap gap-8">

            {/* DETECT */}
            <div className="flex items-center gap-3">

              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 shadow-lg">
                <Search size={20} />
              </div>

              <div>
                <p className="text-sm font-bold">
                  Detect
                </p>

                <p className="text-xs text-blue-100/80">
                  Suspicious Items
                </p>
              </div>

            </div>


            {/* ANALYZE */}
            <div className="flex items-center gap-3">

              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 shadow-lg">
                <FileText size={20} />
              </div>

              <div>
                <p className="text-sm font-bold">
                  Analyze
                </p>

                <p className="text-xs text-blue-100/80">
                  Documents &amp; Data
                </p>
              </div>

            </div>


            {/* ASSIST */}
            <div className="flex items-center gap-3">

              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 shadow-lg">
                <ShieldCheck size={20} />
              </div>

              <div>
                <p className="text-sm font-bold">
                  Assist
                </p>

                <p className="text-xs text-blue-100/80">
                  Customs Officers
                </p>
              </div>

            </div>

          </div>


          {/* =================================================
              QUOTE
          ================================================== */}
          <div className="relative mt-9 max-w-sm rounded-xl border-l-4 border-sky-400 bg-[#082f5f]/80 p-5 shadow-xl backdrop-blur-sm">

            <Quote
              size={15}
              className="mb-1 text-sky-300"
              fill="currentColor"
            />

            <p className="text-lg font-semibold leading-snug">
              "Technology for
              <br />
              safer trade."
            </p>

            <p className="mt-2 text-sm text-blue-200/80">
              — CargoGuard
            </p>

          </div>

        </div>


        {/* =================================================
            LEFT FOOTER
        ================================================== */}
        <div className="relative z-10 text-xs text-blue-100/80">

          © 2026 CargoGuard
          &nbsp;|&nbsp;
          Secure Borders
          &nbsp;|&nbsp;
          Safer Tomorrow

        </div>

      </div>


      {/* =====================================================
          RIGHT SIDE — 35%
      ====================================================== */}
      <div className="relative flex w-full flex-1 items-center justify-center bg-slate-50 px-6 py-8 lg:w-[35%]">

        {/* VERSION */}
        <span className="absolute right-6 top-6 text-xs text-slate-400">
          v1.0.0
        </span>


        {/* =================================================
            LOGIN CARD
        ================================================== */}
        <div className="w-full max-w-[430px] rounded-2xl bg-white p-7 shadow-xl xl:p-8">

          {/* WELCOME */}
          <p className="text-xs font-bold tracking-widest text-blue-600">
            WELCOME TO CARGOGUARD
          </p>


          {/* TITLE */}
          <h2 className="mt-2 text-3xl font-extrabold leading-tight text-slate-900">
            Customs Officer Login
          </h2>


          {/* SUBTITLE */}
          <p className="mt-2 text-sm text-slate-500">
            Sign in to access the inspection dashboard
          </p>

          <form onSubmit={handleSubmit}>

            {/* =================================================
                OFFICER ID (bound to email — backend logs in via email)
            ================================================== */}
            <div className="mt-7">

              <label className="mb-2 block text-sm font-bold text-slate-800">
                Officer Email
              </label>

              <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3.5 transition focus-within:border-blue-500 focus-within:bg-white focus-within:ring-4 focus-within:ring-blue-100">

                <User
                  size={18}
                  className="shrink-0 text-slate-400"
                />

                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Enter your registered email"
                  className="w-full bg-transparent text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none"
                />

              </div>

            </div>


            {/* =================================================
                PASSWORD
            ================================================== */}
            <div className="mt-5">

              <label className="mb-2 block text-sm font-bold text-slate-800">
                Password
              </label>

              <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3.5 transition focus-within:border-blue-500 focus-within:bg-white focus-within:ring-4 focus-within:ring-blue-100">

                <Lock
                  size={18}
                  className="shrink-0 text-slate-400"
                />

                <input
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  className="w-full bg-transparent text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none"
                />

                <button
                  type="button"
                  aria-label="Toggle password visibility"
                  onClick={() => setShowPassword(!showPassword)}
                  className="text-slate-400 transition hover:text-blue-600"
                >

                  {showPassword ? (
                    <EyeOff size={18} />
                  ) : (
                    <Eye size={18} />
                  )}

                </button>

              </div>

            </div>


            {/* =================================================
                REMEMBER + FORGOT PASSWORD
                (visual only — no backend support for either yet)
            ================================================== */}
            <div className="mt-4 flex items-center justify-between">

              <label className="flex items-center gap-2 text-sm text-slate-600">

                <input
                  type="checkbox"
                  className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />

                Remember me

              </label>


              <button
                type="button"
                className="text-sm font-semibold text-blue-600 transition hover:text-blue-700"
              >
                Forgot password?
              </button>

            </div>

            {error && (
              <div className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
                {error}
              </div>
            )}


            {/* =================================================
                SIGN IN BUTTON
            ================================================== */}
            <button
              type="submit"
              disabled={submitting}
              className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-blue-700 py-3.5 font-bold text-white shadow-md transition hover:bg-blue-800 hover:shadow-lg disabled:opacity-60"
            >

              {submitting ? "Signing in..." : "Sign In"}

              <ArrowRight size={18} />

            </button>

          </form>


          {/* DIVIDER */}
          <div className="my-6 border-t border-slate-100" />


          {/* =================================================
              SECURE ACCESS
          ================================================== */}
          <div className="flex items-start gap-3 rounded-xl bg-blue-50 p-4">

            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-white">

              <ShieldCheck size={18} />

            </div>

            <div>

              <p className="text-sm font-bold text-slate-800">
                Secure Access
              </p>

              <p className="mt-1 text-xs leading-relaxed text-slate-500">

                Authorized customs officers only.
                All inspection activities are logged
                for security and audit purposes.

              </p>

            </div>

          </div>

        </div>


        {/* =================================================
            RIGHT FOOTER
        ================================================== */}
        <p className="absolute bottom-6 right-6 text-xs text-slate-400">
          AI Powered Customs Inspection System
        </p>

      </div>

    </div>
  );
}

export default LoginPage;