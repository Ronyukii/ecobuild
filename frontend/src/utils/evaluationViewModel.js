/**
 * frontend/src/utils/evaluationViewModel.js
 *
 * Pure data-fetching and view-model normalization helpers for GET /evaluation/metrics.
 * Never fabricates missing metrics or hardcodes historical calibration numbers.
 */

export const PROVENANCE_CALIBRATION_IN_SAMPLE = "CALIBRATION_IN_SAMPLE";
export const PROVENANCE_INTERNAL_CALIBRATION_ANCHOR = "INTERNAL_CALIBRATION_ANCHOR";
export const PROVENANCE_UNCLASSIFIED = "UNCLASSIFIED";

export function resolveEvaluationEndpoint(backendUrl = "") {
  const base = (backendUrl || "http://localhost:8000").replace(/\/+$/, "");
  return `${base}/evaluation/metrics`;
}

export async function fetchEvaluationMetrics(backendUrl = "", fetchImpl = fetch) {
  const url = resolveEvaluationEndpoint(backendUrl);
  const response = await fetchImpl(url);
  if (!response.ok) {
    let detail = `Evaluation endpoint returned HTTP ${response.status}.`;
    try {
      const errBody = await response.json();
      if (errBody && typeof errBody.detail === "string" && errBody.detail.trim()) {
        detail = errBody.detail;
      }
    } catch {
      // Preserve HTTP status fallback when response body is not JSON
    }
    throw new Error(detail);
  }
  const payload = await response.json();
  if (!payload || typeof payload !== "object") {
    throw new Error("Evaluation endpoint returned an unexpected empty payload.");
  }
  return payload;
}

export function isFiniteNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

export function toFiniteOrNull(value) {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const num = Number(value);
  return Number.isFinite(num) ? num : null;
}

export function formatMetricValue(
  value,
  { decimals = 2, suffix = "", unavailableLabel = "Unavailable" } = {}
) {
  const num = toFiniteOrNull(value);
  if (num === null) {
    return unavailableLabel;
  }
  return `${num.toFixed(decimals)}${suffix}`;
}

export function formatSignedDelta(value, decimals = 1, unavailableLabel = "Unavailable") {
  const num = toFiniteOrNull(value);
  if (num === null) {
    return unavailableLabel;
  }
  const formatted = num.toFixed(decimals);
  return num > 0 ? `+${formatted}` : formatted;
}

export function formatCaseProvenanceLabel(provenanceClass) {
  if (provenanceClass === PROVENANCE_INTERNAL_CALIBRATION_ANCHOR) {
    return "Internal Anchor";
  }
  if (provenanceClass === PROVENANCE_CALIBRATION_IN_SAMPLE) {
    return "External Provenanced";
  }
  return "Unclassified";
}

function normalizeMetricBlock(block) {
  const src = block && typeof block === "object" ? block : {};
  return {
    mae: toFiniteOrNull(src.mae),
    rmse: toFiniteOrNull(src.rmse),
    mape: toFiniteOrNull(src.mape),
    r2: toFiniteOrNull(src.r2),
    n: toFiniteOrNull(src.n),
  };
}

