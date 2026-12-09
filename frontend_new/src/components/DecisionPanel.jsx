
import { useState } from "react";
import { CheckCircle2, Gavel } from "lucide-react";

import { recordDecision } from "../services/api";
import { DECISIONS, DECISION_META } from "../utils/constants";
import { useToast } from "../context/ToastContext";
import { Button, inputClass } from "./ui/Card";
import { InlineAlert } from "./ui/States";
import { DecisionBadge } from "./ui/Badge";
import Modal from "./ui/Modal";

// Dark maritime decision button styles
const BTN_TONE = {
  green:
    "border-emerald-500/30 bg-emerald-500/10 text-emerald-300 hover:bg-emerald-500/20",
  amber:
    "border-amber-500/30 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20",
  blue:
    "border-blue-500/30 bg-blue-500/10 text-blue-300 hover:bg-blue-500/20",
  red:
    "border-red-500/30 bg-red-500/10 text-red-300 hover:bg-red-500/20",
  slate:
    "border-slate-600 bg-slate-700/30 text-slate-300 hover:bg-slate-700/60",
};

// Records the officer's final decision via POST /inspections.
// Success is shown only after backend confirmation.
function DecisionPanel({ shipmentId, onRecorded }) {
  const toast = useToast();

  const [notes, setNotes] = useState("");
  const [pending, setPending] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [recorded, setRecorded] = useState(null);

  const confirm = async () => {
    if (!pending || saving) return;

    setSaving(true);
    setError(null);

    try {
      const result = await recordDecision(
        shipmentId,
        pending.value,
        notes.trim() || null
      );

      setRecorded(result);
      setPending(null);

      toast.success(
        `Decision recorded: ${pending.label}`,
        "Inspection saved"
      );

      onRecorded?.(result);
    } catch (err) {
      setError(err.message);
      toast.error(err.message, "Could not record decision");
    } finally {
      setSaving(false);
    }
  };

  // Successful backend response
  if (recorded) {
    return (
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-emerald-500/20 bg-emerald-500/10 px-4 py-3 text-sm">
        <CheckCircle2
          size={19}
          className="shrink-0 text-emerald-400"
        />

        <span className="text-emerald-200">
          Decision recorded by the backend:
        </span>

        <DecisionBadge decision={recorded.decision} />

        <span className="text-emerald-400">
          It is now part of Inspection History.
        </span>
      </div>
    );
  }

  return (
    <div className="space-y-4">

      {/* OFFICER NOTES */}
      <div>
        <label
          htmlFor="decision-notes"
          className="mb-2 block text-sm font-semibold text-slate-200"
        >
          Officer Notes

          <span className="ml-2 font-normal text-slate-400">
            (Optional, saved to the audit trail)
          </span>
        </label>

        <textarea
          id="decision-notes"
          rows={3}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="e.g. Container opened and verified at Bay 4"
          className={`${inputClass} resize-y`}
        />
      </div>

      {/* DECISION OPTIONS */}
      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
          Select Final Inspection Decision
        </p>

        <div className="flex flex-wrap gap-2">
          {DECISIONS.map((d) => (
            <button
              key={d.value}
              type="button"
              disabled={saving}
              onClick={() => {
                setError(null);
                setPending(d);
              }}
              className={`
                rounded-xl border px-4 py-2.5
                text-sm font-semibold
                transition duration-200
                disabled:cursor-not-allowed disabled:opacity-50
                ${BTN_TONE[d.tone] || BTN_TONE.slate}
              `}
            >
              {d.label}
            </button>
          ))}
        </div>
      </div>

      {/* CONFIRMATION MODAL */}
      <Modal
        open={!!pending}
        onClose={() => !saving && setPending(null)}
        title="Confirm Inspection Decision"
        subtitle="This action will be written to the inspection audit trail."
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              disabled={saving}
              onClick={() => setPending(null)}
            >
              Cancel
            </Button>

            <Button
              icon={Gavel}
              loading={saving}
              onClick={confirm}
            >
              Confirm Decision
            </Button>
          </div>
        }
      >
        {pending && (
          <div className="space-y-4 text-sm">

            <div className="rounded-xl border border-cyan-500/20 bg-cyan-500/10 p-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
                Selected Decision
              </p>

              <p className="mt-2 font-semibold text-white">
                {DECISION_META[pending.value].long}
              </p>
            </div>

            {notes.trim() && (
              <div className="rounded-xl border border-slate-700 bg-[#081a2c] p-3">
                <p className="mb-1 font-semibold text-slate-300">
                  Officer Notes
                </p>

                <p className="whitespace-pre-wrap text-slate-400">
                  {notes.trim()}
                </p>
              </div>
            )}

            {error && <InlineAlert>{error}</InlineAlert>}

          </div>
        )}
      </Modal>
    </div>
  );
}

export default DecisionPanel;
