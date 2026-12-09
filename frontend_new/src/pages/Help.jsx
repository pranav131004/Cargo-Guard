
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
    icon: PackageSearch,
    number: "01",
    title: "Register or select a shipment",
    text: "Open Shipments to register declared cargo details such as category, contents, weight and value, or select an existing shipment.",
    to: "/shipments",
    cta: "Go to Shipments",
  },
  {
    icon: ScanSearch,
    number: "02",
    title: "Upload the cargo X-ray",
    text: "Open X-ray Analysis, select the shipment and upload its primary X-ray image. Invoice and reference X-ray uploads are optional.",
    to: "/analyze",
    cta: "Go to X-ray Analysis",
  },
  {
    icon: Gavel,
    number: "03",
    title: "Review results and make the final decision",
    text: "Review detected objects and the risk assessment. The AI provides recommendations, but the customs officer makes the final decision and can add notes to the audit trail.",
    to: "/history",
    cta: "View Inspection History",
  },
  {
    icon: Container,
    number: "04",
    title: "Monitor smart containers",
    text: "Smart Containers displays available sensor readings, IoT device status, shipment information and digital-twin state.",
    to: "/containers",
    cta: "Go to Smart Containers",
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
                The X-ray detector (YOLOv8, trained on OPIXray) recognises five
                classes only: folding, multi-tool, straight and utility knives,
                and scissors. Other goods cannot be confirmed from the scan.
              </li>
              <li>
                Invoice reading uses OCR and Gemini and can take 30 to 45
                seconds. Gemini is sometimes busy; if the invoice fails, the
                X-ray analysis still runs.
              </li>
              <li>
                SSIM and invoice matching are supporting evidence. They do not
                change the risk score or verdict.
              </li>
              <li>
                Container location is displayed as coordinates; a live
                tracking map is not currently available.
              </li>
              <li>
                Smart container readings labelled simulated are not readings
                from live hardware devices.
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
