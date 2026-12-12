import { LogOut, Mail, ShieldCheck, UserRound, KeyRound } from "lucide-react";

import { useAuth } from "../context/AuthContext";
import { Button, Card, PageHeader, SectionHeader } from "../components/ui/Card";
import { Badge } from "../components/ui/Badge";
import { humanize } from "../utils/helpers";

// Shows only what the backend stores for the signed-in officer
// (GET /auth/me: id, full_name, email, role). Nothing is kept in the browser.
function Row({ icon: Icon, label, children }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-slate-700 bg-slate-950/50 p-4">
      <Icon size={18} className="mt-0.5 shrink-0 text-cyan-300" />
      <div className="min-w-0">
        <p className="text-sm text-slate-400">{label}</p>
        <div className="mt-1 break-words font-semibold text-slate-100">{children}</div>
      </div>
    </div>
  );
}

function OfficerProfile() {
  const { officer, logout } = useAuth();

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader icon={UserRound} title="Officer profile" subtitle="Your CargoGuard account" />

      <Card>
        <SectionHeader icon={ShieldCheck} title="Account" subtitle="Stored in your CargoGuard officer account" />
        {!officer ? (
          <p className="text-sm text-slate-400">Officer details are not available. Sign in again.</p>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Row icon={UserRound} label="Full name">{officer.full_name}</Row>
            <Row icon={Mail} label="Email">{officer.email}</Row>
            <Row icon={ShieldCheck} label="Role">
              <Badge tone="blue">{humanize(officer.role || "officer")}</Badge>
            </Row>
            <Row icon={KeyRound} label="Account ID">
              <span className="font-mono text-xs">{officer.id}</span>
            </Row>
          </div>
        )}
        <p className="mt-4 text-xs text-slate-500">
          These details come from the backend and cannot be edited here. Decisions you record are saved with this account.
        </p>
      </Card>

      {logout && (
        <div className="flex justify-end">
          <Button variant="secondary" icon={LogOut} onClick={logout}>Sign out</Button>
        </div>
      )}
    </div>
  );
}

export default OfficerProfile;
