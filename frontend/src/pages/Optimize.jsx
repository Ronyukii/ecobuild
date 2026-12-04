// frontend/src/pages/Optimize.jsx
import { useState } from "react";
import { Link } from "react-router-dom";
import { GAMES } from "../constants";
import {
  extractApiErrorMessage,
  formatPricingPresentation,
  getCompatibilityPresentation,
  resolveOptimizationTransition,
  toPositiveFiniteNumber,
} from "../utils/uiStateHelpers";

const EXAMPLE_PROMPTS = [
  "12400f 4060 3.5k",
  "r7 7800x3d 1440p wukong under 6.5k",
  "bajet 4k valo compact itx",
  "r5 5600 4070s 32gb ram 1tb",
];

export default function Optimize({
  setBuild,
  setGame,
  setRes,
  backendUrl,
  initialResult = null,
}) {
  const [prompt, setPrompt] = useState("");
  const [budget, setBudget] = useState("");
  const [resolution, setResolution] = useState("1080p");
  const [optState, setOptState] = useState({
    status: initialResult ? "success" : "idle",
    result: initialResult,
    error: null,
  });
  const [showLiveAudit, setShowLiveAudit] = useState(true);
  const [showArchitectureExplainer, setShowArchitectureExplainer] = useState(false);

  const loading = optState.status === "loading";
  const optimizedResult = optState.result;
  const error = optState.error;

  const handleOptimize = async (e) => {
    e.preventDefault();
    if (!prompt.trim() && !budget) {
      setOptState((prev) =>
        resolveOptimizationTransition(prev, {
          type: "error",
          error:
            "Please enter a budget target (e.g. 3500) or describe your build (e.g. 'i5 12400f with RTX 4060').",
        })
      );
      return;
    }

    setOptState((prev) => resolveOptimizationTransition(prev, { type: "start" }));

    const targetUrl = backendUrl || "http://localhost:8000";

    try {
      const res = await fetch(`${targetUrl}/optimize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: prompt.trim() || null,
          budget: budget ? parseFloat(budget) : null,
          resolution: resolution,
          ambient_temp: 30.0,
        }),
      });

      if (!res.ok) {
        const errJson = await res.json().catch(() => null);
        throw new Error(extractApiErrorMessage(errJson, `Server returned HTTP ${res.status}`));
      }

      const data = await res.json();
      setOptState((prev) =>
        resolveOptimizationTransition(prev, { type: "success", result: data })
      );
    } catch (err) {
      console.error("Optimize Error:", err);
      const errMsg = err.message.includes("Failed to fetch")
        ? "Unable to reach EcoBuild API. If the hosted backend is waking up from sleep, please wait ~20 seconds and try again."
        : err.message;
      setOptState((prev) =>
        resolveOptimizationTransition(prev, { type: "error", error: errMsg })
      );
    }
  };

  const handleApplyToBuilder = () => {
    if (!optimizedResult) return;
    setBuild({
      cpu: optimizedResult.cpu.cpu_id,
      mobo: optimizedResult.mobo.mobo_id,
      gpu: optimizedResult.gpu.gpu_id,
      cooler: optimizedResult.cooler.cooler_id,
      case: optimizedResult.case.case_id,
      ram: optimizedResult.ram.ram_id,
      psu: optimizedResult.psu.psu_id,
      storage: optimizedResult.storage.storage_id,
    });
    if (setRes) setRes(optimizedResult.resolution || resolution);
    if (setGame && optimizedResult.target_game && GAMES.includes(optimizedResult.target_game)) {
      setGame(optimizedResult.target_game);
    }
  };

  const compat = optimizedResult
    ? getCompatibilityPresentation(optimizedResult.compatibility)
    : null;
  const optTotalPrice = optimizedResult
    ? toPositiveFiniteNumber(optimizedResult.total_price_rm)
    : null;

  const checkBadgeClass = (status) => {
    if (status === "INCOMPATIBLE") return "bg-red-100 text-red-700 border-red-200";
    if (status === "UNVERIFIED") return "bg-sky-100 text-sky-800 border-sky-200";
    if (status === "WARNING") return "bg-amber-100 text-amber-800 border-amber-200";
    return "bg-emerald-100 text-emerald-700 border-emerald-200";
  };

  return (
    <div className="max-w-6xl mx-auto px-4 py-8 space-y-8 text-slate-800">
      {/* Header */}
      <div>
        <div className="flex items-center gap-2 mb-2">
          <span className="px-2.5 py-0.5 text-xs font-bold rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
            Decision Support System (DSS)
          </span>
          <span className="px-2.5 py-0.5 text-xs font-bold rounded bg-slate-100 text-slate-700 border border-slate-200">
            Branch-and-Bound Solver &amp; NLP Intent
          </span>
        </div>
        <h1 className="text-3xl font-black text-slate-900 tracking-tight">
          Intelligent System Auto-Optimizer
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Specify a budget ceiling, describe desired components in natural language, or combine both.
          Our Branch-and-Bound solver filters combinations through our compatibility checks and
          maximizes estimated multi-game performance across the catalog.
        </p>
      </div>

      {/* Input Formulation Card */}
      <form
        onSubmit={handleOptimize}
        className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-5"
      >
        <div className="grid grid-cols-1 md:grid-cols-12 gap-5">
          {/* Natural Language Prompt */}
          <div className="md:col-span-8 space-y-1.5">
            <label className="text-xs font-bold text-slate-700 uppercase tracking-wider block">
              Describe Your Desired Build (Natural Language Prompt)
            </label>
            <input
              type="text"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder='e.g., "12400f 4060 3.5k", "r7 7800x3d 1440p wukong under 6.5k", or "bajet 4k valo itx"'
              className="w-full bg-slate-50 border border-slate-200 text-sm font-medium rounded-xl p-3 outline-none focus:border-emerald-500 transition"
            />
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Try quick prompt:
              </span>
              {EXAMPLE_PROMPTS.map((ex) => (
                <button
                  key={ex}
                  type="button"
                  onClick={() => setPrompt(ex)}
                  className="px-2 py-0.5 text-[11px] font-semibold rounded-md bg-slate-100 hover:bg-emerald-50 hover:text-emerald-700 text-slate-600 border border-slate-200 transition"
                >
                  {ex}
                </button>
              ))}
            </div>
            <p className="text-[11px] text-slate-400">
              Supports casual shorthands (12400f, r5 5600, 4070s, b580), budgets (3.5k, bajet 4k),
              resolutions (1440p, 4K), games, RAM/SSD sizes, and ITX compact preference.
            </p>
          </div>

          {/* Budget Target */}
          <div className="md:col-span-4 space-y-1.5">
            <label className="text-xs font-bold text-slate-700 uppercase tracking-wider block">
              Budget Target (Optional)
            </label>
            <div className="relative">
              <span className="absolute left-3 top-3 text-sm font-bold text-slate-400">RM</span>
              <input
                type="number"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                placeholder="e.g., 3500"
                className="w-full bg-slate-50 border border-slate-200 text-sm font-bold rounded-xl p-3 pl-11 outline-none focus:border-emerald-500 transition"
              />
            </div>
            <p className="text-[11px] text-slate-400">
              Leave blank to find the most cost-effective compatible build for your prompt.
            </p>
          </div>
        </div>

        {/* Resolution Selector & Submit */}
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 pt-3 border-t border-slate-100">
          <div className="flex items-center gap-3">
            <span className="text-xs font-bold text-slate-500 uppercase">Target Resolution:</span>
            {["1080p", "1440p", "4K"].map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setResolution(r)}
                className={`px-3 py-1.5 text-xs font-bold rounded-lg border transition ${
                  resolution === r
                    ? "bg-slate-900 text-white border-slate-900 shadow-sm"
                    : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
              >
                {r}
              </button>
            ))}
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full sm:w-auto px-6 py-3 bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-bold rounded-xl shadow-sm transition disabled:opacity-50"
          >
            {loading ? "Synthesizing Combinations..." : "🚀 Run Heuristic Optimizer"}
          </button>
        </div>

        {error && (
          <div className="p-3.5 bg-red-50 border border-red-200 text-red-700 text-xs rounded-xl font-medium leading-relaxed">
            ⚠️ {error}
          </div>
        )}
      </form>

      {/* Results View (Renders once optimized) */}
      {optimizedResult && (
        <div className="space-y-6">
          {/* Summary Banner */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2 mb-1">
                <span className="text-xs font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                  CONFIGURATION SYNTHESIZED
                </span>
                <span
                  data-compatibility-status={compat.status}
                  className={`text-xs font-bold px-2 py-0.5 rounded border ${compat.badgeClass}`}
                >
                  {compat.status} • {compat.label}
                </span>
                <span className="text-xs text-slate-400 font-mono">
                  Composite Index: {optimizedResult.composite_gaming_score} pts
                </span>
              </div>
              <h2 className="text-2xl font-black text-slate-900">
                {optimizedResult.cpu.name} + {optimizedResult.gpu.name}
              </h2>
              <p className="text-xs text-slate-500">{compat.summary}</p>
            </div>

            <div className="flex items-center gap-4">
              <div className="text-right">
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                  {optimizedResult.pricing_source || "Estimated Total"}
                </span>
                <span className="text-3xl font-black text-slate-900">
                  {optTotalPrice !== null ? `RM ${optTotalPrice.toFixed(2)}` : "Unavailable"}
                </span>
              </div>
              <Link
                to="/builder"
                onClick={handleApplyToBuilder}
                className="px-5 py-3 bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs rounded-xl shadow-sm transition"
              >
                Apply to System Builder →
              </Link>
            </div>
          </div>

          {/* Explicit Compatibility Warnings & Unverified Checks Banner */}
          {(compat.status !== "COMPATIBLE" ||
            compat.nonCompatibleChecks.length > 0 ||
            compat.warnings.length > 0) && (
            <div className={`border rounded-2xl p-5 space-y-2.5 ${compat.panelClass}`}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-extrabold uppercase tracking-wider">
                  Compatibility &amp; Verification Notices ({compat.status})
                </h3>
                {compat.counts && (
                  <span className="text-[11px] font-semibold">
                    Compatible: {compat.counts.compatible} • Warning: {compat.counts.warning} •
                    Unverified: {compat.counts.unverified} • Incompatible:{" "}
                    {compat.counts.incompatible}
                  </span>
                )}
              </div>

              {compat.nonCompatibleChecks.length > 0 ? (
                <ul className="space-y-1.5 text-xs">
                  {compat.nonCompatibleChecks.map((chk, idx) => (
                    <li key={chk.check_id || idx} className="flex items-start gap-2">
                      <span
                        className={`text-[10px] font-bold px-1.5 py-0.5 rounded border shrink-0 mt-0.5 ${checkBadgeClass(
                          chk.status
                        )}`}
                      >
                        {chk.status}
                      </span>
                      <span>{chk.message}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <ul className="list-disc list-inside space-y-1 text-xs">
                  {compat.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {/* Catalog Performance Grid */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-4">
            <div className="flex justify-between items-center border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  Estimated Multi-Game Performance ({resolution})
                </h3>
                <p className="text-xs text-slate-500">
                  Evaluated using a geometric mean index across catalog workloads to avoid
                  single-game optimization bias.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {Object.entries(optimizedResult.catalog_game_fps || {}).map(([gameName, fps]) => (
                <div key={gameName} className="p-3.5 bg-slate-50 rounded-xl border border-slate-100">
                  <span className="text-xs font-bold text-slate-700 block truncate">{gameName}</span>
                  <div className="mt-1 flex items-baseline gap-1">
                    <span className="text-2xl font-black text-emerald-600">{fps}</span>
                    <span className="text-xs font-bold text-slate-400">FPS</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Component BOM List */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-3">
            <h3 className="text-base font-bold text-slate-900 mb-2">
              Synthesized Bill of Materials
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              {[
                { key: "cpu", label: "Processor", item: optimizedResult.cpu },
                { key: "mobo", label: "Motherboard", item: optimizedResult.mobo },
                { key: "gpu", label: "Graphics Card", item: optimizedResult.gpu },
                { key: "ram", label: "Memory (RAM)", item: optimizedResult.ram },
                { key: "cooler", label: "CPU Cooler", item: optimizedResult.cooler },
                { key: "case", label: "Chassis", item: optimizedResult.case },
                { key: "psu", label: "Power Supply", item: optimizedResult.psu },
                { key: "storage", label: "Storage", item: optimizedResult.storage },
              ].map(({ key, label, item }) => {
                const cp = optimizedResult.component_pricing?.[key];
                const pricingSource = cp
                  ? {
                      data_status: cp.data_status,
                      is_live_price: cp.is_live_price,
                      price_rm: cp.price_rm,
                      msrp_rm: cp.msrp_rm ?? item?.msrp ?? item?.price,
                      best_platform: cp.best_platform,
                      platform: cp.price_source ?? cp.best_platform,
                    }
                  : item;
                const pricing = formatPricingPresentation(pricingSource || {});

                return (
                  <div
                    key={label}
                    className="p-3 bg-slate-50 rounded-xl border border-slate-100 flex justify-between items-center"
                  >
                    <div>
                      <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
                        {label}
                      </span>
                      <span className="font-bold text-slate-800">{item?.name || "Unknown"}</span>
                      <span
                        className={`text-[9px] font-bold block mt-0.5 ${
                          pricing.isLive
                            ? "text-emerald-600"
                            : pricing.tone === "amber"
                              ? "text-amber-700"
                              : "text-slate-400"
                        }`}
                      >
                        {pricing.isLive && pricing.bestPlatform
                          ? `Live • ${pricing.bestPlatform}`
                          : pricing.badgeText}
                      </span>
                    </div>
                    <span className="font-extrabold text-slate-900 font-mono">
                      {pricing.priceText}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Live Execution & Decision Audit Drawer */}
          <div className="border border-slate-200 rounded-2xl bg-white overflow-hidden shadow-sm">
            <button
              onClick={() => setShowLiveAudit(!showLiveAudit)}
              className="w-full flex justify-between items-center p-4 bg-slate-50 hover:bg-slate-100 transition text-slate-800 text-xs font-bold"
            >
              <span className="flex items-center gap-2">
                <span className="text-emerald-600 font-mono">🔍</span>
                <span>How the Optimizer Chose These Parts (Decision Audit)</span>
              </span>
              <span className="text-slate-400">
                {showLiveAudit ? "Hide Details ▲" : "Inspect Audit ▼"}
              </span>
            </button>

            {showLiveAudit && (
              <div className="p-5 space-y-4 border-t border-slate-200 text-xs text-slate-600 bg-white">
                {/* Intent Parsing */}
                <div>
                  <h4 className="font-bold text-slate-800 uppercase tracking-wider text-[11px] mb-1">
                    1. Natural Language Intent Extraction
                  </h4>
                  <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                    {optimizedResult.optimizer_telemetry?.natural_language_audit?.parsing_notes
                      ?.length > 0 ? (
                      optimizedResult.optimizer_telemetry.natural_language_audit.parsing_notes.map(
                        (note, i) => (
                          <div key={i} className="text-emerald-700 flex items-center gap-1.5 font-medium">
                            <span>✓</span> {note}
                          </div>
                        )
                      )
                    ) : (
                      <div className="text-slate-400 italic">
                        No specific prompt constraints detected; pure budget ceiling optimization
                        applied.
                      </div>
                    )}
                  </div>
                </div>

                {/* Combinatorial Pruning Funnel */}
                <div>
                  <h4 className="font-bold text-slate-800 uppercase tracking-wider text-[11px] mb-1">
                    2. Combinatorial Search Space Pruning
                  </h4>
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-2 text-center">
                    <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-100">
                      <span className="text-[10px] text-slate-400 block font-bold">Search Space</span>
                      <span className="text-sm font-black text-slate-800 font-mono">
                        {optimizedResult.optimizer_telemetry?.search_space_pruning?.primary_combinations}{" "}
                        Pairs
                      </span>
                    </div>
                    <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-100">
                      <span className="text-[10px] text-slate-400 block font-bold">
                        Pruned by Budget
                      </span>
                      <span className="text-sm font-black text-amber-600 font-mono">
                        {
                          optimizedResult.optimizer_telemetry?.search_space_pruning
                            ?.pruned_by_budget_limit
                        }
                      </span>
                    </div>
                    <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-100">
                      <span className="text-[10px] text-slate-400 block font-bold">
                        Physical Clearance
                      </span>
                      <span className="text-sm font-black text-red-600 font-mono">
                        {
                          optimizedResult.optimizer_telemetry?.search_space_pruning
                            ?.pruned_by_physical_clearance
                        }
                      </span>
                    </div>
                    <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-100">
                      <span className="text-[10px] text-slate-400 block font-bold">
                        All Compat Gates
                      </span>
                      <span className="text-sm font-black text-rose-700 font-mono">
                        {optimizedResult.optimizer_telemetry?.search_space_pruning
                          ?.pruned_by_compatibility_total ??
                          optimizedResult.optimizer_telemetry?.search_space_pruning
                            ?.pruned_by_physical_clearance}
                      </span>
                    </div>
                    <div className="p-2.5 bg-slate-50 rounded-lg border border-slate-100">
                      <span className="text-[10px] text-slate-400 block font-bold">
                        Simulated Builds
                      </span>
                      <span className="text-sm font-black text-emerald-600 font-mono">
                        {
                          optimizedResult.optimizer_telemetry?.search_space_pruning
                            ?.feasible_candidates_simulated
                        }
                      </span>
                    </div>
                  </div>
                </div>

                {/* Component Selection Rationales */}
                <div>
                  <h4 className="font-bold text-slate-800 uppercase tracking-wider text-[11px] mb-1">
                    3. Component Selection Rationales
                  </h4>
                  <ul className="space-y-1.5 p-3 bg-slate-50 rounded-xl border border-slate-100 text-[11px]">
                    {Object.entries(optimizedResult.optimizer_telemetry?.selection_rationales || {}).map(
                      ([comp, text]) => (
                        <li key={comp} className="flex items-start gap-2">
                          <span className="text-emerald-600 font-bold">→</span>
                          <span>{text}</span>
                        </li>
                      )
                    )}
                  </ul>
                </div>

                {optimizedResult.optimizer_telemetry?.assumptions_and_disclosures?.length > 0 && (
                  <div>
                    <h4 className="font-bold text-slate-800 uppercase tracking-wider text-[11px] mb-1">
                      4. Assumptions &amp; Verification Disclosures
                    </h4>
                    <ul className="space-y-1 p-3 bg-amber-50/70 rounded-xl border border-amber-200 text-[11px] text-amber-900">
                      {optimizedResult.optimizer_telemetry.assumptions_and_disclosures.map(
                        (note, idx) => (
                          <li key={idx}>• {note}</li>
                        )
                      )}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Permanently Visible Underlying Optimizer Architecture Explainer */}
      <div className="border border-slate-200 rounded-2xl bg-white overflow-hidden shadow-sm">
        <button
          onClick={() => setShowArchitectureExplainer(!showArchitectureExplainer)}
          className="w-full flex justify-between items-center p-4 bg-slate-50 hover:bg-slate-100 transition text-slate-800 text-xs font-bold"
        >
          <span className="flex items-center gap-2">
            <span className="text-slate-500 font-mono">⚙️</span>
            <span>Underlying Engine Architecture: Branch-and-Bound &amp; Compatibility Checks</span>
          </span>
          <span className="text-slate-400">
            {showArchitectureExplainer ? "Hide Architecture ▲" : "View Engine Architecture ▼"}
          </span>
        </button>

        {showArchitectureExplainer && (
          <div className="p-6 space-y-5 border-t border-slate-200 text-xs text-slate-600 leading-relaxed bg-white">
            <div>
              <h4 className="font-bold text-slate-900 text-sm mb-1">
                Constrained Branch-and-Bound Build Optimization
              </h4>
              <p className="text-slate-500 text-xs leading-relaxed">
                Rather than evaluating every theoretical combination via brute force, the optimizer
                solves a constrained combinatorial PC-building problem via Branch-and-Bound:
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                <span className="text-emerald-700 font-bold block text-xs">
                  1. Budget Envelope Bound
                </span>
                <p className="text-[11px] text-slate-500">
                  Computes dynamic minimum-cost lower bounds directly from active catalog pricing. If
                  the minimum viable cost of remaining categories exceeds the budget ceiling, the
                  branch is culled immediately.
                </p>
              </div>

              <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                <span className="text-emerald-700 font-bold block text-xs">
                  2. Geometric Mean FPS Index
                </span>
                <p className="text-[11px] text-slate-500">
                  Computes a scale-independent geometric mean normalized across Cyberpunk 2077,
                  Elden Ring, CS2, and Valorant.
                </p>
              </div>

              <div className="p-3 bg-slate-50 rounded-xl border border-slate-100 space-y-1">
                <span className="text-emerald-700 font-bold block text-xs">
                  3. Physical &amp; Electrical Compatibility Checks
                </span>
                <p className="text-[11px] text-slate-500">
                  Evaluates socket, form factor, RAM, cooler, GPU, PSU, and storage rules across
                  four explicit states (Compatible, Warning, Unverified, Incompatible).
                </p>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
