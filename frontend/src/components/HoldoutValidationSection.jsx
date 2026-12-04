import { useCallback, useEffect, useMemo, useState } from "react";
import {
  formatMetricValue,
  formatSignedDelta,
  normalizeEvaluationPayload,
} from "../utils/evaluationViewModel";

function meanOrNull(nums) {
  if (!nums || nums.length === 0) return null;
  return nums.reduce((acc, val) => acc + val, 0) / nums.length;
}

const THERMAL_BADGE = {
  Stable: "bg-emerald-50 text-emerald-800 border-emerald-200",
  "High Thermal Load": "bg-amber-50 text-amber-800 border-amber-200",
  "CPU THROTTLING": "bg-orange-50 text-orange-800 border-orange-200",
  "GPU THROTTLING": "bg-red-50 text-red-800 border-red-200",
  "CRITICAL THROTTLE (CPU & GPU)": "bg-red-100 text-red-900 border-red-300",
};

/**
 * Live read-only Out-of-Sample Independent Holdout Validation panel sourced
 * directly from GET /evaluation/holdout.
 */
export default function HoldoutValidationSection({ backendUrl = "" }) {
  const [rawPayload, setRawPayload] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [gameFilter, setGameFilter] = useState("ALL");
  const [reloadTick, setReloadTick] = useState(0);

  const retryLoad = useCallback(() => {
    setLoading(true);
    setError(null);
    setReloadTick((t) => t + 1);
  }, []);

  useEffect(() => {
    let active = true;
    const base = String(
      backendUrl || import.meta.env.VITE_BACKEND_URL || "http://localhost:8000"
    ).replace(/\/+$/, "");

    fetch(`${base}/evaluation/holdout`)
      .then(async (res) => {
        if (!res.ok) {
          const errBody = await res.json().catch(() => null);
          throw new Error(
            errBody?.detail || `Holdout endpoint returned HTTP ${res.status}.`
          );
        }
        return res.json();
      })
      .then((json) => {
        if (!active) return;
        setRawPayload(json);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err?.message || "Failed to load independent holdout metrics.");
        setRawPayload(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [backendUrl, reloadTick]);

  const normalized = useMemo(
    () => normalizeEvaluationPayload(rawPayload),
    [rawPayload]
  );

  const rawCases = useMemo(
    () => (Array.isArray(rawPayload?.cases) ? rawPayload.cases : []),
    [rawPayload]
  );

  // Preserve thermal_status & source_url alongside normalized fields per case ID
  const caseMetaById = useMemo(() => {
    const map = {};
    for (const row of rawCases) {
      if (row?.id) {
        map[row.id] = {
          sourceUrl: row.source_url || null,
          thermalStatus: row.thermal_status || "Unknown",
        };
      }
    }
    return map;
  }, [rawCases]);

  const diagnostics = useMemo(() => {
    if (!normalized?.cases?.length) return null;
    const nonGpuThrottle = [];
    const gpuThrottle = [];
    for (const c of normalized.cases) {
      const thermal = caseMetaById[c.id]?.thermalStatus || "";
      if (thermal.includes("GPU THROTTLING")) {
        gpuThrottle.push(c);
      } else {
        nonGpuThrottle.push(c);
      }
    }
    return {
      nonGpuCount: nonGpuThrottle.length,
      nonGpuAvgMape: meanOrNull(
        nonGpuThrottle
          .map((c) => c.apeAvgPct)
          .filter((v) => typeof v === "number")
      ),
      nonGpuLowMape: meanOrNull(
        nonGpuThrottle
          .map((c) => c.ape1pctPct)
          .filter((v) => typeof v === "number")
      ),
      gpuCount: gpuThrottle.length,
      gpuAvgMape: meanOrNull(
        gpuThrottle.map((c) => c.apeAvgPct).filter((v) => typeof v === "number")
      ),
      gpuLowMape: meanOrNull(
        gpuThrottle
          .map((c) => c.ape1pctPct)
          .filter((v) => typeof v === "number")
      ),
    };
  }, [normalized, caseMetaById]);

  if (loading) {
    return (
      <section className="w-full bg-white border border-slate-200 rounded-2xl p-6 shadow-sm text-center space-y-2">
        <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
          Independent Out-of-Sample Holdout Validation
        </div>
        <p className="text-sm text-slate-600">
          Evaluating frozen prediction engine against live primary reviewer holdout cases...
        </p>
      </section>
    );
  }

  if (error) {
    return (
      <section className="w-full bg-white border border-red-200 rounded-2xl p-6 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-red-50 text-red-700 border border-red-200 inline-block">
              HOLDOUT VALIDATION UNAVAILABLE
            </span>
            <h2 className="text-base font-black text-slate-900 mt-1">
              Could not load live independent holdout metrics
            </h2>
            <p className="text-xs text-red-700">{error}</p>
          </div>
          <button
            type="button"
            onClick={retryLoad}
            className="px-3.5 py-2 text-xs font-bold rounded-lg bg-slate-900 text-white hover:bg-slate-800 transition"
          >
            Retry
          </button>
        </div>
      </section>
    );
  }

  if (!normalized || normalized.metadata.sampleSize === 0) {
    return (
      <section className="w-full bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-2">
        <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-slate-100 text-slate-700 border border-slate-200">
          INDEPENDENT HOLDOUT PENDING (N = 0)
        </span>
        <h2 className="text-base font-black text-slate-900">
          Independent Holdout Dataset is Empty
        </h2>
      </section>
    );
  }

  const {
    metadata,
    provenanceSummary,
    avgMetrics,
    lowMetrics,
    byGameEngine,
    cases,
    disclosures,
  } = normalized;

  const gameKeys = Object.keys(byGameEngine);
  const filteredCases = cases.filter(
    (c) => gameFilter === "ALL" || c.game === gameFilter
  );

  return (
    <section
      className="w-full bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-6"
      data-testid="holdout-validation-loaded"
    >
      {/* Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-3 border-b border-slate-100 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1.5">
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-indigo-50 text-indigo-800 border border-indigo-200">
              INDEPENDENT OUT-OF-SAMPLE HOLDOUT (N = {metadata.sampleSize})
            </span>
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-emerald-50 text-emerald-800 border border-emerald-200">
              {provenanceSummary.holdoutStatus}
            </span>
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-slate-100 text-slate-700 border border-slate-200">
              Zero Parameter Tuning
            </span>
          </div>
          <h2 className="text-xl font-black text-slate-900 tracking-tight">
            Independent Out-of-Sample Holdout Validation (<code>GET /evaluation/holdout</code>)
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Evaluated live against {metadata.sampleSize} primary TechPowerUp review benchmarks never used in calibration.
          </p>
        </div>

        <div className="text-left md:text-right text-[11px] text-slate-500 space-y-0.5">
          <div>
            Engine Version:{" "}
            <strong className="text-slate-800 font-mono">
              {metadata.engineVersion}
            </strong>
          </div>
          <div>
            Dataset Role:{" "}
            <strong className="text-indigo-700">
              {metadata.datasetRole === "independent_validation"
                ? "Independent Out-of-Sample Holdout"
                : metadata.datasetRole}
            </strong>
          </div>
          <div>
            Evaluator Mode:{" "}
            <strong className="text-slate-700">{metadata.evaluationMode}</strong>
          </div>
        </div>
      </div>

      {/* Aggregate Dual Metrics */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="space-y-2">
          <div className="text-xs font-bold text-slate-700 uppercase tracking-wider">
            Average FPS Holdout Metrics (N = {avgMetrics.n ?? metadata.sampleSize})
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">MAE</div>
              <div className="text-lg font-black text-slate-900 mt-0.5">
                {formatMetricValue(avgMetrics.mae, { decimals: 2, suffix: " FPS" })}
              </div>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">RMSE</div>
              <div className="text-lg font-black text-slate-900 mt-0.5">
                {formatMetricValue(avgMetrics.rmse, { decimals: 2, suffix: " FPS" })}
              </div>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">MAPE</div>
              <div className="text-lg font-black text-indigo-700 mt-0.5">
                {formatMetricValue(avgMetrics.mape, { decimals: 2, suffix: "%" })}
              </div>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">R²</div>
              <div className="text-lg font-black text-indigo-700 mt-0.5">
                {formatMetricValue(avgMetrics.r2, { decimals: 4 })}
              </div>
            </div>
          </div>
        </div>

        <div className="space-y-2">
          <div className="text-xs font-bold text-slate-700 uppercase tracking-wider">
            1% Low FPS Holdout Metrics (N = {lowMetrics.n ?? metadata.sampleSize})
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">MAE</div>
              <div className="text-lg font-black text-slate-900 mt-0.5">
                {formatMetricValue(lowMetrics.mae, { decimals: 2, suffix: " FPS" })}
              </div>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">RMSE</div>
              <div className="text-lg font-black text-slate-900 mt-0.5">
                {formatMetricValue(lowMetrics.rmse, { decimals: 2, suffix: " FPS" })}
              </div>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">MAPE</div>
              <div className="text-lg font-black text-indigo-700 mt-0.5">
                {formatMetricValue(lowMetrics.mape, { decimals: 2, suffix: "%" })}
              </div>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
              <div className="text-[10px] font-bold text-slate-400 uppercase">R²</div>
              <div className="text-lg font-black text-amber-700 mt-0.5">
                {formatMetricValue(lowMetrics.r2, { decimals: 4 })}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Honest Stratified Diagnostic Finding */}
      {diagnostics && (
        <div className="p-4 rounded-xl bg-amber-50/70 border border-amber-200 text-xs text-amber-950 space-y-1.5">
          <div className="font-black uppercase tracking-wider text-[11px] text-amber-900">
            Stratified Diagnostic Finding — Unmodified Engine Limitation Exposed
          </div>
          <p className="leading-relaxed">
            <strong>Sub-450W Non-GPU-Throttled Cohort ({diagnostics.nonGpuCount} cases):</strong>{" "}
            Mean Avg FPS APE{" "}
            <strong className="font-mono">
              {formatMetricValue(diagnostics.nonGpuAvgMape, { decimals: 2, suffix: "%" })}
            </strong>{" "}
            | Mean 1% Low APE{" "}
            <strong className="font-mono">
              {formatMetricValue(diagnostics.nonGpuLowMape, { decimals: 2, suffix: "%" })}
            </strong>
            .{" "}
            {diagnostics.gpuCount > 0 && (
              <>
                <strong>450W GPU-Throttled Cohort ({diagnostics.gpuCount} RTX 4090 cases):</strong>{" "}
                Mean Avg FPS APE{" "}
                <strong className="font-mono">
                  {formatMetricValue(diagnostics.gpuAvgMape, { decimals: 2, suffix: "%" })}
                </strong>{" "}
                | Mean 1% Low APE{" "}
                <strong className="font-mono">
                  {formatMetricValue(diagnostics.gpuLowMape, { decimals: 2, suffix: "%" })}
                </strong>
                . The analytical Lumped-Element Thermal Model (LETM) uses a fixed{" "}
                <code>gpu_tdp / 280.0</code> divisor, triggering synthetic{" "}
                <code>GPU THROTTLING</code> on 450W flagship cards at 30°C Malaysian ambient.
              </>
            )}
          </p>
        </div>
      )}

      {/* Filter Bar & Holdout Table */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setGameFilter("ALL")}
              className={`px-3 py-1.5 text-xs font-bold rounded-lg border transition ${
                gameFilter === "ALL"
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
              }`}
            >
              All Games ({cases.length})
            </button>
            {gameKeys.map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => setGameFilter(g)}
                className={`px-3 py-1.5 text-xs font-bold rounded-lg border transition ${
                  gameFilter === g
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                }`}
              >
                {g} ({byGameEngine[g]?.count || 0})
              </button>
            ))}
          </div>

          <span className="text-[11px] text-slate-500">
            Showing <strong>{filteredCases.length}</strong> of{" "}
            <strong>{cases.length}</strong> holdout benchmarks
          </span>
        </div>

        <div className="overflow-x-auto border border-slate-200 rounded-xl">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                <th className="py-2.5 px-3">ID</th>
                <th className="py-2.5 px-3">Hardware Config</th>
                <th className="py-2.5 px-3">Workload</th>
                <th className="py-2.5 px-3 text-right">Avg (Ref / Pred)</th>
                <th className="py-2.5 px-3 text-right">Avg APE</th>
                <th className="py-2.5 px-3 text-right">1% Low (Ref / Pred)</th>
                <th className="py-2.5 px-3 text-right">1% APE</th>
                <th className="py-2.5 px-3">LETM Status</th>
                <th className="py-2.5 px-3">Primary Evidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredCases.map((c) => {
                const meta = caseMetaById[c.id] || {};
                const thermalStatus = meta.thermalStatus || "Unknown";
                const thermalBadge =
                  THERMAL_BADGE[thermalStatus] ||
                  "bg-slate-100 text-slate-700 border-slate-200";
                return (
                  <tr key={c.id} className="hover:bg-slate-50/70">
                    <td className="py-2.5 px-3 font-mono font-bold text-slate-800 whitespace-nowrap">
                      {c.id}
                    </td>
                    <td className="py-2.5 px-3 text-slate-800 font-medium">
                      {c.hardware}
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap text-slate-700">
                      {c.game}{" "}
                      <span className="text-slate-400">({c.res})</span>
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono whitespace-nowrap">
                      <span className="font-bold text-slate-900">
                        {formatMetricValue(c.actualAvg, { decimals: 1 })}
                      </span>{" "}
                      /{" "}
                      <span className="text-indigo-700 font-bold">
                        {formatMetricValue(c.predAvg, { decimals: 1 })}
                      </span>{" "}
                      <span className="text-[10px] text-slate-500">
                        ({formatSignedDelta(c.errorAvgFps, 1)})
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono font-bold text-slate-800 whitespace-nowrap">
                      {formatMetricValue(c.apeAvgPct, { decimals: 2, suffix: "%" })}
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono whitespace-nowrap">
                      <span className="font-bold text-slate-900">
                        {formatMetricValue(c.actual1pct, { decimals: 1 })}
                      </span>{" "}
                      /{" "}
                      <span className="text-indigo-700 font-bold">
                        {formatMetricValue(c.pred1pct, { decimals: 1 })}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-right font-mono font-bold text-slate-800 whitespace-nowrap">
                      {formatMetricValue(c.ape1pctPct, { decimals: 2, suffix: "%" })}
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <span
                        className={`px-2 py-0.5 text-[10px] font-bold rounded border ${thermalBadge}`}
                      >
                        {thermalStatus}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      {meta.sourceUrl ? (
                        <a
                          href={meta.sourceUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-indigo-700 font-bold hover:underline"
                          title={c.sourceTitle}
                        >
                          TechPowerUp ↗
                        </a>
                      ) : (
                        <span className="text-slate-400">{c.sourceTitle}</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Disclosure */}
      <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-[11px] text-slate-600 space-y-1">
        <div>
          <strong>Holdout Scope Disclosure:</strong> {disclosures.calibrationScope}
        </div>
        <div>
          <strong>Thermal Model Disclosure:</strong> {disclosures.thermalStatus}
        </div>
      </div>
    </section>
  );
}