export function normalizeEvaluationPayload(raw) {
  if (!raw || typeof raw !== "object") {
    return null;
  }

  const metadata = raw.metadata && typeof raw.metadata === "object" ? raw.metadata : {};
  const metrics = raw.metrics && typeof raw.metrics === "object" ? raw.metrics : {};
  const residual =
    metrics.residual_distribution && typeof metrics.residual_distribution === "object"
      ? metrics.residual_distribution
      : {};
  const rawProv =
    raw.provenance_summary && typeof raw.provenance_summary === "object"
      ? raw.provenance_summary
      : {};
  const rawDisclosures =
    raw.disclosures && typeof raw.disclosures === "object" ? raw.disclosures : {};

  const cases = Array.isArray(raw.cases)
    ? raw.cases.map((row, idx) => {
        let provClass = PROVENANCE_UNCLASSIFIED;
        if (
          row?.provenance_class === PROVENANCE_CALIBRATION_IN_SAMPLE ||
          row?.provenance_class === PROVENANCE_INTERNAL_CALIBRATION_ANCHOR
        ) {
          provClass = row.provenance_class;
        } else if (typeof row?.is_internal_anchor === "boolean") {
          provClass = row.is_internal_anchor
            ? PROVENANCE_INTERNAL_CALIBRATION_ANCHOR
            : PROVENANCE_CALIBRATION_IN_SAMPLE;
        }
        const actualAvg = toFiniteOrNull(row?.actual_avg ?? row?.actual);
        const predAvg = toFiniteOrNull(row?.pred_avg ?? row?.pred);
        const errAvg = toFiniteOrNull(row?.error_avg_fps ?? row?.error_fps);
        const apeAvg = toFiniteOrNull(row?.ape_avg_pct ?? row?.ape_pct);
        const actualLow = toFiniteOrNull(row?.actual_1pct);
        const predLow = toFiniteOrNull(row?.pred_1pct);
        const errLow = toFiniteOrNull(row?.error_1pct_fps);
        const apeLow = toFiniteOrNull(row?.ape_1pct_pct);

        return {
          id: row?.id || `CASE-${idx + 1}`,
          datasetRole: row?.dataset_role || metadata.dataset_role || "calibration_in_sample",
          provenanceClass: provClass,
          isInternalAnchor: provClass === PROVENANCE_INTERNAL_CALIBRATION_ANCHOR,
          isExternalProvenanced: provClass === PROVENANCE_CALIBRATION_IN_SAMPLE,
          isUnclassified: provClass === PROVENANCE_UNCLASSIFIED,
          hardware: row?.hardware || "Unknown hardware configuration",
          cpuName: row?.cpu_name || null,
          gpuName: row?.gpu_name || null,
          game: row?.game || "Unknown",
          res: row?.res || "—",
          actualAvg,
          predAvg,
          errorAvgFps: errAvg,
          apeAvgPct: apeAvg,
          actual1pct: actualLow,
          pred1pct: predLow,
          error1pctFps: errLow,
          ape1pctPct: apeLow,
          sourceTitle: row?.source_title || "Unavailable",
          publisher: row?.publisher || null,
          preset: row?.preset || null,
          testMethod: row?.test_method || null,
          metricType: row?.metric_type || null,
          driverVersion: row?.driver_version || null,
          eligibility: row?.eligibility || "unverified",
          notes: row?.notes || null,
        };
      })
    : [];

  const computedProvenanced = cases.filter(
    (c) => c.provenanceClass === PROVENANCE_CALIBRATION_IN_SAMPLE
  ).length;
  const computedAnchors = cases.filter(
    (c) => c.provenanceClass === PROVENANCE_INTERNAL_CALIBRATION_ANCHOR
  ).length;
  const computedUnclassified = cases.filter(
    (c) => c.provenanceClass === PROVENANCE_UNCLASSIFIED
  ).length;

  const sampleSize =
    toFiniteOrNull(metadata.sample_size) ??
    toFiniteOrNull(rawProv.total_cases) ??
    cases.length;

  const provenancedCount =
    toFiniteOrNull(rawProv.provenanced_calibration_cases) ??
    toFiniteOrNull(metadata.provenanced_calibration_cases) ??
    computedProvenanced;

  const anchorCount =
    toFiniteOrNull(rawProv.internal_calibration_anchors) ??
    toFiniteOrNull(metadata.internal_calibration_anchors) ??
    computedAnchors;

  const unclassifiedCount =
    toFiniteOrNull(rawProv.unclassified_cases) ??
    computedUnclassified;

  const holdoutCases =
    toFiniteOrNull(rawProv.holdout_cases) ??
    toFiniteOrNull(metadata.holdout_cases) ??
    0;

  const holdoutStatus =
    rawProv.holdout_status ||
    metadata.holdout_status ||
    rawDisclosures.holdout_status ||
    `PENDING — ${holdoutCases} independent holdout cases`;

  const byGameEngine = {};
  if (raw.by_game_engine && typeof raw.by_game_engine === "object") {
    for (const [gameName, stats] of Object.entries(raw.by_game_engine)) {
      const avgBlock = stats?.avg_fps && typeof stats.avg_fps === "object" ? stats.avg_fps : {};
      const lowBlock = stats?.low_fps && typeof stats.low_fps === "object" ? stats.low_fps : {};
      byGameEngine[gameName] = {
        count: toFiniteOrNull(stats?.count) ?? 0,
        engineType: stats?.engine_type || "Benchmark Workload",
        avgFps: {
          mae: toFiniteOrNull(avgBlock.mae ?? stats?.mae),
          mape: toFiniteOrNull(avgBlock.mape ?? stats?.mape),
          bias: toFiniteOrNull(avgBlock.bias),
        },
        lowFps: {
          mae: toFiniteOrNull(lowBlock.mae),
          mape: toFiniteOrNull(lowBlock.mape),
        },
      };
    }
  }

  const plottableFpsValues = cases.flatMap((c) =>
    [c.actualAvg, c.predAvg].filter((v) => v !== null)
  );
  const rawMax = plottableFpsValues.length > 0 ? Math.max(...plottableFpsValues) : 400;
  const maxPlotFps = Math.max(200, Math.ceil((rawMax * 1.1) / 100) * 100);

  return {
    metadata: {
      engineVersion: metadata.engine_version || "Unavailable",
      datasetRole: metadata.dataset_role || "calibration_in_sample",
      evaluationMode: metadata.evaluation_mode || "Unavailable",
      generatedAt: metadata.generated_at || null,
      sourceFingerprint: metadata.source_fingerprint || null,
      sampleSize,
    },
    provenanceSummary: {
      totalCases: toFiniteOrNull(rawProv.total_cases) ?? sampleSize,
      provenancedCount,
      anchorCount,
      unclassifiedCount,
      holdoutCases,
      holdoutStatus,
    },
    avgMetrics: normalizeMetricBlock(metrics.average_fps),
    lowMetrics: normalizeMetricBlock(metrics.fps_1pct_low),
    residualDistribution: {
      negativeUnderpredictions: toFiniteOrNull(residual.negative_underpredictions),
      positiveOverpredictions: toFiniteOrNull(residual.positive_overpredictions),
      balancedStatus: residual.balanced_status || "Unavailable",
    },
    byGameEngine,
    cases,
    maxPlotFps,
    disclosures: {
      calibrationScope:
        rawDisclosures.calibration_scope ||
        "In-sample calibration results reflect parameter convergence on calibration cases, not independent out-of-sample generalization.",
      holdoutStatus,
      thermalStatus:
        rawDisclosures.thermal_status ||
        "Thermal outputs come from an analytical Lumped-Element Thermal Model (LETM) heuristic and have not been empirically verified with physical thermocouples.",
    },
  };
}
