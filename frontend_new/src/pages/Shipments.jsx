
import { useCallback, useEffect, useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import {
  PackageSearch,
  Plus,
  RefreshCw,
  Search,
  ArrowUpDown,
  ScanSearch,
  MapPin,
  Package,
  Scale,
  Banknote,
  Route,
} from "lucide-react";

import { listShipments, getHistory } from "../services/api";
import { useToast } from "../context/ToastContext";
import { PageHeader, Card, Button, inputClass } from "../components/ui/Card";
import { EmptyState, ErrorState, SkeletonRows } from "../components/ui/States";
import { DecisionBadge } from "../components/ui/Badge";
import Modal from "../components/ui/Modal";
import ShipmentForm from "../components/ShipmentForm";
import {
  formatCurrency,
  formatDateTime,
  formatNumber,
  toList,
} from "../utils/helpers";

const SORTS = {
  created_at: (a, b) => new Date(a.created_at) - new Date(b.created_at),
  shipment_ref: (a, b) =>
    (a.shipment_ref || "").localeCompare(b.shipment_ref || ""),
  declared_weight_kg: (a, b) =>
    Number(a.declared_weight_kg ?? -1) -
    Number(b.declared_weight_kg ?? -1),
  declared_value: (a, b) =>
    Number(a.declared_value ?? -1) -
    Number(b.declared_value ?? -1),
};

function Detail({ icon: Icon, label, value }) {
  return (
    <div className="rounded-xl border border-slate-700 bg-[#0b1c30] p-3.5">
      <div className="flex items-center gap-2 text-xs font-medium text-slate-400">
        <Icon size={14} className="text-cyan-400" />
        {label}
      </div>

      <p className="mt-1.5 break-words text-sm font-semibold text-slate-100">
        {value}
      </p>
    </div>
  );
}

function SortHead({ k, sortKey, sortDir, onSort, children }) {
  return (
    <th
      className="px-5 py-3 font-semibold"
      aria-sort={
        sortKey === k
          ? sortDir === "asc"
            ? "ascending"
            : "descending"
          : "none"
      }
    >
      <button
        onClick={() => onSort(k)}
        className="inline-flex items-center gap-1 transition hover:text-cyan-300"
      >
        {children}
        <ArrowUpDown
          size={12}
          className={sortKey === k ? "text-cyan-400" : "text-slate-500"}
        />
      </button>
    </th>
  );
}

function Shipments() {
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();

  const [shipments, setShipments] = useState([]);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);

  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [sortKey, setSortKey] = useState("created_at");
  const [sortDir, setSortDir] = useState("desc");

  const [selected, setSelected] = useState(null);
  const [creating, setCreating] = useState(
    !!location.state?.openCreate
  );

  const load = useCallback(
    async (manual = false) => {
      try {
        const [list, hist] = await Promise.allSettled([
          listShipments(),
          getHistory(),
        ]);

        if (list.status === "rejected") {
          throw list.reason;
        }

        setShipments(toList(list.value));
        setError(null);

        setHistory(
          hist.status === "fulfilled"
            ? toList(hist.value)
            : []
        );

        if (manual) {
          toast.success("Shipment list refreshed");
        }
      } catch (err) {
        setError(err.message || "Unable to load shipments");

        if (manual) {
          toast.error(err.message || "Refresh failed", "Refresh failed");
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [toast]
  );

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

  const categories = useMemo(
    () =>
      [
        ...new Set(
          shipments
            .map((s) => s.declared_category)
            .filter(Boolean)
        ),
      ].sort(),
    [shipments]
  );

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();

    const filtered = shipments.filter((s) => {
      if (
        category !== "all" &&
        s.declared_category !== category
      ) {
        return false;
      }

      if (!q) return true;

      return [
        s.shipment_ref,
        s.importer_name,
        s.exporter_name,
        s.origin_country,
        s.destination_country,
        s.declared_contents,
      ]
        .filter(Boolean)
        .some((f) => String(f).toLowerCase().includes(q));
    });

    const sorted = [...filtered].sort(SORTS[sortKey]);

    return sortDir === "asc" ? sorted : sorted.reverse();
  }, [shipments, query, category, sortKey, sortDir]);

  const toggleSort = (key) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  };

  const selectedHistory = selected
    ? history.filter((h) => h.shipment_id === selected.id)
    : [];

  return (
    <div className="mx-auto max-w-7xl space-y-6">

      {/* PAGE HEADER */}

      <PageHeader
        icon={PackageSearch}
        title="Shipments"
        subtitle="Register shipments and review their declared cargo information."
        actions={
          <>
            <Button
              variant="secondary"
              icon={RefreshCw}
              onClick={refresh}
              loading={refreshing}
            >
              Refresh
            </Button>

            <Button
              icon={Plus}
              onClick={() => setCreating(true)}
            >
              New Shipment
            </Button>
          </>
        }
      />

      {/* SHIPMENT TABLE */}

      {error && !loading ? (
        <ErrorState
          title="Unable to load shipments"
          message={error}
          onRetry={retry}
        />
      ) : (
        <Card padded={false} className="overflow-hidden">

          {/* SEARCH AND FILTER */}

          <div className="flex flex-col gap-3 border-b border-slate-700 bg-[#0b1c30] p-4 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search
                size={16}
                className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500"
              />

              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search reference, importer, exporter, country, contents..."
                aria-label="Search shipments"
                className={`${inputClass} pl-10`}
              />
            </div>

            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              aria-label="Filter by declared category"
              className={`${inputClass} sm:w-56`}
            >
              <option value="all">All categories</option>

              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          {loading ? (
            <SkeletonRows rows={5} />
          ) : shipments.length === 0 ? (
            <EmptyState
              icon={Package}
              title="No shipments registered yet"
              description="Register your first shipment to start an X-ray inspection."
              action={
                <Button
                  icon={Plus}
                  onClick={() => setCreating(true)}
                >
                  New Shipment
                </Button>
              }
            />
          ) : rows.length === 0 ? (
            <EmptyState
              icon={Search}
              title="No shipments match your filters"
              action={
                <Button
                  variant="secondary"
                  onClick={() => {
                    setQuery("");
                    setCategory("all");
                  }}
                >
                  Clear filters
                </Button>
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-sm">

                <thead className="bg-[#102b46] text-xs uppercase tracking-wide text-slate-400">
                  <tr>
                    <SortHead
                      k="shipment_ref"
                      sortKey={sortKey}
                      sortDir={sortDir}
                      onSort={toggleSort}
                    >
                      Reference
                    </SortHead>

                    <th className="px-5 py-3 font-semibold">
                      Route
                    </th>

                    <th className="px-5 py-3 font-semibold">
                      Category
                    </th>

                    <SortHead
                      k="declared_weight_kg"
                      sortKey={sortKey}
                      sortDir={sortDir}
                      onSort={toggleSort}
                    >
                      Weight
                    </SortHead>

                    <SortHead
                      k="declared_value"
                      sortKey={sortKey}
                      sortDir={sortDir}
                      onSort={toggleSort}
                    >
                      Value
                    </SortHead>

                    <SortHead
                      k="created_at"
                      sortKey={sortKey}
                      sortDir={sortDir}
                      onSort={toggleSort}
                    >
                      Registered
                    </SortHead>

                    <th className="px-5 py-3" />
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-700/70">
                  {rows.map((s, i) => (
                    <motion.tr
                      key={s.id}
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{
                        delay: Math.min(i, 10) * 0.03,
                      }}
                      onClick={() => setSelected(s)}
                      className="cursor-pointer transition hover:bg-cyan-400/5"
                    >
                      <td className="px-5 py-4">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelected(s);
                          }}
                          className="font-semibold text-cyan-300 hover:underline"
                        >
                          {s.shipment_ref}
                        </button>

                        <p className="text-xs text-slate-500">
                          {s.importer_name || "Importer not set"}
                        </p>
                      </td>

                      <td className="px-5 py-4 text-slate-300">
                        {s.origin_country || "—"} →{" "}
                        {s.destination_country || "—"}
                      </td>

                      <td className="px-5 py-4 capitalize text-slate-300">
                        {s.declared_category || "—"}
                      </td>

                      <td className="px-5 py-4 text-slate-300">
                        {s.declared_weight_kg != null
                          ? `${formatNumber(s.declared_weight_kg, 2)} kg`
                          : "—"}
                      </td>

                      <td className="px-5 py-4 text-slate-300">
                        {formatCurrency(s.declared_value)}
                      </td>

                      <td className="whitespace-nowrap px-5 py-4 text-slate-400">
                        {formatDateTime(s.created_at)}
                      </td>

                      <td className="px-5 py-4 text-right">
                        <button
                          onClick={(e) => {
                            e.stopPropagation();

                            navigate("/analyze", {
                              state: { shipmentId: s.id },
                            });
                          }}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-400/20 bg-cyan-400/5 px-3 py-1.5 text-xs font-semibold text-cyan-300 transition hover:bg-cyan-400/15"
                        >
                          <ScanSearch size={13} />
                          Analyze
                        </button>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            navigate(`/shipments/${s.id}`);
                          }}
                          className="ml-2 inline-flex items-center gap-1.5 rounded-lg border border-slate-600 bg-slate-700/30 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700/60"
                        >
                          <Route size={13} />
                          Lifecycle
                        </button>
                      </td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {!loading && shipments.length > 0 && (
            <p className="border-t border-slate-700 px-5 py-3 text-xs text-slate-400">
              Showing {rows.length} of {shipments.length} shipments
            </p>
          )}
        </Card>
      )}

      {/* SHIPMENT DETAILS MODAL */}

      <Modal
        open={!!selected}
        onClose={() => setSelected(null)}
        title={selected?.shipment_ref || ""}
        subtitle={
          selected
            ? `Registered ${formatDateTime(selected.created_at)}`
            : ""
        }
        size="max-w-2xl"
        footer={
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              onClick={() => setSelected(null)}
            >
              Close
            </Button>

            <Button
              variant="secondary"
              icon={Route}
              onClick={() => navigate(`/shipments/${selected.id}`)}
            >
              Open lifecycle
            </Button>

            <Button
              icon={ScanSearch}
              onClick={() =>
                navigate("/analyze", {
                  state: { shipmentId: selected.id },
                })
              }
            >
              Run X-ray analysis
            </Button>
          </div>
        }
      >
        {selected && (
          <div className="space-y-5">

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Detail
                icon={MapPin}
                label="Origin"
                value={selected.origin_country || "Not provided"}
              />

              <Detail
                icon={MapPin}
                label="Destination"
                value={selected.destination_country || "Not provided"}
              />

              <Detail
                icon={Package}
                label="Importer"
                value={selected.importer_name || "Not provided"}
              />

              <Detail
                icon={Package}
                label="Exporter"
                value={selected.exporter_name || "Not provided"}
              />

              <Detail
                icon={Scale}
                label="Declared weight"
                value={
                  selected.declared_weight_kg != null
                    ? `${formatNumber(selected.declared_weight_kg, 2)} kg`
                    : "Not declared"
                }
              />

              <Detail
                icon={Banknote}
                label="Declared value"
                value={
                  selected.declared_value != null
                    ? formatCurrency(selected.declared_value)
                    : "Not declared"
                }
              />
            </div>

            {/* DECLARED CARGO */}

            <div className="rounded-xl border border-slate-700 bg-[#102b46] p-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                Declared cargo
              </p>

              <p className="mt-1.5 text-sm font-semibold capitalize text-slate-100">
                {selected.declared_category || "Category not declared"}
              </p>

              <p className="mt-1 whitespace-pre-wrap text-sm text-slate-300">
                {selected.declared_contents ||
                  "No contents description provided."}
              </p>
            </div>

            {/* INSPECTION DECISIONS */}

            <div>
              <p className="mb-2 text-sm font-semibold text-slate-200">
                Inspection decisions
              </p>

              {selectedHistory.length === 0 ? (
                <p className="text-sm text-slate-400">
                  No decisions recorded for this shipment yet.
                </p>
              ) : (
                <ul className="space-y-2">
                  {selectedHistory.map((h) => (
                    <li
                      key={h.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-700 bg-[#0b1c30] px-3 py-2 text-sm"
                    >
                      <DecisionBadge decision={h.decision} />

                      <span className="min-w-0 flex-1 truncate text-slate-400">
                        {h.notes || "No notes"}
                      </span>

                      <span className="text-xs text-slate-500">
                        {formatDateTime(h.decided_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* REGISTER NEW SHIPMENT */}

      <Modal
        open={creating}
        onClose={() => setCreating(false)}
        title="Register new shipment"
        subtitle="Declared cargo information from the invoice or manifest."
        size="max-w-2xl"
      >
        <ShipmentForm
          onCancel={() => setCreating(false)}
          onCreated={(created) => {
            setShipments((prev) => [created, ...prev]);
            setCreating(false);

            toast.success(
              `Shipment ${created.shipment_ref} registered`,
              "Shipment created"
            );
          }}
        />
      </Modal>
    </div>
  );
}

export default Shipments;
