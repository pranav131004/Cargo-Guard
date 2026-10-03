import { useEffect, useState } from "react";
import { getHistory } from "../services/api";

const DECISION_STYLES = {
  cleared: "bg-green-100 text-green-700",
  flagged: "bg-yellow-100 text-yellow-700",
  seized: "bg-red-100 text-red-700",
  rejected: "bg-red-100 text-red-700",
};

function History() {
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    getHistory()
      .then(setEntries)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold text-slate-900 md:text-3xl">Inspection History</h1>
      <p className="mt-1 text-sm text-slate-500 md:text-base">
        Past inspection decisions recorded by officers.
      </p>

      <div className="mt-6 rounded-2xl border border-slate-200 bg-white shadow-sm">
        {loading && <p className="p-6 text-sm text-slate-400">Loading…</p>}
        {error && <p className="p-6 text-sm text-red-600">{error}</p>}

        {!loading && !error && entries.length === 0 && (
          <p className="p-6 text-sm text-slate-400">
            No inspection decisions recorded yet. Decisions made after an analysis will show up here.
          </p>
        )}

        {entries.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-6 py-3 font-semibold">Shipment ID</th>
                  <th className="px-6 py-3 font-semibold">Decision</th>
                  <th className="px-6 py-3 font-semibold">Notes</th>
                  <th className="px-6 py-3 font-semibold">Date & Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {entries.map((entry) => (
                  <tr key={entry.id} className="hover:bg-slate-50">
                    <td className="px-6 py-4 font-mono text-xs text-slate-600">
                      {entry.shipment_id.slice(0, 8)}…
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-bold uppercase ${
                          DECISION_STYLES[entry.decision] || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {entry.decision}
                      </span>
                    </td>
                    <td className="px-6 py-4 text-slate-600">{entry.notes || "—"}</td>
                    <td className="px-6 py-4 text-slate-500">
                      {new Date(entry.decided_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default History;
