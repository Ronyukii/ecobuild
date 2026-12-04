import { useCallback, useEffect, useMemo, useState } from "react";
import {
  API_STATUS,
  formatPricingPresentation,
  getNavigationApiBadge,
} from "../utils/uiStateHelpers";

const STATUS_BADGE = {
  PROVISIONAL: "bg-sky-50 text-sky-800 border-sky-200",
  ENGINE_ANCHOR_UNDOCUMENTED: "bg-amber-50 text-amber-800 border-amber-200",
  LEGACY_UNVERIFIED: "bg-slate-100 text-slate-600 border-slate-200",
  VERIFIED_BASELINE: "bg-emerald-50 text-emerald-800 border-emerald-200",
};

const QUAL_BADGE = {
  ELIGIBLE_CANDIDATE: "bg-emerald-50 text-emerald-800 border-emerald-200",
  CONDITIONALLY_ELIGIBLE: "bg-amber-50 text-amber-800 border-amber-200",
  OBSERVATION_ONLY: "bg-slate-100 text-slate-700 border-slate-300",
};

export default function ProvenanceExplorerSection({
  backendUrl = "",
  db = {},
  apiStatus = API_STATUS.CHECKING,
}) {
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [filterMode, setFilterMode] = useState("GPU");
  const [searchQuery, setSearchQuery] = useState("");
  const [expandedKey, setExpandedKey] = useState("GPU:nv_rtx_5080");

  const [reloadTick, setReloadTick] = useState(0);

  const loadRegistry = useCallback(() => {
    setLoading(true);
    setError(null);
    setReloadTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let active = true;
    const base = String(backendUrl || "").replace(/\/+$/, "");
    fetch(`${base}/provenance/registry`)
      .then(async (res) => {
        if (!res.ok) {
          const errBody = await res.json().catch(() => null);
          throw new Error(
            errBody?.detail || `Registry endpoint returned HTTP ${res.status}`
          );
        }
        return res.json();
      })
      .then((json) => {
        if (!active) return;
        setPayload(json);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || "Failed to load provenance registry.");
        setPayload(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [backendUrl, reloadTick]);

  const pricingSummary = useMemo(() => {
    let total = 0;
    let live = 0;
    let catalogMsrp = 0;
    let estimated = 0;
    let unavailable = 0;
    for (const catMap of Object.values(db || {})) {
      if (!catMap || typeof catMap !== "object") continue;
      for (const item of Object.values(catMap)) {
        total += 1;
        const p = formatPricingPresentation(item);
        if (p.status === "LIVE") live += 1;
        else if (p.status === "ESTIMATED") estimated += 1;
        else if (p.priceValue !== null) catalogMsrp += 1;
        else unavailable += 1;
      }
    }
    return { total, live, catalogMsrp, estimated, unavailable };
  }, [db]);

  const anchorCount = useMemo(
    () => (payload?.records || []).filter((r) => r.is_engine_anchor).length,
    [payload]
  );

  const filteredRecords = useMemo(() => {
    const recs = payload?.records || [];
    const q = searchQuery.trim().toLowerCase();
    return recs.filter((rec) => {
      if (filterMode === "ANCHORS" && !rec.is_engine_anchor) {
        return false;
      } else if (filterMode === "GPU" && rec.hardware_category !== "GPU") {
        return false;
      } else if (filterMode === "CPU" && rec.hardware_category !== "CPU") {
        return false;
      }

      if (!q) return true;
      return (
        String(rec.canonical_model_name || "")
          .toLowerCase()
          .includes(q) ||
        String(rec.canonical_model_id || "")
          .toLowerCase()
          .includes(q) ||
        String(rec.score_status || "")
          .toLowerCase()
          .includes(q)
      );
    });
  }, [payload, filterMode, searchQuery]);

  const apiBadge = getNavigationApiBadge(apiStatus);
  const summary = payload?.summary;

  return (
    <section
      className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-5"
      data-testid="provenance-explorer"
    >
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
              Live Backend Audit
            </span>
            <span
              className={`inline-flex items-center gap-1.5 text-[11px] border px-2.5 py-0.5 rounded-full font-semibold ${apiBadge.badgeClass}`}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${apiBadge.dotClass}`} />
              {apiBadge.label}
            </span>
          </div>
          <h2 className="text-xl font-black text-slate-900">
            Canonical Benchmark Score Provenance &amp; Data Credibility
          </h2>
          <p className="text-xs text-slate-600 max-w-3xl">
            Live inspection of FastAPI canonical model tables (<code>cpu_model</code>,{" "}
            <code>gpu_model</code>) cross-checked against the validated 3DMark Time Spy Graphics
            (GPUs) and Cinebench R23 Multi-Core (CPUs) provenance registry (
            <code>benchmark_score_provenance.v1.json</code>). Every figure is fetched live from the
            backend.
          </p>
        </div>

        <button
          type="button"
          onClick={loadRegistry}
          disabled={loading}
          className="px-3.5 py-2 text-xs font-bold rounded-lg bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50 transition"
        >
          {loading ? "Refreshing..." : "Refresh Live Registry"}
        </button>
      </div>

      {loading && (
        <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-xl">
          Loading canonical provenance registry and database parity state...
        </div>
      )}

      {!loading && error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-800 space-y-1">
          <div className="font-bold">Could not load live provenance registry</div>
          <div>{error}</div>
        </div>
      )}

      {!loading && !error && summary && (
        <>
          {/* Live Summary KPI Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                DB ↔ Registry Sync
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-lg font-black text-slate-900">
                  {summary.db_synced_models}/{summary.total_models}
                </span>
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                    summary.db_out_of_sync_models === 0
                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                      : "bg-amber-50 text-amber-800 border-amber-200"
                  }`}
                >
                  {summary.db_out_of_sync_models === 0
                    ? "100% Synced"
                    : `${summary.db_out_of_sync_models} Out of Sync`}
                </span>
              </div>
              <div className="text-[11px] text-slate-500">
                {summary.cpu_count} CPUs • {summary.gpu_count} GPUs in canonical DB
              </div>
            </div>

            <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Governance Statuses
              </div>
              <div className="text-xs font-bold text-slate-800 space-y-0.5">
                <div>
                  <span className="text-sky-700">{summary.status_counts.PROVISIONAL} PROVISIONAL</span>
                  {" • "}
                  <span className="text-amber-700">
                    {summary.status_counts.ENGINE_ANCHOR_UNDOCUMENTED} Anchor
                  </span>
                </div>
                <div className="text-[11px] text-slate-500 font-medium">
                  {summary.status_counts.LEGACY_UNVERIFIED} Legacy Unverified •{" "}
                  {summary.status_counts.VERIFIED_BASELINE} Verified Baseline
                </div>
              </div>
            </div>

            <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Primary Benchmark Evidence
              </div>
              <div className="text-lg font-black text-slate-900">
                {summary.total_observations} Traceable Runs
              </div>
              <div className="text-[11px] text-slate-600">
                {summary.qualification_counts.ELIGIBLE_CANDIDATE} Eligible •{" "}
                {summary.qualification_counts.CONDITIONALLY_ELIGIBLE} Conditional •{" "}
                {summary.qualification_counts.OBSERVATION_ONLY} Context
              </div>
            </div>

            <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 space-y-1">
              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                Marketplace Pricing Status
              </div>
              <div className="text-lg font-black text-slate-900">
                {pricingSummary.total} Retail SKUs
              </div>
              <div className="text-[11px] text-slate-600">
                <span className="text-emerald-700 font-semibold">{pricingSummary.live} Live</span>
                {" • "}
                <span className="text-slate-700 font-semibold">
                  {pricingSummary.catalogMsrp} Catalog MSRP
                </span>
                {pricingSummary.estimated > 0 && (
                  <>
                    {" • "}
                    <span className="text-amber-700 font-semibold">
                      {pricingSummary.estimated} Est.
                    </span>
                  </>
                )}
                {pricingSummary.unavailable > 0 && (
                  <>
                    {" • "}
                    <span>{pricingSummary.unavailable} N/A</span>
                  </>
                )}
              </div>
            </div>
          </div>

          {/* Filter & Search Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {[
                { id: "ALL", label: `All Models (${summary.total_models})` },
                { id: "GPU", label: `GPUs (${summary.gpu_count})` },
                { id: "CPU", label: `CPUs (${summary.cpu_count})` },
                { id: "ANCHORS", label: `Engine Anchors (${anchorCount})` },
              ].map((tab) => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setFilterMode(tab.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition ${
                    filterMode === tab.id
                      ? "bg-slate-900 text-white border-slate-900"
                      : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>

            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search model or ID (e.g. 5080, 4070, 7800x3d)..."
              className="px-3 py-1.5 text-xs border border-slate-200 rounded-lg w-full sm:w-72 focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
          </div>

          {/* Provenance Registry Table */}
          <div className="border border-slate-200 rounded-xl overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase tracking-wider text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="py-2.5 px-3">Canonical Component</th>
                    <th className="py-2.5 px-3">Category</th>
                    <th className="py-2.5 px-3">Base Score</th>
                    <th className="py-2.5 px-3">Governance Status</th>
                    <th className="py-2.5 px-3">Confidence</th>
                    <th className="py-2.5 px-3">Observations</th>
                    <th className="py-2.5 px-3">DB Parity</th>
                    <th className="py-2.5 px-3 text-right">Inspect</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredRecords.map((rec) => {
                    const rowKey = `${rec.hardware_category}:${rec.canonical_model_id}`;
                    const isExpanded = expandedKey === rowKey;
                    const obsCount = (rec.observations || []).length;
                    const statusCls =
                      STATUS_BADGE[rec.score_status] || STATUS_BADGE.LEGACY_UNVERIFIED;

                    return (
                      <tr
                        key={rowKey}
                        onClick={() => setExpandedKey(isExpanded ? null : rowKey)}
                        className={`cursor-pointer transition-colors ${
                          isExpanded ? "bg-emerald-50/40" : "hover:bg-slate-50/80"
                        }`}
                      >
                        <td className="py-2.5 px-3">
                          <div className="font-bold text-slate-900">
                            {rec.canonical_model_name}
                          </div>
                          <div className="text-[10px] font-mono text-slate-400">
                            {rec.canonical_model_id}
                          </div>
                        </td>
                        <td className="py-2.5 px-3 font-semibold text-slate-600">
                          {rec.hardware_category}
                        </td>
                        <td className="py-2.5 px-3 font-mono font-bold text-slate-900">
                          {rec.current_base_score.toLocaleString()}
                          {!rec.db_in_sync && rec.db_base_score != null && (
                            <span className="block text-[10px] text-amber-700 font-sans">
                              DB: {rec.db_base_score.toLocaleString()}
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 px-3">
                          <span
                            className={`inline-block px-2 py-0.5 text-[10px] font-bold rounded border ${statusCls}`}
                          >
                            {rec.score_status}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 font-semibold text-slate-700">
                          {rec.evidence_confidence || "—"}
                        </td>
                        <td className="py-2.5 px-3 font-mono font-bold text-slate-800">
                          {obsCount}
                        </td>
                        <td className="py-2.5 px-3">
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded border ${
                              rec.db_in_sync
                                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                : "bg-amber-50 text-amber-800 border-amber-200"
                            }`}
                          >
                            {rec.db_in_sync ? "Synced" : "Pending Sync"}
                          </span>
                        </td>
                        <td className="py-2.5 px-3 text-right font-bold text-emerald-700">
                          {isExpanded ? "Hide ▲" : "Details ▼"}
                        </td>
                      </tr>
                    );
                  })}
                  {filteredRecords.length === 0 && (
                    <tr>
                      <td colSpan={8} className="py-6 text-center text-xs text-slate-500">
                        No canonical models match the current filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Selected Model Evidence Drawer */}
          {(() => {
            const selectedRec = (payload.records || []).find(
              (r) => `${r.hardware_category}:${r.canonical_model_id}` === expandedKey
            );
            if (!selectedRec) return null;

            return (
              <div className="border border-slate-200 rounded-xl p-5 bg-slate-50/70 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                  <div>
                    <h3 className="text-base font-black text-slate-900">
                      {selectedRec.canonical_model_name} ({selectedRec.canonical_model_id})
                    </h3>
                    <p className="text-[11px] text-slate-500">
                      Registry Score:{" "}
                      <strong className="text-slate-800">
                        {selectedRec.current_base_score.toLocaleString()}
                      </strong>{" "}
                      • Live DB Score:{" "}
                      <strong className="text-slate-800">
                        {selectedRec.db_base_score != null
                          ? selectedRec.db_base_score.toLocaleString()
                          : "Missing"}
                      </strong>{" "}
                      • Active Source Pointer:{" "}
                      <code className="text-[10px]">
                        {selectedRec.active_source_record_id || "Provisional (Unpinned)"}
                      </code>
                    </p>
                  </div>
                  <span className="text-[10px] font-bold px-2.5 py-1 rounded bg-white border border-slate-200 text-slate-700">
                    Conflict Status: {selectedRec.evidence_conflict_status}
                  </span>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
                  {selectedRec.reconciliation_rule && (
                    <div className="p-3 rounded-lg bg-white border border-slate-200 space-y-1">
                      <div className="text-[10px] font-bold uppercase text-slate-500">
                        Reconciliation Policy
                      </div>
                      <p className="text-slate-700 leading-relaxed">
                        {selectedRec.reconciliation_rule}
                      </p>
                    </div>
                  )}
                  {selectedRec.conflict_notes && (
                    <div className="p-3 rounded-lg bg-white border border-slate-200 space-y-1">
                      <div className="text-[10px] font-bold uppercase text-slate-500">
                        Cross-Reviewer Notes &amp; Legacy Divergence
                      </div>
                      <p className="text-slate-700 leading-relaxed">
                        {selectedRec.conflict_notes}
                      </p>
                    </div>
                  )}
                  <div className="p-3 rounded-lg bg-white border border-slate-200 space-y-1 lg:col-span-2">
                    <div className="text-[10px] font-bold uppercase text-slate-500">
                      Documented Limitations
                    </div>
                    <p className="text-slate-700 leading-relaxed">
                      {selectedRec.limitations}
                    </p>
                  </div>
                </div>

                {(selectedRec.observations || []).length > 0 ? (
                  <div className="space-y-2">
                    <div className="text-xs font-extrabold text-slate-800">
                      Ingested Primary Benchmark Observations ({selectedRec.observations.length})
                    </div>
                    <div className="space-y-2">
                      {selectedRec.observations.map((obs) => {
                        const cfg = obs.test_configuration || {};
                        const qual = cfg.research_qualification || "UNCLASSIFIED";
                        const qualCls =
                          QUAL_BADGE[qual] || "bg-slate-100 text-slate-700 border-slate-200";
                        return (
                          <div
                            key={obs.source_record_id}
                            className="p-3.5 rounded-lg bg-white border border-slate-200 space-y-1.5 text-xs"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <span
                                  className={`px-2 py-0.5 text-[10px] font-bold rounded border ${qualCls}`}
                                >
                                  {qual}
                                </span>
                                {obs.benchmark_tool && (
                                  <span className="px-2 py-0.5 text-[10px] font-semibold rounded bg-slate-100 text-slate-700 border border-slate-200">
                                    {obs.benchmark_tool}
                                  </span>
                                )}
                                <span className="font-black text-slate-900">
                                  {obs.source_publisher}
                                </span>
                                <span className="font-mono font-bold text-emerald-700">
                                  {obs.observed_value.toLocaleString()} {obs.score_unit}
                                </span>
                                <span className="text-[11px] text-slate-400">
                                  ({obs.observation_date || "Undated"})
                                </span>
                              </div>

                              {obs.source_url && (
                                <a
                                  href={obs.source_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-[11px] font-bold text-sky-700 hover:underline"
                                >
                                  Verify Primary Review ↗
                                </a>
                              )}
                            </div>

                            <div className="text-[11px] text-slate-700 font-medium">
                              {obs.source_title}
                            </div>
                            {selectedRec.hardware_category === "CPU" ? (
                              <div className="text-[11px] text-slate-500">
                                Variant:{" "}
                                <span className="text-slate-700">{cfg.cpu_variant || "—"}</span>
                                {" • "}Board:{" "}
                                <span className="text-slate-700">{cfg.motherboard || "—"}</span>
                                {" • "}RAM:{" "}
                                <span className="text-slate-700">{cfg.ram || "—"}</span>
                                {" • "}OS: <span className="text-slate-700">{cfg.os || "—"}</span>
                                {" • "}Cooler:{" "}
                                <span className="text-slate-700">{cfg.cooler || "—"}</span>
                              </div>
                            ) : (
                              <div className="text-[11px] text-slate-500">
                                Variant:{" "}
                                <span className="text-slate-700">{cfg.gpu_variant || "—"}</span>
                                {" • "}Driver:{" "}
                                <span className="text-slate-700">{cfg.driver_version || "—"}</span>
                                {" • "}CPU:{" "}
                                <span className="text-slate-700">{cfg.cpu || "—"}</span>
                                {" • "}OS: <span className="text-slate-700">{cfg.os || "—"}</span>
                                {" • "}HVCI:{" "}
                                <span className="text-slate-700">{cfg.hvci_status || "—"}</span>
                              </div>
                            )}
                            {obs.limitations && (
                              <div className="text-[11px] text-amber-800/90 italic">
                                Limitation: {obs.limitations}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-500 italic">
                    No verified primary observations ingested for this component yet.
                  </div>
                )}
              </div>
            );
          })()}
        </>
      )}
    </section>
  );
}
