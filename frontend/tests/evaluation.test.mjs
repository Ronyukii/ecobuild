/**
 * frontend/tests/evaluation.test.mjs
 *
 * Automated frontend regression tests for the live API-driven evaluation components.
 * Uses Node's built-in test runner plus the already-installed Vite SSR loader and react-dom/server.
 */

import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { createServer } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");

const SAMPLE_LIVE_PAYLOAD = {
  metadata: {
    evaluator_schema_version: "2.5.0",
    sample_size: 19,
    provenanced_calibration_cases: 12,
    internal_calibration_anchors: 7,
    holdout_cases: 0,
    holdout_status: "PENDING — 0 independent holdout cases",
    engine_version: "2.1 (Decoupled Frame-Time Pipeline)",
    dataset_role: "calibration_in_sample",
    evaluation_mode: "database",
  },
  provenance_summary: {
    total_cases: 19,
    provenanced_calibration_cases: 12,
    internal_calibration_anchors: 7,
    holdout_cases: 0,
    holdout_status: "PENDING — 0 independent holdout cases",
  },
  metrics: {
    average_fps: { mae: 30.32, rmse: 50.4, mape: 11.56, r2: 0.9053, n: 19 },
    fps_1pct_low: { mae: 33.84, rmse: 59.62, mape: 17.54, r2: 0.6703, n: 19 },
    residual_distribution: {
      negative_underpredictions: 10,
      positive_overpredictions: 9,
      balanced_status: "10 Under / 9 Over",
    },
  },
  by_game_engine: {
    "Cyberpunk 2077": {
      count: 9,
      engine_type: "GPU-Bound AAA",
      avg_fps: { mae: 5.56, mape: 6.41, bias: 1.2 },
      low_fps: { mae: 6.1, mape: 8.9 },
    },
  },
  cases: [
    {
      id: "VAL-01",
      provenance_class: "CALIBRATION_IN_SAMPLE",
      is_internal_anchor: false,
      hardware: "Intel Core i5-12400F + Zotac Gaming RTX 4060 8GB Twin Edge (Compact Dual)",
      game: "Cyberpunk 2077",
      res: "1080p",
      actual_avg: 72,
      pred_avg: 71,
      error_avg_fps: -1.0,
      ape_avg_pct: 1.39,
      actual_1pct: 58,
      pred_1pct: 56,
      source_title: "Hardware Unboxed",
      publisher: "Hardware Unboxed",
      preset: "Ultra Preset / RT Off / DX12",
      test_method: "Manual 60s run",
      metric_type: "Mean Average FPS",
      driver_version: "GeForce 551.86",
    },
    {
      id: "VAL-05",
      provenance_class: "INTERNAL_CALIBRATION_ANCHOR",
      is_internal_anchor: true,
      hardware: "AMD Ryzen 7 7800X3D + GeForce RTX 4070 12GB (Canonical Reference)",
      game: "Cyberpunk 2077",
      res: "1080p",
      actual_avg: 118,
      pred_avg: 115,
      error_avg_fps: -3.0,
      ape_avg_pct: 2.54,
      actual_1pct: 94,
      pred_1pct: 90,
      source_title: "Internal Calibration Anchor",
      publisher: null,
      preset: null,
      test_method: null,
      metric_type: null,
      driver_version: null,
    },
  ],
  disclosures: {
    calibration_scope:
      "These 19 benchmark configurations are in-sample calibration data (12 with external reviewer provenance and 7 internal calibration anchors).",
    holdout_status: "PENDING — 0 independent holdout cases",
    thermal_status:
      "Analytical Lumped-Element Thermal Model (LETM) heuristic; NOT empirically calibrated against physical laboratory thermocouples.",
  },
};

