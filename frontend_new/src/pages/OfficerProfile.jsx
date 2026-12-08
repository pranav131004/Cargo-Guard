
import { useEffect, useMemo, useState } from "react";
import {
  UserRound,
  Mail,
  ShieldCheck,
  BadgeCheck,
  Building2,
  Phone,
  MapPin,
  CalendarDays,
  Pencil,
  Check,
  X,
  IdCard,
  Landmark,
  UserCheck,
  Clock,
  BriefcaseBusiness,
  Save,
  RotateCcw,
  Info,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const PROFILE_FIELDS = [
  {
    key: "full_name",
    label: "Full Name",
    icon: UserRound,
    placeholder: "Enter full name",
    required: true,
  },
  {
    key: "email",
    label: "Email Address",
    icon: Mail,
    placeholder: "Enter official email",
    required: true,
    type: "email",
  },
  {
    key: "designation",
    label: "Designation / Rank",
    icon: ShieldCheck,
    placeholder: "e.g. Customs Officer, Inspector, Superintendent",
  },
  {
    key: "officer_id",
    label: "Officer ID",
    icon: BadgeCheck,
    readOnly: true,
  },
  {
    key: "department",
    label: "Department / Unit",
    icon: Building2,
    placeholder: "e.g. Customs Preventive Unit",
  },
  {
    key: "contact_number",
    label: "Official Contact Number",
    icon: Phone,
    placeholder: "Enter contact number",
    type: "tel",
  },
  {
    key: "assigned_port",
    label: "Assigned Port / Location",
    icon: MapPin,
    placeholder: "e.g. Mumbai Port",
  },
  {
    key: "account_created",
    label: "Account Created",
    icon: CalendarDays,
    readOnly: true,
  },
  {
    key: "employee_number",
    label: "Employee / Badge Number",
    icon: IdCard,
    placeholder: "Enter employee or badge number",
  },
  {
    key: "customs_zone",
    label: "Customs Zone / Commissionerate",
    icon: Landmark,
    placeholder: "Enter customs zone",
  },
  {
    key: "supervisor",
    label: "Reporting Officer / Supervisor",
    icon: UserCheck,
    placeholder: "Enter supervisor name",
  },
  {
    key: "duty_shift",
    label: "Duty Shift",
    icon: Clock,
    placeholder: "e.g. Morning, Evening, Night",
  },
  {
    key: "unit_responsibility",
    label: "Area of Responsibility",
    icon: BriefcaseBusiness,
    placeholder: "e.g. Cargo examination, X-ray inspection",
  },
];

function getInitialValue(officer, key) {
  const aliases = {
    full_name: ["full_name", "name", "username"],
    email: ["email"],
    designation: ["designation", "role"],
    officer_id: ["officer_id", "id", "uuid"],
    department: ["department"],
    contact_number: ["contact_number", "phone", "phone_number"],
    assigned_port: ["assigned_port", "location", "port"],
    account_created: ["account_created", "created_at"],
    employee_number: ["employee_number", "badge_number"],
    customs_zone: ["customs_zone"],
    supervisor: ["supervisor"],
    duty_shift: ["duty_shift"],
    unit_responsibility: ["unit_responsibility"],
  };

  for (const alias of aliases[key] || [key]) {
    if (officer?.[alias] !== undefined && officer?.[alias] !== null) {
      return String(officer[alias]);
    }
  }

  return "";
}

function formatDate(value) {
  if (!value) return "";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return String(value);

  return date.toLocaleDateString(undefined, {
    day: "2-digit",
    month: "long",
    year: "numeric",
  });
}

function OfficerProfile() {
  const { officer } = useAuth();

  const storageKey = useMemo(() => {
    const identity = officer?.email || officer?.id || "default";
    return `cargoguard-profile-${identity.toLowerCase()}`;
  }, [officer?.email, officer?.id]);

  const [profile, setProfile] = useState({});
  const [editingField, setEditingField] = useState(null);
  const [editValue, setEditValue] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  // Load saved profile information for this officer.
  useEffect(() => {
    const baseProfile = {};

    PROFILE_FIELDS.forEach((field) => {
      baseProfile[field.key] = getInitialValue(officer, field.key);
    });

    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || "{}");

      setProfile({
        ...baseProfile,
        ...saved,
        // Keep these values tied to the authenticated account.
        officer_id: baseProfile.officer_id,
        account_created: baseProfile.account_created,
      });
    } catch {
      setProfile(baseProfile);
    }

    setEditingField(null);
  }, [officer, storageKey]);

  function startEditing(field) {
    setMessage("");
    setError("");
    setEditingField(field.key);
    setEditValue(profile[field.key] || "");
  }

  function cancelEditing() {
    setEditingField(null);
    setEditValue("");
    setError("");
  }

  function saveField(field) {
    const value = editValue.trim();

    if (field.required && !value) {
      setError(`${field.label} cannot be empty.`);
      return;
    }

    if (field.key === "email" && value) {
      const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

      if (!emailPattern.test(value)) {
        setError("Please enter a valid email address.");
        return;
      }
    }

    if (field.key === "contact_number" && value) {
      const phonePattern = /^\+?[0-9\s()-]{7,20}$/;

      if (!phonePattern.test(value)) {
        setError("Please enter a valid contact number.");
        return;
      }
    }

    const updatedProfile = {
      ...profile,
      [field.key]: value,
    };

    try {
      const savedFields = JSON.parse(
        localStorage.getItem(storageKey) || "{}"
      );

      savedFields[field.key] = value;

      localStorage.setItem(
        storageKey,
        JSON.stringify(savedFields)
      );

      setProfile(updatedProfile);
      setEditingField(null);
      setEditValue("");
      setError("");
      setMessage(`${field.label} updated successfully.`);
    } catch {
      setError("Unable to save changes in this browser.");
    }
  }

  function renderValue(field) {
    const value = profile[field.key];

    if (!value) return "Not provided";

    if (field.key === "account_created") {
      return formatDate(value);
    }

    return value;
  }

  return (
    <div className="mx-auto max-w-[1600px] space-y-6 pb-8">

      {/* PAGE HEADER */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-cyan-400/10 text-cyan-300 ring-1 ring-cyan-400/20">
              <UserRound size={25} />
            </div>

            <div>
              <h1 className="text-2xl font-bold text-white md:text-3xl">
                Officer Profile
              </h1>
              <p className="mt-1 text-sm text-blue-100/60">
                Manage your personal and professional information
              </p>
            </div>
          </div>
        </div>

        <div className="inline-flex items-center gap-2 self-start rounded-full border border-emerald-400/20 bg-emerald-400/10 px-4 py-2 text-xs font-semibold text-emerald-300">
          <ShieldCheck size={15} />
          Verified Officer Account
        </div>
      </div>

      {/* PROFILE IDENTITY */}
      <div className="rounded-2xl border border-cyan-400/15 bg-[#071d35]/90 p-5 shadow-xl backdrop-blur-md">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-cyan-400/10 text-cyan-300 ring-1 ring-cyan-400/20">
            <UserRound size={32} />
          </div>

          <div className="min-w-0 flex-1">
            <h2 className="break-words text-xl font-bold text-white">
              {profile.full_name || "Customs Officer"}
            </h2>
            <p className="mt-1 text-sm text-blue-100/60">
              {profile.designation || "Officer"}
            </p>
            <p className="mt-1 text-xs text-cyan-300/80">
              {profile.email || "Officer account"}
            </p>
          </div>

          <div className="rounded-xl border border-cyan-400/15 bg-cyan-400/5 px-4 py-3">
            <p className="text-[10px] font-bold uppercase tracking-wider text-blue-100/50">
              Profile status
            </p>
            <p className="mt-1 text-sm font-semibold text-cyan-300">
              Personal details
            </p>
          </div>
        </div>
      </div>

      {/* NOTIFICATIONS */}
      {message && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-emerald-400/20 bg-emerald-400/10 px-4 py-3 text-sm text-emerald-300"
        >
          <Check size={17} />
          {message}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-red-400/20 bg-red-400/10 px-4 py-3 text-sm text-red-300"
        >
          <Info size={17} />
          {error}
        </div>
      )}

      {/* PERSONAL INFORMATION */}
      <section className="rounded-2xl border border-cyan-400/15 bg-[#071d35]/90 p-5 shadow-xl backdrop-blur-md sm:p-6">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-cyan-400/10 text-cyan-300">
            <UserRound size={22} />
          </div>

          <div>
            <h2 className="text-lg font-bold text-white">
              Personal Information
            </h2>
            <p className="text-sm text-blue-100/60">
              Information associated with your officer account
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          {PROFILE_FIELDS.map((field) => {
            const Icon = field.icon;
            const isEditing = editingField === field.key;

            return (
              <div
                key={field.key}
                className={`min-w-0 rounded-2xl border p-4 transition ${
                  isEditing
                    ? "border-cyan-400/40 bg-cyan-400/[0.06]"
                    : "border-cyan-400/10 bg-[#09213b]/80 hover:border-cyan-400/25"
                }`}
              >
                <div className="flex items-start gap-3">
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-cyan-400/10 text-cyan-300">
                    <Icon size={22} />
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-bold uppercase tracking-wide text-blue-100/55">
                        {field.label}
                      </p>

                      {field.readOnly ? (
                        <span className="text-[10px] font-semibold uppercase text-blue-100/30">
                          Read only
                        </span>
                      ) : isEditing ? (
                        <div className="flex shrink-0 items-center gap-2">
                          <button
                            type="button"
                            onClick={() => saveField(field)}
                            title="Save"
                            aria-label={`Save ${field.label}`}
                            className="rounded-lg bg-emerald-400/15 p-2 text-emerald-300 transition hover:bg-emerald-400/25"
                          >
                            <Check size={17} />
                          </button>

                          <button
                            type="button"
                            onClick={cancelEditing}
                            title="Cancel"
                            aria-label={`Cancel editing ${field.label}`}
                            className="rounded-lg bg-red-400/10 p-2 text-red-300 transition hover:bg-red-400/20"
                          >
                            <X size={17} />
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => startEditing(field)}
                          title={`Edit ${field.label}`}
                          aria-label={`Edit ${field.label}`}
                          className="rounded-lg border border-cyan-400/15 bg-cyan-400/5 p-2 text-cyan-300 transition hover:border-cyan-400/40 hover:bg-cyan-400/15"
                        >
                          <Pencil size={15} />
                        </button>
                      )}
                    </div>

                    {isEditing ? (
                      <div className="mt-2">
                        <input
                          autoFocus
                          type={field.type || "text"}
                          value={editValue}
                          onChange={(event) => setEditValue(event.target.value)}
                          onKeyDown={(event) => {
                            if (event.key === "Enter") {
                              event.preventDefault();
                              saveField(field);
                            }

                            if (event.key === "Escape") {
                              cancelEditing();
                            }
                          }}
                          placeholder={field.placeholder}
                          className="w-full rounded-lg border border-cyan-400/30 bg-[#041629] px-3 py-2.5 text-sm text-white outline-none placeholder:text-blue-100/30 focus:border-cyan-300 focus:ring-2 focus:ring-cyan-400/10"
                        />
                      </div>
                    ) : (
                      <p className="mt-1 break-words text-base font-semibold text-white">
                        {renderValue(field)}
                      </p>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* SAVE INFORMATION */}
      <div className="flex flex-col gap-3 rounded-2xl border border-cyan-400/10 bg-[#071d35]/80 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="rounded-lg bg-cyan-400/10 p-2 text-cyan-300">
            <Save size={19} />
          </div>

          <div>
            <p className="text-sm font-semibold text-white">
              Profile information
            </p>
            <p className="mt-1 text-xs leading-relaxed text-blue-100/55">
              Changes are saved in this browser and remain available after
              refreshing the page.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => {
            setMessage("");
            setError("");
            setEditingField(null);
            setEditValue("");
          }}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-cyan-400/20 px-4 py-2.5 text-sm font-semibold text-cyan-300 transition hover:bg-cyan-400/10"
        >
          <RotateCcw size={16} />
          Close editing
        </button>
      </div>
    </div>
  );
}

export default OfficerProfile;
