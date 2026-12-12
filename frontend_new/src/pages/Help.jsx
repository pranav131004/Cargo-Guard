
import { Link } from "react-router-dom";
import {
  HelpCircle,
  PackageSearch,
  ScanSearch,
  Gavel,
  Container,
  ShieldCheck,
  ArrowRight,
  Info,
} from "lucide-react";

import { PageHeader, Card } from "../components/ui/Card";

const STEPS = [
  {
    icon: Container,
    number: "01",
    title: "Receive the container",
    text: "Containers lists every registered container with its ESP32 device, live status (online, stale, offline), last reading, door state and location. Register a new container there, then link its device and shipment on its Smart Container page.",
    to: "/containers",
    cta: "Go to Containers",
  },
  {
    icon: PackageSearch,
    number: "02",
    title: "Start the inspection",
    text: "Analyze X-ray guides you step by step. Pick the container: its active shipment (the inspection case) is found automatically. Upload the invoice once; it is read by OCR + Gemini and reused for every scan.",
    to: "/analyze",
    cta: "Go to Analyze X-ray",
  },
  {
    icon: ScanSearch,
    number: "03",
    title: "Origin X-ray, transport, destination X-ray",
    text: "Upload the origin X-ray before departure. Sensor readings and events are recorded during transport. On arrival, upload the destination X-ray: both YOLO models run again and it is compared with the origin X-ray (object differences and SSIM).",
    to: "/inspections",
    cta: "View inspection cases",
  },
  {
    icon: Gavel,
    number: "04",
    title: "Review the combined result and decide",
    text: "Inspection Results explains the verdict: both models, invoice matching, image comparison, container events and every factor behind it. The officer records the final decision, and the report can be printed or saved as PDF.",
    to: "/history",
    cta: "View Inspection History",
  },
];

function Help() {
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        icon={HelpCircle}
        title="Help & User Guide"
        subtitle="Learn how to use CargoGuard for cargo inspection and container monitoring."
      />

      <div className="relative overflow-hidden rounded-2xl border border-cyan-400/20 bg-gradient-to-r from-[#071b32] via-[#0b2b4b] to-[#10466a] p-6 md:p-8">
        <div className="pointer-events-none absolute -right-10 -top-16 h-56 w-56 rounded-full bg-cyan-400/10 blur-3xl" />

        <div className="relative flex flex-col gap-4 md:flex-row md:items-center">
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-cyan-300/20 bg-cyan-300/10 text-cyan-300">
            <ShieldCheck size={30} />
          </div>

          <div>
            <p className="text-xs font-bold uppercase tracking-[0.2em] text-cyan-300">
              CargoGuard Guide
            </p>
            <h2 className="mt-1 text-xl font-bold text-white md:text-2xl">
              AI-Assisted Cargo Inspection
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-300">
              Follow these steps to register shipments, analyze cargo X-ray
              images, record inspection decisions and monitor containers.
            </p>
          </div>
        </div>
      </div>

      <div className="space-y-4">
        {STEPS.map((step) => {
          const Icon = step.icon;

          return (
            <Card key={step.number} className="group flex gap-4 md:gap-5">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-cyan-400/20 bg-cyan-400/10 text-cyan-300 transition group-hover:bg-cyan-400/20">
                <Icon size={22} />
              </div>

              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold tracking-wider text-cyan-400">
                    STEP {step.number}
                  </span>
                </div>

                <h2 className="mt-1 font-bold text-slate-100">
                  {step.title}
                </h2>

                <p className="mt-2 text-sm leading-6 text-slate-400">
                  {step.text}
                </p>

                <Link
                  to={step.to}
                  className="mt-3 inline-flex items-center gap-2 text-sm font-semibold text-cyan-300 transition hover:gap-3 hover:text-cyan-200"
                >
                  {step.cta}
                  <ArrowRight size={15} />
                </Link>
              </div>
            </Card>
          );
        })}
      </div>

      <div className="rounded-2xl border border-amber-400/20 bg-amber-400/5 p-5 md:p-6">
        <div className="flex items-start gap-3">
          <Info size={22} className="mt-0.5 shrink-0 text-amber-300" />

          <div>
            <h2 className="font-bold text-amber-200">
              Current system limitations
            </h2>

            <p className="mt-1 text-sm leading-6 text-slate-400">
              Keep these limits in mind when reading results.
            </p>

            <ul className="mt-4 list-disc space-y-2 pl-5 text-sm leading-6 text-slate-300">
              <li>
                Model 1 (OPIXray) detects five prohibited classes: folding, multi-tool, straight and
                utility knives, and scissors. Model 2 (LDXray) detects six general cargo classes:
                mobile phone, power bank, laptop, tablet, liquid container and non-metallic lighter.
                Other goods cannot be confirmed from the X-ray, and &ldquo;not detected&rdquo; is not proof
                that an item is absent.
              </li>
              <li>
                Invoice reading uses OCR and Gemini and can take 30 to 45 seconds. If Gemini is busy
                and the invoice fails, you can retry or continue; missing evidence is reported.
              </li>
              <li>
                The per-scan risk score comes from Model 1. The combined verdict also weighs object
                differences, invoice matching, SSIM and container events; SSIM or sensor events alone
                never make a shipment suspicious, and missing sensor data is never treated as suspicious.
              </li>
              <li>
                Explainability shows Shapley contributions to the per-scan risk score. Image-level SHAP
                (pixel heat maps) is not connected yet.
              </li>
              <li>
                Location is shown as coordinates from the GPS module; there is no live map, and no GPS
                route-deviation events yet.
              </li>
              <li>
                Readings labelled simulated are test data, not readings from live hardware.
              </li>
            </ul>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-700 bg-slate-900/60 p-5 text-center">
        <p className="text-sm font-semibold text-slate-200">
          Remember: AI assists the inspection process.
        </p>
        <p className="mt-1 text-sm text-slate-400">
          The authorized customs officer is responsible for the final
          inspection decision.
        </p>
      </div>
    </div>
  );
}

export default Help;
