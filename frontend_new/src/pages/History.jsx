
import { useCallback, useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import {
  History as HistoryIcon,
  RefreshCw,
  Search,
  ArrowUpDown,
  ClipboardList,
  Filter,
} from "lucide-react";

import { getHistory, listShipments } from "../services/api";
import { useToast } from "../context/ToastContext";
import { PageHeader, Card, Button, inputClass } from "../components/ui/Card";
import { EmptyState, ErrorState, SkeletonRows } from "../components/ui/States";
import { DecisionBadge } from "../components/ui/Badge";
import { DECISIONS } from "../utils/constants";
import { formatDateTime, shortId, toList } from "../utils/helpers";

function History() {
  const toast = useToast();

  const [entries, setEntries] = useState([]);
  const [shipments, setShipments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);

  const [query, setQuery] = useState("");
  const [decision, setDecision] = useState("all");
  const [newestFirst, setNewestFirst] = useState(true);

  const load = useCallback(async (manual = false) => {
    try {
      const [historyResult, shipmentResult] = await Promise.allSettled([
        getHistory(),
        listShipments(),
      ]);

      if (historyResult.status === "rejected") {
        throw historyResult.reason;
      }

      setEntries(toList(historyResult.value));
      setError(null);

      // Shipment data is used only to display readable shipment references.
      setShipments(
        shipmentResult.status === "fulfilled"
          ? toList(shipmentResult.value)
          : []
      );

      if (manual) {
        toast.success("History refreshed");
      }
    } catch (err) {
      setError(err.message || "Unable to load inspection history.");

      if (manual) {
        toast.error(err.message || "Refresh failed", "History");
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [toast]);

  useEffect(() => {
    Promise.resolve().then(() => load());
  }, [load]);

  const refresh = async () => {
    setRefreshing(true);
    await load(true);
  };

  const retry = () => {
    setLoading(true);
    load();
  };

  const refById = useMemo(
    () =>
      Object.fromEntries(
        shipments.map((shipment) => [
          shipment.id,
          shipment.shipment_ref,
        ])
      ),
    [shipments]
  );

  const rows = useMemo(() => {
    const searchTerm = query.trim().toLowerCase();

    const filtered = entries.filter((entry) => {
      if (decision !== "all" && entry.decision !== decision) {
        return false;
      }

      if (!searchTerm) return true;

      const searchableFields = [
        refById[entry.shipment_id],
        entry.shipment_id,
        entry.notes,
        entry.decision,
      ];

      return searchableFields
        .filter(Boolean)
        .some((value) =>
          String(value).toLowerCase().includes(searchTerm)
        );
    });

    const sorted = [...filtered].sort(
      (a, b) =>
        new Date(a.decided_at) - new Date(b.decided_at)
    );

    return newestFirst ? sorted.reverse() : sorted;
  }, [entries, query, decision, newestFirst, refById]);

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        icon={HistoryIcon}
        title="Inspection History"
        subtitle="Review decisions recorded by customs inspection officers."
        actions={
          <Button
            variant="secondary"
            icon={RefreshCw}
            loading={refreshing}
            onClick={refresh}
          >
            Refresh
          </Button>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-700 bg-slate-900/80 p-4">
          <div className="flex items-center gap-2 text-sm text-slate-400">
            <ClipboardList size={17} className="text-cyan-300" />
            Total records
          </div>
          <p className="mt-2 text-2xl font-bold text-white">
            {loading ? "—" : entries.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Recorded inspection decisions
          </p>
        </div>

        <div className="rounded-2xl border border-slate-700 bg-slate-900/80 p-4">
          <div className="flex items-center gap-2 text-sm text-slate-400">
            <Filter size={17} className="text-cyan-300" />
            Filtered records
          </div>
          <p className="mt-2 text-2xl font-bold text-white">
            {loading ? "—" : rows.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Matching current search and filter
          </p>
        </div>

        <div className="rounded-2xl border border-slate-700 bg-slate-900/80 p-4">
          <div className="flex items-center gap-2 text-sm text-slate-400">
            <HistoryIcon size={17} className="text-cyan-300" />
            Sort order
          </div>
          <p className="mt-2 text-lg font-bold text-white">
            {newestFirst ? "Newest first" : "Oldest first"}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Based on decision date and time
          </p>
        </div>
      </div>

      {error && !loading ? (
        <ErrorState
          title="Unable to load history"
          message={error}
          onRetry={retry}
        />
      ) : (
        <Card padded={false} className="overflow-hidden">
          <div className="border-b border-slate-700 p-4">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
              <div className="relative min-w-0 flex-1">
                <Search
                  size={17}
                  className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
                />
                <input
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search shipment reference, ID or notes..."
                  aria-label="Search inspection history"
                  className={`${inputClass} pl-10`}
                />
              </div>

              <select
                value={decision}
                onChange={(event) => setDecision(event.target.value)}
                aria-label="Filter by decision"
                className={`${inputClass} lg:w-56`}
              >
                <option value="all">All decisions</option>
                {DECISIONS.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {loading ? (
            <div className="p-4">
              <SkeletonRows rows={5} />
            </div>
          ) : entries.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={ClipboardList}
                title="No inspection decisions recorded yet"
                description="Decisions made after an X-ray analysis will appear here."
              />
            </div>
          ) : rows.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={Search}
                title="No records match your filters"
                description="Try another search term or select a different decision."
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-sm">
                <thead className="bg-slate-950/70 text-xs uppercase tracking-wide text-slate-400">
                  <tr>
                    <th className="px-6 py-4 font-semibold">
                      Shipment
                    </th>
                    <th className="px-6 py-4 font-semibold">
                      Officer decision
                    </th>
                    <th className="px-6 py-4 font-semibold">
                      Officer notes
                    </th>
                    <th
                      className="px-6 py-4 font-semibold"
                      aria-sort={newestFirst ? "descending" : "ascending"}
                    >
                      <button
                        type="button"
                        onClick={() => setNewestFirst((value) => !value)}
                        className="inline-flex items-center gap-2 transition hover:text-cyan-300"
                      >
                        Date &amp; time
                        <ArrowUpDown size={14} />
                      </button>
                    </th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-800">
                  {rows.map((entry, index) => (
                    <motion.tr
                      key={entry.id}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{
                        delay: Math.min(index, 10) * 0.025,
                      }}
                      className="transition hover:bg-slate-800/40"
                    >
                      <td className="px-6 py-4">
                        <p className="font-semibold text-slate-100">
                          {refById[entry.shipment_id] || "Shipment"}
                        </p>
                        <p className="mt-1 font-mono text-xs text-slate-500">
                          {shortId(entry.shipment_id)}
                        </p>
                      </td>

                      <td className="px-6 py-4">
                        <DecisionBadge decision={entry.decision} />
                      </td>

                      <td className="max-w-sm px-6 py-4 text-slate-300">
                        <span className="line-clamp-2">
                          {entry.notes || "No notes added"}
                        </span>
                      </td>

                      <td className="whitespace-nowrap px-6 py-4 text-slate-400">
                        {formatDateTime(entry.decided_at)}
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {!loading && entries.length > 0 && (
            <div className="flex flex-col justify-between gap-2 border-t border-slate-700 bg-slate-950/40 px-6 py-4 text-xs text-slate-400 sm:flex-row sm:items-center">
              <p>
                Showing{" "}
                <strong className="text-slate-200">{rows.length}</strong>{" "}
                of{" "}
                <strong className="text-slate-200">{entries.length}</strong>{" "}
                records
              </p>
              <p>
                Sorted by decision date ·{" "}
                {newestFirst ? "Newest first" : "Oldest first"}
              </p>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

export default History;