test("evaluation frontend components render live API metrics, provenance split, unavailable states, and holdout disclosures", async (t) => {
  const vite = await createServer({
    root: frontendRoot,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  t.after(() => vite.close());

  const vmMod = await vite.ssrLoadModule("/src/utils/evaluationViewModel.js");
  const sectionMod = await vite.ssrLoadModule("/src/components/EmbeddedValidationSection.jsx");
  const validationMod = await vite.ssrLoadModule("/src/pages/Validation.jsx");

  const { fetchEvaluationMetrics, normalizeEvaluationPayload, PROVENANCE_UNCLASSIFIED } = vmMod;
  const { EvaluationReportView } = sectionMod;
  const ValidationPage = validationMod.default;

  // 1. Live API payload rendering (Avg FPS, 1% Low FPS, full names, 12 vs 7 provenance, pending holdout)
  const loadedHtml = renderToStaticMarkup(
    React.createElement(EvaluationReportView, { data: SAMPLE_LIVE_PAYLOAD, loading: false, error: null })
  );
  assert.match(loadedHtml, /11\.56%/);
  assert.match(loadedHtml, /0\.9053/);
  assert.match(loadedHtml, /30\.32/);
  assert.match(loadedHtml, /17\.54%/);
  assert.match(loadedHtml, /33\.84/);
  assert.match(loadedHtml, /10 Under \/ 9 Over/);
  assert.match(loadedHtml, /12 External Provenanced/);
  assert.match(loadedHtml, /7 Internal Anchors/);
  assert.match(loadedHtml, /PENDING — 0 independent holdout cases/);
  assert.match(loadedHtml, /Intel Core i5-12400F \+ Zotac Gaming RTX 4060 8GB Twin Edge \(Compact Dual\)/);
  assert.match(loadedHtml, /GeForce RTX 4070 12GB \(Canonical Reference\)/);
  assert.doesNotMatch(loadedHtml, /independently validated/i);
  assert.doesNotMatch(loadedHtml, /experimentally verified/i);

  // 2. Loading and Error states render cleanly without crashing or fallback fake metrics
  const loadingHtml = renderToStaticMarkup(
    React.createElement(EvaluationReportView, { data: null, loading: true, error: null })
  );
  assert.match(loadingHtml, /Loading live evaluation metrics/);

  const errorHtml = renderToStaticMarkup(
    React.createElement(EvaluationReportView, {
      data: null,
      loading: false,
      error: "HTTP 503 Service Unavailable",
      onRetry: () => {},
    })
  );
  assert.match(errorHtml, /HTTP 503 Service Unavailable/);
  assert.doesNotMatch(errorHtml, /11\.86%|27\.58|0\.8622/);

  // 3. Missing metrics render "Unavailable" rather than fabricated numbers; empty dataset handled safely
  const missingMetricsPayload = {
    metadata: { sample_size: 1, engine_version: "2.1", dataset_role: "calibration_in_sample" },
    metrics: {
      average_fps: { mae: null, rmse: null, mape: null, r2: null },
      fps_1pct_low: {},
      residual_distribution: {},
    },
    by_game_engine: {},
    cases: [
      {
        id: "VAL-MISSING",
        provenance_class: "INTERNAL_CALIBRATION_ANCHOR",
        is_internal_anchor: true,
        hardware: "Test CPU + Test GPU",
        game: "Cyberpunk 2077",
        res: "1080p",
        actual_avg: 60,
        pred_avg: 60,
        error_avg_fps: 0,
        ape_avg_pct: 0,
        actual_1pct: null,
        pred_1pct: null,
        source_title: "Internal Calibration Anchor",
      },
    ],
    disclosures: {
      holdout_status: "PENDING — 0 independent holdout cases",
    },
  };
  const missingHtml = renderToStaticMarkup(
    React.createElement(EvaluationReportView, { data: missingMetricsPayload, loading: false, error: null })
  );
  assert.match(missingHtml, /Unavailable/);
  assert.match(missingHtml, /PENDING — 0 independent holdout cases/);

  // Zero-variance R²=null + unknown provenance row (must become UNCLASSIFIED, not CALIBRATION_IN_SAMPLE)
  const mixedWithUnclassified = {
    metadata: { sample_size: 2, engine_version: "2.1", dataset_role: "calibration_in_sample" },
    metrics: {
      average_fps: { mae: 1.33, rmse: 1.63, mape: 2.22, r2: null, n: 2 },
      fps_1pct_low: { mae: null, rmse: null, mape: null, r2: null, n: 0 },
      residual_distribution: { balanced_status: "1 Under / 1 Over" },
    },
    by_game_engine: {},
    cases: [
      {
        id: "VAL-EXT",
        provenance_class: "CALIBRATION_IN_SAMPLE",
        is_internal_anchor: false,
        hardware: "CPU A + GPU A",
        game: "Cyberpunk 2077",
        res: "1080p",
        actual_avg: 60,
        pred_avg: 59,
        error_avg_fps: -1,
        ape_avg_pct: 1.67,
        source_title: "Hardware Unboxed",
      },
      {
        id: "VAL-UNKNOWN",
        hardware: "Mystery CPU + Mystery GPU",
        game: "Cyberpunk 2077",
        res: "1080p",
        actual_avg: 60,
        pred_avg: 62,
        error_avg_fps: 2,
        ape_avg_pct: 3.33,
      },
    ],
    disclosures: { holdout_status: "PENDING — 0 independent holdout cases" },
  };
  const normalizedUnclassified = normalizeEvaluationPayload(mixedWithUnclassified);
  assert.equal(normalizedUnclassified.cases[1].provenanceClass, PROVENANCE_UNCLASSIFIED);
  assert.equal(normalizedUnclassified.provenanceSummary.provenancedCount, 1);
  assert.equal(normalizedUnclassified.provenanceSummary.anchorCount, 0);
  assert.equal(normalizedUnclassified.provenanceSummary.unclassifiedCount, 1);

  const unclassifiedHtml = renderToStaticMarkup(
    React.createElement(EvaluationReportView, { data: mixedWithUnclassified, loading: false, error: null })
  );
  assert.match(unclassifiedHtml, /1 Unclassified/);
  assert.match(unclassifiedHtml, /Unavailable/);
  assert.doesNotMatch(unclassifiedHtml, /0\.0000/);

  // Real 19-case evaluation_results.json preserves exact 12 CALIBRATION_IN_SAMPLE + 7 anchors + 0 UNCLASSIFIED
  const realArtifact = JSON.parse(
    fs.readFileSync(path.resolve(frontendRoot, "..", "backend", "data", "evaluation_results.json"), "utf-8")
  );
  const realNorm = normalizeEvaluationPayload(realArtifact);
  assert.equal(realNorm.provenanceSummary.provenancedCount, 12);
  assert.equal(realNorm.provenanceSummary.anchorCount, 7);
  assert.equal(realNorm.provenanceSummary.unclassifiedCount, 0);

  const emptyHtml = renderToStaticMarkup(
    React.createElement(EvaluationReportView, {
      data: { metadata: { sample_size: 0 }, cases: [], metrics: {} },
      loading: false,
      error: null,
    })
  );
  assert.match(emptyHtml, /Dataset is Empty/);
  assert.match(emptyHtml, /PENDING — 0 independent holdout cases/);

  // 4. Consolidated Validation page mounts cleanly without crashing
  const validationHtml = renderToStaticMarkup(
    React.createElement(
      MemoryRouter,
      null,
      React.createElement(ValidationPage, { backendUrl: "http://localhost:8000" })
    )
  );
  assert.match(validationHtml, /Loading live evaluation metrics/);

  // 5. fetchEvaluationMetrics contract tests (success & HTTP error)
  const fetched = await fetchEvaluationMetrics("http://localhost:8000/", async (url) => {
    assert.equal(url, "http://localhost:8000/evaluation/metrics");
    return { ok: true, status: 200, json: async () => SAMPLE_LIVE_PAYLOAD };
  });
  assert.equal(fetched.metadata.sample_size, 19);

  await assert.rejects(
    () =>
      fetchEvaluationMetrics("http://localhost:8000", async () => ({
        ok: false,
        status: 503,
        json: async () => ({ detail: "Dataset unavailable" }),
      })),
    /Dataset unavailable/
  );
});

test("source files contain no hardcoded old 12-case metrics or false validation claims", () => {
  const sectionSrc = fs.readFileSync(
    path.join(frontendRoot, "src/components/EmbeddedValidationSection.jsx"),
    "utf-8"
  );
  const validationSrc = fs.readFileSync(
    path.join(frontendRoot, "src/pages/Validation.jsx"),
    "utf-8"
  );
  for (const forbidden of ["CALIBRATION_DATASET", "11.86%", "28.79%", "0.8622", "27.58", "8 Under / 4 Over", "historical_baseline_reference"]) {
    assert.equal(sectionSrc.includes(forbidden), false, `EmbeddedValidationSection.jsx must not contain ${forbidden}`);
    assert.equal(validationSrc.includes(forbidden), false, `Validation.jsx must not contain ${forbidden}`);
  }
});
