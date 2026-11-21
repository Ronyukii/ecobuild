import { useEffect, useState } from "react";
import {
  PROVENANCE_CALIBRATION_IN_SAMPLE,
  PROVENANCE_INTERNAL_CALIBRATION_ANCHOR,
  PROVENANCE_UNCLASSIFIED,
  fetchEvaluationMetrics,
  formatCaseProvenanceLabel,
  formatMetricValue,
  formatSignedDelta,
  normalizeEvaluationPayload,
} from "../utils/evaluationViewModel";

export function EvaluationReportView({
  data,
  loading = false,
  error = null,
  onRetry = null,
}) {
  const [selectedGame, setSelectedGame] = useState("ALL");
  const [provenanceFilter, setProvenanceFilter] = useState("ALL");
  const [selectedRow, setSelectedRow] = useState(null);

  if (loading) {
    return (
      <div
        className="w-full bg-white border border-slate-200 rounded-2xl p-6 shadow-sm text-center space-y-2 mt-8"
        data-testid="evaluation-loading"
      >
        <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
          In-Sample Model Calibration Audit
        </div>
        <p className="text-sm text-slate-600">
          Loading live evaluation metrics from backend evaluator...
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div
        className="w-full bg-white border border-red-200 rounded-2xl p-6 shadow-sm space-y-3 mt-8"
        data-testid="evaluation-error"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-1">
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-red-50 text-red-700 border border-red-200 inline-block">
              EVALUATION METRICS UNAVAILABLE
            </span>
            <h2 className="text-lg font-black text-slate-900">
              Could not load live calibration evaluation metrics
            </h2>
            <p className="text-xs text-red-700">{error}</p>
          </div>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="px-3.5 py-2 text-xs font-bold rounded-lg bg-slate-900 text-white hover:bg-slate-800 transition"
            >
              Retry
            </button>
          )}
        </div>
        <p className="text-[11px] text-slate-500">
          Metrics are sourced dynamically from the backend evaluator without fallback placeholder statistics.
        </p>
      </div>
    );
  }

  const normalized = normalizeEvaluationPayload(data);
  if (!normalized) {
    return (
      <div
        className="w-full bg-white border border-slate-200 rounded-2xl p-6 shadow-sm text-center space-y-1 mt-8"
        data-testid="evaluation-empty"
      >
        <h2 className="text-base font-bold text-slate-900">
          No Evaluation Payload Available
        </h2>
        <p className="text-xs text-slate-500">
          Evaluation metrics have not been returned by the backend API yet.
        </p>
      </div>
    );
  }

  const {
    metadata,
    provenanceSummary,
    avgMetrics,
    lowMetrics,
    residualDistribution,
    byGameEngine,
    cases,
    maxPlotFps,
    disclosures,
  } = normalized;

  if (metadata.sampleSize === 0 || cases.length === 0) {
    return (
      <div
        className="w-full bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-4 mt-8"
        data-testid="evaluation-empty-dataset"
      >
        <div className="flex flex-wrap items-center gap-2">
          <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-amber-50 text-amber-800 border border-amber-200">
            IN-SAMPLE CALIBRATION AUDIT (N = 0)
          </span>
          <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-slate-100 text-slate-700 border border-slate-200">
            {provenanceSummary.holdoutStatus}
          </span>
        </div>
        <div>
          <h2 className="text-lg font-black text-slate-900">
            In-Sample Calibration Dataset is Empty
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            0 calibration benchmark records are currently present. Metrics cannot be computed until calibration records are loaded.
          </p>
        </div>
      </div>
    );
  }

  const gameKeys = Object.keys(byGameEngine);
  const filteredCases = cases.filter((c) => {
    const gameMatch = selectedGame === "ALL" || c.game === selectedGame;
    const provMatch =
      provenanceFilter === "ALL" || c.provenanceClass === provenanceFilter;
    return gameMatch && provMatch;
  });

  // Parity Plot Coordinate Space
  const plotWidth = 360;
  const plotHeight = 360;
  const padding = { top: 15, right: 15, bottom: 45, left: 50 };
  const innerWidth = plotWidth - padding.left - padding.right;
  const innerHeight = plotHeight - padding.top - padding.bottom;
  const scaleX = (val) => padding.left + (val / maxPlotFps) * innerWidth;
  const scaleY = (val) => padding.top + innerHeight - (val / maxPlotFps) * innerHeight;
  const tickStep = Math.round(maxPlotFps / 4);
  const ticks = [tickStep, tickStep * 2, tickStep * 3, maxPlotFps];

  return (
    <div
      className="w-full bg-white border border-slate-200 rounded-2xl p-6 shadow-sm space-y-6 mt-8"
      data-testid="evaluation-loaded"
    >
      {/* Section Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-3 border-b border-slate-100 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-1.5">
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-amber-50 text-amber-800 border border-amber-200">
              IN-SAMPLE CALIBRATION AUDIT (N = {metadata.sampleSize})
            </span>
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-emerald-50 text-emerald-800 border border-emerald-200">
              {provenanceSummary.provenancedCount} External Provenanced •{" "}
              {provenanceSummary.anchorCount} Internal Anchors
              {provenanceSummary.unclassifiedCount > 0
                ? ` • ${provenanceSummary.unclassifiedCount} Unclassified`
                : ""}
            </span>
            <span className="px-2.5 py-0.5 text-[10px] font-bold rounded bg-slate-100 text-slate-700 border border-slate-200">
              {provenanceSummary.holdoutStatus}
            </span>
          </div>
          <h2 className="text-xl font-black text-slate-900 tracking-tight">
            In-Sample Model Calibration Audit &amp; Residual Analysis
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Live evaluator audit across {provenanceSummary.totalCases} calibration configurations (not independent out-of-sample validation).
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
            <strong className="text-amber-700">
              In-Sample Calibration Only
            </strong>
          </div>
          <div>
            Evaluator Mode:{" "}
            <strong className="text-slate-700">{metadata.evaluationMode}</strong>
          </div>
        </div>
      </div>

      {/* Primary Statistical Metrics — Average FPS & 1% Low FPS */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">
            Average FPS Calibration Metrics (N = {avgMetrics.n ?? metadata.sampleSize})
          </span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              Avg FPS MAPE
            </div>
            <div className="text-2xl font-black text-emerald-600 mt-1">
              {formatMetricValue(avgMetrics.mape, { decimals: 2, suffix: "%" })}
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5">
              Mean Absolute Percentage Error
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              Avg FPS R²
            </div>
            <div className="text-2xl font-black text-emerald-600 mt-1">
              {formatMetricValue(avgMetrics.r2, { decimals: 4 })}
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5">
              In-Sample Coefficient of Det.
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              Avg FPS MAE
            </div>
            <div className="text-2xl font-black text-emerald-600 mt-1">
              {formatMetricValue(avgMetrics.mae, { decimals: 2, suffix: " FPS" })}
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5">
              RMSE:{" "}
              {formatMetricValue(avgMetrics.rmse, { decimals: 2, suffix: " FPS" })}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              Residual Direction
            </div>
            <div className="text-base font-black text-slate-800 mt-2">
              {residualDistribution.balancedStatus}
            </div>
            <div className="text-[11px] text-slate-500 mt-0.5">
              Under vs. Over-predictions (Avg FPS)
            </div>
          </div>
        </div>

        <div className="flex items-center justify-between pt-1">
          <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">
            1% Low FPS Calibration Metrics (N = {lowMetrics.n ?? "Unavailable"})
          </span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              1% Low MAPE
            </div>
            <div className="text-xl font-black text-sky-700 mt-1">
              {formatMetricValue(lowMetrics.mape, { decimals: 2, suffix: "%" })}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              1% Low R²
            </div>
            <div className="text-xl font-black text-sky-700 mt-1">
              {formatMetricValue(lowMetrics.r2, { decimals: 4 })}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              1% Low MAE
            </div>
            <div className="text-xl font-black text-sky-700 mt-1">
              {formatMetricValue(lowMetrics.mae, { decimals: 2, suffix: " FPS" })}
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-100">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
              1% Low RMSE
            </div>
            <div className="text-xl font-black text-sky-700 mt-1">
              {formatMetricValue(lowMetrics.rmse, { decimals: 2, suffix: " FPS" })}
            </div>
          </div>
        </div>
      </div>

      {/* Parity Plot and Disaggregated Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 p-4 rounded-xl bg-slate-50 border border-slate-100 flex flex-col justify-between">
          <div>
            <div className="flex justify-between items-center mb-1">
              <span className="text-xs font-bold text-slate-800 uppercase tracking-wider">
                Parity Plot (y = x)
              </span>
              <span className="text-[10px] text-slate-400 font-mono">
                0 to {maxPlotFps} FPS
              </span>
            </div>
            <p className="text-[11px] text-slate-500 leading-tight mb-2">
              Points near the diagonal indicate close agreement. Squares denote internal calibration anchors; circles denote externally provenanced cases.
            </p>
          </div>

          <div className="w-full flex justify-center py-1">
            <svg
              width={plotWidth}
              height={plotHeight}
              viewBox={`0 0 ${plotWidth} ${plotHeight}`}
              className="overflow-visible select-none"
            >
              <rect
                x={padding.left}
                y={padding.top}
                width={innerWidth}
                height={innerHeight}
                fill="#ffffff"
                rx="6"
                stroke="#cbd5e1"
              />

              {ticks.map((tick) => {
                const xPos = scaleX(tick);
                const yPos = scaleY(tick);
                return (
                  <g key={tick} className="text-[9px] font-mono">
                    <line
                      x1={xPos}
                      y1={padding.top}
                      x2={xPos}
                      y2={padding.top + innerHeight}
                      stroke="#f1f5f9"
                      strokeWidth="1"
                    />
                    <line
                      x1={padding.left}
                      y1={yPos}
                      x2={padding.left + innerWidth}
                      y2={yPos}
                      stroke="#f1f5f9"
                      strokeWidth="1"
                    />
                    <text
                      x={xPos}
                      y={padding.top + innerHeight + 14}
                      textAnchor="middle"
                      fill="#64748b"
                    >
                      {tick}
                    </text>
                    <text
                      x={padding.left - 6}
                      y={yPos + 3}
                      textAnchor="end"
                      fill="#64748b"
                    >
                      {tick}
                    </text>
                  </g>
                );
              })}

              <text
                x={padding.left - 6}
                y={padding.top + innerHeight + 3}
                textAnchor="end"
                fill="#64748b"
                className="text-[9px] font-mono"
              >
                0
              </text>
              <text
                x={padding.left}
                y={padding.top + innerHeight + 14}
                textAnchor="middle"
                fill="#64748b"
                className="text-[9px] font-mono"
              >
                0
              </text>

              <line
                x1={scaleX(0)}
                y1={scaleY(0)}
                x2={scaleX(maxPlotFps)}
                y2={scaleY(maxPlotFps)}
                stroke="#10b981"
                strokeWidth="2"
                strokeDasharray="4 4"
              />

              {cases
                .filter((pt) => pt.actualAvg !== null && pt.predAvg !== null)
                .map((pt) => {
                  const cx = scaleX(pt.actualAvg);
                  const cy = scaleY(pt.predAvg);
                  const isEsports = pt.game === "Valorant" || pt.game === "CS2";
                  const isSelected = selectedRow?.id === pt.id;
                  const fillColor = isEsports ? "#f59e0b" : "#0284c7";

                  return (
                    <g
                      key={pt.id}
                      className="cursor-pointer"
                      onClick={() => setSelectedRow(pt)}
                    >
                      {pt.isInternalAnchor ? (
                        <rect
                          x={cx - (isSelected ? 6 : 4)}
                          y={cy - (isSelected ? 6 : 4)}
                          width={isSelected ? 12 : 8}
                          height={isSelected ? 12 : 8}
                          rx="1.5"
                          fill={fillColor}
                          stroke="#ffffff"
                          strokeWidth={1.5}
                        >
                          <title>
                            {`${pt.id} (${formatCaseProvenanceLabel(pt.provenanceClass)}): ${pt.game} (${pt.res}) | Ref: ${pt.actualAvg} FPS | Pred: ${pt.predAvg} FPS`}
                          </title>
                        </rect>
                      ) : pt.isUnclassified ? (
                        <circle
                          cx={cx}
                          cy={cy}
                          r={isSelected ? 6.5 : 4.5}
                          fill="#cbd5e1"
                          stroke="#334155"
                          strokeWidth={1.5}
                          strokeDasharray="2 2"
                        >
                          <title>
                            {`${pt.id} (${formatCaseProvenanceLabel(pt.provenanceClass)}): ${pt.game} (${pt.res}) | Ref: ${pt.actualAvg} FPS | Pred: ${pt.predAvg} FPS`}
                          </title>
                        </circle>
                      ) : (
                        <circle
                          cx={cx}
                          cy={cy}
                          r={isSelected ? 6.5 : 4.5}
                          fill={fillColor}
                          stroke="#ffffff"
                          strokeWidth={1.5}
                        >
                          <title>
                            {`${pt.id} (${formatCaseProvenanceLabel(pt.provenanceClass)}): ${pt.game} (${pt.res}) | Ref: ${pt.actualAvg} FPS | Pred: ${pt.predAvg} FPS`}
                          </title>
                        </circle>
                      )}
                    </g>
                  );
                })}

              <text
                x={padding.left + innerWidth / 2}
                y={plotHeight - 6}
                textAnchor="middle"
                fill="#334155"
                className="text-[10px] font-bold uppercase tracking-wider"
              >
                Reference Avg FPS →
              </text>
              <text
                x={-(padding.top + innerHeight / 2)}
                y={14}
                transform="rotate(-90)"
                textAnchor="middle"
                fill="#334155"
                className="text-[10px] font-bold uppercase tracking-wider"
              >
                Predicted Avg FPS →
              </text>
            </svg>
          </div>

          <div className="flex flex-wrap justify-between items-center gap-2 text-[10px] text-slate-500 pt-2 border-t border-slate-200">
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-sky-600 inline-block"></span>{" "}
              AAA Titles
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-full bg-amber-500 inline-block"></span>{" "}
              Esports
            </span>
            <span className="flex items-center gap-1.5">
              <span className="w-2.5 h-2.5 rounded-sm bg-slate-600 inline-block"></span>{" "}
              Internal Anchor ({provenanceSummary.anchorCount})
            </span>
          </div>
        </div>

        {/* Right: Disaggregated Engine Breakdown Cards */}
        <div className="lg:col-span-7 flex flex-col justify-between space-y-3">
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-100">
            <span className="text-xs font-bold text-slate-800 uppercase tracking-wider block mb-1">
              Disaggregated Calibration Error by Game Engine
            </span>
            <p className="text-[11px] text-slate-500 mb-3 leading-relaxed">
              Separate in-sample Average FPS and 1% Low FPS error summaries grouped by game workload.
            </p>

            {gameKeys.length === 0 ? (
              <div className="p-3 bg-white rounded-lg border border-slate-200 text-xs text-slate-500">
                Disaggregated game statistics are unavailable for this payload.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {gameKeys.map((gameName) => {
                  const stats = byGameEngine[gameName];
                  return (
                    <div
                      key={gameName}
                      className="p-3 bg-white rounded-lg border border-slate-200 space-y-1"
                    >
                      <div className="flex justify-between items-center gap-2">
                        <div>
                          <span className="text-xs font-bold text-slate-800 block">
                            {gameName}
                          </span>
                          <span className="text-[10px] text-slate-400">
                            {stats.engineType}
                          </span>
                        </div>
                        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                          N={stats.count}
                        </span>
                      </div>
                      <div className="pt-1 flex justify-between text-xs">
                        <span className="text-slate-400">Avg MAE / MAPE:</span>
                        <span className="text-emerald-700 font-bold">
                          {formatMetricValue(stats.avgFps.mae, {
                            decimals: 2,
                            suffix: " FPS",
                          })}{" "}
                          /{" "}
                          {formatMetricValue(stats.avgFps.mape, {
                            decimals: 2,
                            suffix: "%",
                          })}
                        </span>
                      </div>
                      <div className="flex justify-between text-xs">
                        <span className="text-slate-400">
                          1% Low MAE / MAPE:
                        </span>
                        <span className="text-sky-700 font-bold">
                          {formatMetricValue(stats.lowFps.mae, {
                            decimals: 2,
                            suffix: " FPS",
                          })}{" "}
                          /{" "}
                          {formatMetricValue(stats.lowFps.mape, {
                            decimals: 2,
                            suffix: "%",
                          })}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-100 text-[11px] text-slate-600 leading-relaxed space-y-1">
            <strong className="text-slate-800 block">
              Provenance Partition Summary (Chapter 4 Calibration Set):
            </strong>
            <p>
              Total calibration cases: <strong>{provenanceSummary.totalCases}</strong>{" "}
              ({provenanceSummary.provenancedCount}{" "}
              <code>{PROVENANCE_CALIBRATION_IN_SAMPLE}</code> external reviewer records +{" "}
              {provenanceSummary.anchorCount}{" "}
              <code>{PROVENANCE_INTERNAL_CALIBRATION_ANCHOR}</code> internal calibration anchors).
              Independent validation holdout: <strong>{provenanceSummary.holdoutStatus}</strong>.
            </p>
          </div>
        </div>
      </div>

      {/* Dataset Matrix Table with Game + Provenance Filters */}
      <div className="p-4 rounded-xl bg-slate-50 border border-slate-100 space-y-3">
        <div className="flex flex-col lg:flex-row justify-between items-start lg:items-center gap-2">
          <div>
            <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
              In-Sample Calibration Record Matrix
            </h3>
            <p className="text-[11px] text-slate-400">
              Full non-truncated hardware identities. Click any row or parity point to inspect source provenance and test conditions.
            </p>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {["ALL", ...gameKeys].map((g) => (
              <button
                type="button"
                key={g}
                onClick={() => setSelectedGame(g)}
                className={`px-2.5 py-1 text-[11px] font-bold rounded-lg transition ${
                  selectedGame === g
                    ? "bg-slate-900 text-white shadow-sm"
                    : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-100"
                }`}
              >
                {g}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider mr-1">
            Provenance Filter:
          </span>
          {[
            { id: "ALL", label: `All (${cases.length})` },
            {
              id: PROVENANCE_CALIBRATION_IN_SAMPLE,
              label: `External Provenanced (${provenanceSummary.provenancedCount})`,
            },
            {
              id: PROVENANCE_INTERNAL_CALIBRATION_ANCHOR,
              label: `Internal Anchors (${provenanceSummary.anchorCount})`,
            },
            ...(provenanceSummary.unclassifiedCount > 0
              ? [
                  {
                    id: PROVENANCE_UNCLASSIFIED,
                    label: `Unclassified (${provenanceSummary.unclassifiedCount})`,
                  },
                ]
              : []),
          ].map((opt) => (
            <button
              type="button"
              key={opt.id}
              onClick={() => setProvenanceFilter(opt.id)}
              className={`px-2.5 py-1 text-[10px] font-bold rounded-md transition ${
                provenanceFilter === opt.id
                  ? "bg-emerald-700 text-white"
                  : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-100"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="overflow-x-auto bg-white rounded-lg border border-slate-200">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-100/70 text-slate-500 border-b border-slate-200">
              <tr>
                <th className="py-2.5 px-3 font-bold">ID</th>
                <th className="py-2.5 px-3 font-bold">Provenance</th>
                <th className="py-2.5 px-3 font-bold">Hardware Setup</th>
                <th className="py-2.5 px-3 font-bold">Workload Target</th>
                <th className="py-2.5 px-3 text-right font-bold">Ref Avg</th>
                <th className="py-2.5 px-3 text-right font-bold">Pred Avg</th>
                <th className="py-2.5 px-3 text-right font-bold">Avg Δ</th>
                <th className="py-2.5 px-3 text-right font-bold">Avg APE</th>
                <th className="py-2.5 px-3 text-right font-bold">
                  1% Low (Ref / Pred)
                </th>
                <th className="py-2.5 px-3 text-center font-bold">Source</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-700">
              {filteredCases.map((row) => {
                const isSelected = selectedRow?.id === row.id;
                return (
                  <tr
                    key={row.id}
                    onClick={() => setSelectedRow(isSelected ? null : row)}
                    className={`cursor-pointer transition ${
                      isSelected
                        ? "bg-emerald-50 font-semibold"
                        : "hover:bg-slate-50"
                    }`}
                  >
                    <td className="py-2 px-3 font-mono text-slate-500 whitespace-nowrap">
                      {row.id}
                    </td>
                    <td className="py-2 px-3 whitespace-nowrap">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                          row.isInternalAnchor
                            ? "bg-amber-50 text-amber-800 border-amber-200"
                            : row.isUnclassified
                            ? "bg-slate-100 text-slate-700 border-slate-300"
                            : "bg-emerald-50 text-emerald-800 border-emerald-200"
                        }`}
                      >
                        {formatCaseProvenanceLabel(row.provenanceClass)}
                      </span>
                    </td>
                    <td className="py-2 px-3">{row.hardware}</td>
                    <td className="py-2 px-3 font-medium whitespace-nowrap">
                      {row.game} ({row.res})
                    </td>
                    <td className="py-2 px-3 text-right font-bold text-slate-900">
                      {formatMetricValue(row.actualAvg, { decimals: 0 })}
                    </td>
                    <td className="py-2 px-3 text-right font-bold text-emerald-600">
                      {formatMetricValue(row.predAvg, { decimals: 0 })}
                    </td>
                    <td
                      className={`py-2 px-3 text-right font-bold ${
                        (row.errorAvgFps ?? 0) < 0
                          ? "text-amber-600"
                          : "text-sky-600"
                      }`}
                    >
                      {formatSignedDelta(row.errorAvgFps, 1)}
                    </td>
                    <td className="py-2 px-3 text-right font-mono">
                      {formatMetricValue(row.apeAvgPct, {
                        decimals: 2,
                        suffix: "%",
                      })}
                    </td>
                    <td className="py-2 px-3 text-right font-mono whitespace-nowrap">
                      {formatMetricValue(row.actual1pct, { decimals: 0 })} /{" "}
                      {formatMetricValue(row.pred1pct, { decimals: 0 })}
                    </td>
                    <td className="py-2 px-3 text-center text-[10px] text-slate-500 font-semibold">
                      {row.sourceTitle}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {/* Selected Row Provenance & Audit Drawer */}
        {selectedRow && (
          <div className="p-3.5 rounded-lg bg-emerald-50/80 border border-emerald-200 text-xs space-y-2">
            <div className="flex justify-between items-center border-b border-emerald-200/60 pb-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-emerald-800 font-bold">
                  [{selectedRow.id}]
                </span>
                <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-white border border-emerald-200 text-slate-700">
                  {selectedRow.provenanceClass}
                </span>
                <span className="font-bold text-slate-900">
                  {selectedRow.game} ({selectedRow.res})
                </span>
                <span className="text-slate-600">— {selectedRow.hardware}</span>
              </div>
              <button
                type="button"
                onClick={() => setSelectedRow(null)}
                className="text-slate-500 hover:text-slate-800 text-xs font-bold"
              >
                ✕ Dismiss
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-2 text-[11px] text-slate-600">
              <div>
                Source / Publisher:{" "}
                <strong className="text-emerald-900">
                  {selectedRow.publisher ||
                    (selectedRow.isInternalAnchor
                      ? "Not recorded (Internal Calibration Anchor)"
                      : selectedRow.isUnclassified
                      ? "Not recorded (Unclassified provenance)"
                      : selectedRow.sourceTitle)}
                </strong>
              </div>
              <div>
                Preset:{" "}
                <strong className="text-slate-800">
                  {selectedRow.preset || "Unavailable"}
                </strong>
              </div>
              <div>
                Driver:{" "}
                <strong className="text-slate-800">
                  {selectedRow.driverVersion || "Unavailable"}
                </strong>
              </div>
              <div>
                Metric:{" "}
                <strong className="text-slate-800">
                  {selectedRow.metricType || "Unavailable"}
                </strong>
              </div>
            </div>
            <div className="text-[10px] text-slate-600 pt-1 border-t border-emerald-200/40">
              Test Protocol:{" "}
              {selectedRow.testMethod ||
                selectedRow.notes ||
                "External test protocol not recorded for this internal calibration anchor."}
            </div>
          </div>
        )}
      </div>

      {/* Explicit Academic Limitations & Disclaimers */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 space-y-1">
          <div className="text-amber-900 font-bold flex items-center gap-1.5">
            <span>⚠️</span> Academic Integrity: In-Sample Calibration &amp; Holdout Status
          </div>
          <p className="text-amber-900 leading-relaxed text-[11px]">
            {disclosures.calibrationScope}{" "}
            <strong>Out-of-sample holdout: {disclosures.holdoutStatus}.</strong>
          </p>
        </div>

        <div className="p-3.5 rounded-xl bg-sky-50 border border-sky-200 space-y-1">
          <div className="text-sky-900 font-bold flex items-center gap-1.5">
            <span>ℹ️</span> LETM Thermal Heuristic Disclosure
          </div>
          <p className="text-sky-900 leading-relaxed text-[11px]">
            {disclosures.thermalStatus}
          </p>
        </div>
      </div>
    </div>
  );
}

export default function EmbeddedValidationSection({ backendUrl = "" }) {
  const [state, setState] = useState({
    data: null,
    loading: true,
    error: null,
  });
  const [reloadCounter, setReloadCounter] = useState(0);

  useEffect(() => {
    let cancelled = false;
    fetchEvaluationMetrics(backendUrl)
      .then((payload) => {
        if (!cancelled) {
          setState({ data: payload, loading: false, error: null });
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setState({
            data: null,
            loading: false,
            error: err?.message || "Failed to fetch evaluation metrics.",
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [backendUrl, reloadCounter]);

  const handleRetry = () => {
    setState({ data: null, loading: true, error: null });
    setReloadCounter((c) => c + 1);
  };

  return (
    <EvaluationReportView
      data={state.data}
      loading={state.loading}
      error={state.error}
      onRetry={handleRetry}
    />
  );
}
