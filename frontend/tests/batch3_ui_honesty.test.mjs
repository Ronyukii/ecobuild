/**
 * frontend/tests/batch3_ui_honesty.test.mjs
 *
 * Automated frontend regression tests for Phase 2.5 Batch 3 (UI & State Honesty + Corrective Pass):
 * - AMB-08: Diagnostics never fabricate temperatures, stability %, or VRAM adequacy
 * - AMB-09 / Defect 2: Failed or in-flight simulation/optimization clears stale results; health badges reflect status
 * - AMB-10: Compatibility distinguishes COMPATIBLE / WARNING / UNVERIFIED / INCOMPATIBLE with real backend shapes
 * - AMB-13 / Defect 1 & 4: LIVE vs ESTIMATED vs UNAVAILABLE vs REFERENCE_ONLY, PSU dimensions, marketplace links, BOM total
 * - AMB-14: Energy calculator never fabricates missing TDPs/PSU ratings and reconciles 35W LETM + 45W idle assumptions
 * - AMB-18: Stale marketing/technical claims removed from user-facing source files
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
const repoRoot = path.resolve(frontendRoot, "..");

function collectSourceFiles(dir, exts) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...collectSourceFiles(full, exts));
    } else if (exts.includes(path.extname(entry.name))) {
      out.push(full);
    }
  }
  return out;
}

test("Batch 3 UI honesty and corrective regressions", async (t) => {
  const vite = await createServer({
    root: frontendRoot,
    server: { middlewareMode: true, hmr: false },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  t.after(() => vite.close());

  const helpersMod = await vite.ssrLoadModule("/src/utils/uiStateHelpers.js");
  const navMod = await vite.ssrLoadModule("/src/components/Navigation.jsx");
  const annMod = await vite.ssrLoadModule("/src/components/AnnouncementBar.jsx");
  const diagMod = await vite.ssrLoadModule("/src/pages/Diagnostics.jsx");
  const builderMod = await vite.ssrLoadModule("/src/pages/Builder.jsx");
  const optMod = await vite.ssrLoadModule("/src/pages/Optimize.jsx");
  const catMod = await vite.ssrLoadModule("/src/pages/Catalog.jsx");
  const energyMod = await vite.ssrLoadModule("/src/pages/Energy.jsx");
  const homeMod = await vite.ssrLoadModule("/src/pages/Home.jsx");

  const {
    API_STATUS,
    LETM_AUXILIARY_LOAD_WATTS,
    checkBackendHealth,
    resolveSimulationTransition,
    resolveOptimizationTransition,
    buildDiagnosticsViewModel,
    getCompatibilityPresentation,
    formatPricingPresentation,
    formatPsuDimensions,
    calculateEnergyEstimate,
  } = helpersMod;

  const Navigation = navMod.default;
  const AnnouncementBar = annMod.default;
  const Diagnostics = diagMod.default;
  const Builder = builderMod.default;
  const Optimize = optMod.default;
  const Catalog = catMod.default;
  const Energy = energyMod.default;
  const Home = homeMod.default;

  const renderRouted = (element) =>
    renderToStaticMarkup(React.createElement(MemoryRouter, null, element));

  await t.test("AMB-08: Diagnostics never fabricate temperatures, stability %, or VRAM adequacy", () => {
    const diagNullHtml = renderRouted(
      React.createElement(Diagnostics, {
        build: { cpu: "c1", gpu: "g1", cooler: "cl1", case: "cs1" },
        db: {},
        result: null,
        ambientTemp: 30,
        simulationError: null,
      })
    );
    assert.doesNotMatch(diagNullHtml, /45°C|50°C|35°C|75%|Thermal safety verified|>Optimal</);
    assert.match(diagNullHtml, /Unavailable/);
    assert.match(diagNullHtml, /Lumped-Element Thermal Model \(LETM\)/);

    const diagUnverifiedVramHtml = renderRouted(
      React.createElement(Diagnostics, {
        build: { cpu: "c1", gpu: "g1", cooler: "cl1", case: "cs1" },
        db: {},
        result: {
          cpu_temp_c: null,
          gpu_temp_c: null,
          case_internal_temp_c: null,
          frametime_stability_pct: null,
          thermal_status: null,
          vram_status: "Unverified (GPU VRAM capacity unavailable)",
        },
        ambientTemp: 30,
      })
    );
    assert.doesNotMatch(diagUnverifiedVramHtml, /45°C|50°C|35°C|75%|buffer is adequate/i);
    assert.match(diagUnverifiedVramHtml, /Unverified \(GPU VRAM capacity unavailable\)/);
    assert.match(diagUnverifiedVramHtml, /never assumed adequate/i);

    const vmValid = buildDiagnosticsViewModel({
      cpu_temp_c: 68.4,
      gpu_temp_c: 71.2,
      case_internal_temp_c: 36.8,
      frametime_stability_pct: 84.5,
      bottleneck_percentage: 0,
      bottleneck_status: "Balanced Synergy",
      thermal_status: "Stable",
      vram_status: "Optimal Capacity",
    });
    assert.equal(Math.round(vmValid.cpuTempC), 68);
    assert.equal(vmValid.frametimeStabilityPct, 84.5);
    assert.equal(vmValid.vramAssessment.state, "adequate");
  });

  await t.test("AMB-09 & Defect 2: Simulation/Optimization start & failure clear stale results; health badges reflect status", async () => {
    // idle -> start
    const simStartFromIdle = resolveSimulationTransition(
      { status: "idle", result: null, error: null },
      { type: "start" }
    );
    assert.equal(simStartFromIdle.status, "loading");
    assert.equal(simStartFromIdle.result, null);
    assert.equal(simStartFromIdle.error, null);

    // start -> success
    const simSuccess = resolveSimulationTransition(simStartFromIdle, {
      type: "success",
      result: { predicted_fps: 90, total_price_rm: 3500 },
    });
    assert.equal(simSuccess.status, "success");
    assert.equal(simSuccess.result.predicted_fps, 90);
    assert.equal(simSuccess.error, null);

    // success -> start (must clear old result immediately)
    const simRestart = resolveSimulationTransition(simSuccess, { type: "start" });
    assert.equal(simRestart.status, "loading");
    assert.equal(simRestart.result, null);
    assert.equal(simRestart.error, null);

    // start -> error
    const simStartErr = resolveSimulationTransition(simRestart, {
      type: "error",
      error: "HTTP 503 Unavailable",
    });
    assert.equal(simStartErr.status, "error");
    assert.equal(simStartErr.result, null);
    assert.equal(simStartErr.error, "HTTP 503 Unavailable");

    // success -> error
    const simErrFromSuccess = resolveSimulationTransition(simSuccess, {
      type: "error",
      error: "HTTP 500 Internal Server Error",
    });
    assert.equal(simErrFromSuccess.status, "error");
    assert.equal(simErrFromSuccess.result, null);
    assert.equal(simErrFromSuccess.error, "HTTP 500 Internal Server Error");

    // optimization success -> new optimization start -> failure
    const optSuccess = resolveOptimizationTransition(
      { status: "idle", result: null, error: null },
      { type: "success", result: { total_price_rm: 3400, composite_gaming_score: 1100 } }
    );
    assert.equal(optSuccess.status, "success");
    assert.equal(optSuccess.result.total_price_rm, 3400);

    const optRestart = resolveOptimizationTransition(optSuccess, { type: "start" });
    assert.equal(optRestart.status, "loading");
    assert.equal(optRestart.result, null);
    assert.equal(optRestart.error, null);

    const optFailed = resolveOptimizationTransition(optRestart, {
      type: "error",
      error: "No compatible configuration found",
    });
    assert.equal(optFailed.status, "error");
    assert.equal(optFailed.result, null);
    assert.equal(optFailed.error, "No compatible configuration found");

    const diagLoadingHtml = renderRouted(
      React.createElement(Diagnostics, {
        build: { cpu: "c1", gpu: "g1", cooler: "cl1", case: "cs1" },
        db: {},
        result: simRestart.result,
        simulationStatus: simRestart.status,
        simulationError: simRestart.error,
      })
    );
    assert.match(diagLoadingHtml, /Running hardware simulation/);
    assert.doesNotMatch(diagLoadingHtml, /90 FPS/);

    const diagFailedHtml = renderRouted(
      React.createElement(Diagnostics, {
        build: { cpu: "c1", gpu: "g1", cooler: "cl1", case: "cs1" },
        db: {},
        result: simErrFromSuccess.result,
        simulationError: simErrFromSuccess.error,
      })
    );
    assert.match(diagFailedHtml, /Simulation Request Failed/);
    assert.doesNotMatch(diagFailedHtml, /90 FPS/);

    const builderFailedHtml = renderRouted(
      React.createElement(Builder, {
        db: {},
        build: {},
        result: simErrFromSuccess.result,
        simulationStatus: simErrFromSuccess.status,
        simulationError: simErrFromSuccess.error,
      })
    );
    assert.match(builderFailedHtml, /Simulation Error \(Stale Results Cleared\)/);
    assert.match(builderFailedHtml, /HTTP 500 Internal Server Error/);
    assert.doesNotMatch(builderFailedHtml, /RM 3500\.00/);

    assert.equal(
      await checkBackendHealth("http://localhost:8000", async () => ({ ok: true })),
      API_STATUS.CONNECTED
    );
    assert.equal(
      await checkBackendHealth("http://localhost:8000", async () => ({ ok: false })),
      API_STATUS.UNAVAILABLE
    );
    assert.equal(
      await checkBackendHealth("http://localhost:8000", async () => {
        throw new Error("ECONNREFUSED");
      }),
      API_STATUS.DISCONNECTED
    );

    for (const [status, expectedNavText, expectedAnnText] of [
      [API_STATUS.CHECKING, "Checking API...", "Checking Status"],
      [API_STATUS.CONNECTED, "API Connected", "Backend Online"],
      [API_STATUS.UNAVAILABLE, "API Unavailable", "Backend Unavailable"],
      [API_STATUS.DISCONNECTED, "API Disconnected", "Backend Offline"],
    ]) {
      const navHtml = renderRouted(React.createElement(Navigation, { result: null, apiStatus: status }));
      const annHtml = renderToStaticMarkup(React.createElement(AnnouncementBar, { apiStatus: status }));
      assert.ok(navHtml.includes(expectedNavText), `Expected Navigation '${expectedNavText}'`);
      assert.ok(annHtml.includes(expectedAnnText), `Expected AnnouncementBar '${expectedAnnText}'`);
      assert.doesNotMatch(navHtml, /API CONNECTED/);
      assert.doesNotMatch(annHtml, /LIVE SYSTEM/);
    }
  });

  await t.test("AMB-10: Compatibility preserves all 4 statuses and non-compatible checks with real backend shapes", () => {
    const sampleChecksByStatus = {
      COMPATIBLE: [
        { check_id: "cpu_mobo_socket", category: "Socket", status: "COMPATIBLE", message: "LGA1700 match." },
      ],
      WARNING: [
        { check_id: "ram_channels", category: "Memory", status: "WARNING", message: "Single-channel bottleneck risk." },
      ],
      UNVERIFIED: [
        { check_id: "cooler_case_clearance", category: "Clearance", status: "UNVERIFIED", message: "Chassis cooler clearance missing." },
      ],
      INCOMPATIBLE: [
        { check_id: "cpu_mobo_socket", category: "Socket", status: "INCOMPATIBLE", message: "AM4 CPU does not fit LGA1700 socket." },
      ],
    };

    for (const [compatStatus, expectedBadge] of [
      ["COMPATIBLE", "COMPATIBLE • Compatible"],
      ["WARNING", "WARNING • Compatible with Warnings"],
      ["UNVERIFIED", "UNVERIFIED • Unverified Specifications"],
      ["INCOMPATIBLE", "INCOMPATIBLE • Incompatible"],
    ]) {
      const counts = {
        total: 19,
        compatible: compatStatus === "COMPATIBLE" ? 19 : 18,
        warning: compatStatus === "WARNING" ? 1 : 0,
        unverified: compatStatus === "UNVERIFIED" ? 1 : 0,
        incompatible: compatStatus === "INCOMPATIBLE" ? 1 : 0,
      };
      const compatPayload = {
        overall_status: compatStatus,
        is_compatible: compatStatus === "COMPATIBLE" || compatStatus === "WARNING",
        counts,
        warnings: compatStatus === "COMPATIBLE" ? [] : [sampleChecksByStatus[compatStatus][0].message],
        checks: sampleChecksByStatus[compatStatus],
      };

      const pres = getCompatibilityPresentation(compatPayload);
      assert.equal(pres.status, compatStatus);
      assert.equal(pres.counts.compatible, counts.compatible);
      assert.equal(pres.counts.warning, counts.warning);
      assert.equal(pres.counts.unverified, counts.unverified);
      assert.equal(pres.counts.incompatible, counts.incompatible);

      const optHtml = renderRouted(
        React.createElement(Optimize, {
          initialResult: {
            cpu: { cpu_id: "c1", name: "Test CPU" },
            mobo: { mobo_id: "m1", name: "Test Mobo" },
            gpu: { gpu_id: "g1", name: "Test GPU" },
            cooler: { cooler_id: "cl1", name: "Test Cooler" },
            case: { case_id: "cs1", name: "Test Case" },
            ram: { ram_id: "r1", name: "Test RAM" },
            psu: { psu_id: "p1", name: "Test PSU" },
            storage: { storage_id: "s1", name: "Test SSD" },
            total_price_rm: 3200,
            composite_gaming_score: 1200,
            catalog_game_fps: { "Cyberpunk 2077": 75 },
            compatibility: compatPayload,
          },
        })
      );
      assert.ok(optHtml.includes(expectedBadge), `Optimize must show '${expectedBadge}'`);
      if (compatStatus !== "COMPATIBLE") {
        assert.ok(optHtml.includes(sampleChecksByStatus[compatStatus][0].message));
        assert.ok(optHtml.includes(`Compatible: ${counts.compatible}`));
      }
      assert.doesNotMatch(optHtml, /100% physical clearance|10 Tolerance Rules|~?RM\s*820/i);

      const builderHtml = renderRouted(
        React.createElement(Builder, {
          db: {},
          build: {},
          result: {
            total_price_rm: 3100,
            predicted_fps: 80,
            fps_1pct_low: 62,
            frametime_stability_pct: 77.5,
            compatibility: compatPayload,
          },
        })
      );
      assert.ok(builderHtml.includes(expectedBadge), `Builder must show '${expectedBadge}'`);
      assert.ok(builderHtml.includes(`Compatible: ${counts.compatible}`));
      if (compatStatus !== "COMPATIBLE") {
        assert.ok(builderHtml.includes(sampleChecksByStatus[compatStatus][0].message));
      }
    }
  });

  await t.test("AMB-13 & Defect 1: Optimizer LIVE component_pricing without is_available works and invalid LIVE flags/prices are rejected", () => {
    // 1. Real /optimize component_pricing LIVE shape (no is_available field!)
    const optLive = formatPricingPresentation({
      data_status: "LIVE",
      is_live_price: true,
      price_rm: 489,
      msrp_rm: 520,
      best_platform: "Shopee",
      platform: "Shopee",
    });
    assert.equal(optLive.status, "LIVE");
    assert.equal(optLive.isLive, true);
    assert.equal(optLive.bestPlatform, "Shopee");
    assert.equal(optLive.priceText, "RM 489.00");

    // 2. Render Optimize.jsx with /optimize component_pricing payload
    const optPricingHtml = renderRouted(
      React.createElement(Optimize, {
        initialResult: {
          cpu: { cpu_id: "i5_12400F", name: "Intel Core i5-12400F", price: 520 },
          mobo: { mobo_id: "b660m_ds3h", name: "B660M DS3H", price: 450 },
          gpu: { gpu_id: "rtx_4060_twin", name: "Zotac RTX 4060 Twin Edge", price: 1350 },
          cooler: { cooler_id: "air_ag400", name: "Deepcool AG400", price: 95 },
          case: { case_id: "atx_mesh", name: "Corsair 4000D", price: 380 },
          ram: { ram_id: "ddr4_16gb", name: "Kingston Fury 16GB", price: 180 },
          psu: { psu_id: "psu_550w", name: "Corsair CV550", price: 220 },
          storage: { storage_id: "ssd_500gb", name: "Kingston NV2 500GB", price: 150 },
          total_price_rm: 3299,
          composite_gaming_score: 1200,
          catalog_game_fps: { "Cyberpunk 2077": 78 },
          compatibility: {
            overall_status: "COMPATIBLE",
            is_compatible: true,
            counts: { total: 19, compatible: 19, warning: 0, unverified: 0, incompatible: 0 },
            warnings: [],
            checks: [],
          },
          component_pricing: {
            cpu: {
              price_rm: 489.0,
              msrp_rm: 520.0,
              data_status: "LIVE",
              is_live_price: true,
              best_platform: "Shopee",
              price_source: "Shopee",
            },
            mobo: {
              price_rm: 450.0,
              msrp_rm: 450.0,
              data_status: "ESTIMATED",
              is_live_price: false,
              best_platform: null,
              price_source: "Catalog MSRP (Estimated Listing Ignored)",
            },
            gpu: {
              price_rm: 1350.0,
              msrp_rm: 1350.0,
              data_status: "UNAVAILABLE",
              is_live_price: false,
              best_platform: "Lazada",
              price_source: "Catalog MSRP",
            },
          },
        },
      })
    );
    assert.match(optPricingHtml, /RM 489\.00/);
    assert.match(optPricingHtml, /Live • Shopee/);
    assert.match(optPricingHtml, /MSRP Fallback \(Est\. Excluded\)/);
    assert.doesNotMatch(optPricingHtml, /Live • Lazada/);

    // 3. Explicit rejection: LIVE with is_live_price === false
    const rejectedLiveFlag = formatPricingPresentation({
      data_status: "LIVE",
      is_live_price: false,
      price_rm: 489,
      msrp_rm: 520,
      best_platform: "Shopee",
    });
    assert.equal(rejectedLiveFlag.isLive, false);
    assert.equal(rejectedLiveFlag.bestPlatform, null);
    assert.equal(rejectedLiveFlag.priceText, "RM 520.00");

    // 4. Explicit rejection: LIVE with is_available === false
    const rejectedAvailFlag = formatPricingPresentation({
      data_status: "LIVE",
      is_available: false,
      market_price: 489,
      msrp: 520,
      best_platform: "Shopee",
    });
    assert.equal(rejectedAvailFlag.isLive, false);
    assert.equal(rejectedAvailFlag.bestPlatform, null);
    assert.equal(rejectedAvailFlag.priceText, "RM 520.00");

    // 5. Explicit rejection: UNAVAILABLE with valid MSRP + non-null best_platform
    const unavailWithPlatform = formatPricingPresentation({
      data_status: "UNAVAILABLE",
      is_available: false,
      msrp: 520,
      price: 520,
      best_platform: "Shopee",
    });
    assert.equal(unavailWithPlatform.status, "UNAVAILABLE");
    assert.equal(unavailWithPlatform.isLive, false);
    assert.equal(unavailWithPlatform.bestPlatform, null);
    assert.equal(unavailWithPlatform.priceText, "RM 520.00");

    // 6. Explicit rejection: LIVE with missing, zero, or NaN price
    for (const badPrice of [null, 0, Number.NaN]) {
      const badLive = formatPricingPresentation({
        data_status: "LIVE",
        is_live_price: true,
        price_rm: badPrice,
        msrp_rm: 520,
        best_platform: "Shopee",
      });
      assert.equal(badLive.isLive, false);
      assert.equal(badLive.bestPlatform, null);
    }

    // 7. PSU dimensions + Catalog Reference Only & heuristic labels
    assert.equal(formatPsuDimensions({ form_factor: "ATX", length_mm: null }), "Length: Unknown");
    assert.equal(formatPsuDimensions({ form_factor: "ATX", length_mm: 160 }), "160mm");

    const catalogHtml = renderRouted(
      React.createElement(Catalog, {
        db: {
          gpu: {
            ref_gpu: {
              gpu_id: "rtx_4070_dual",
              name: "NVIDIA GeForce RTX 4070 12GB (Reference)",
              canonical_model_name: "NVIDIA GeForce RTX 4070",
              brand: "NVIDIA",
              canonical_base_score: 21500,
              is_reference_only: true,
              msrp: null,
              price: null,
              data_status: "UNAVAILABLE",
            },
            est_gpu: {
              gpu_id: "rtx_4060_twin",
              name: "Zotac RTX 4060 Twin Edge",
              canonical_model_name: "NVIDIA GeForce RTX 4060",
              brand: "Zotac",
              canonical_base_score: 17000,
              is_reference_only: false,
              msrp: 1350,
              price: 1350,
              data_status: "ESTIMATED",
              is_available: false,
              platform: "Lazada",
            },
          },
          psu: {
            psu_1: {
              psu_id: "psu_1",
              name: "No-Length PSU",
              form_factor: "ATX",
              length_mm: null,
              wattage: 650,
              price: null,
              data_status: "UNAVAILABLE",
            },
          },
        },
      })
    );
    assert.match(catalogHtml, /Reference Only/);
    assert.match(catalogHtml, /Canonical Model:/);
    assert.match(catalogHtml, /Manufacturer \/ Brand: Zotac/);
    assert.match(catalogHtml, /Canonical Model Index \(Heuristic\)/);
    assert.match(catalogHtml, /MSRP Fallback \(Est\. Excluded\)/);
    assert.match(catalogHtml, /Length: Unknown/);
    assert.doesNotMatch(catalogHtml, /140mm|Live on Lazada|RM 0\.00|RM NaN/);
  });

  await t.test("Defect 4: Builder guards marketplace links, drawer PSU length, and invalid BOM totals", () => {
    // Missing GPU in DB -> zero Shopee/Lazada links
    const missingGpuHtml = renderRouted(
      React.createElement(Builder, {
        db: { gpu: {} },
        build: { gpu: "nonexistent_gpu" },
        result: null,
      })
    );
    assert.doesNotMatch(missingGpuHtml, /shopee\.com\.my|lazada\.com\.my/i);
    assert.match(missingGpuHtml, /Marketplace search links unavailable/);

    // Reference-only GPU -> zero Shopee/Lazada links
    const refGpuHtml = renderRouted(
      React.createElement(Builder, {
        db: {
          gpu: {
            rtx_4070_dual: {
              gpu_id: "rtx_4070_dual",
              name: "NVIDIA GeForce RTX 4070 (Reference)",
              is_reference_only: true,
            },
          },
        },
        build: { gpu: "rtx_4070_dual" },
        result: null,
      })
    );
    assert.doesNotMatch(refGpuHtml, /shopee\.com\.my|lazada\.com\.my/i);
    assert.match(refGpuHtml, /Reference benchmark GPU only/);

    // Valid retail GPU -> Shopee & Lazada links rendered
    const retailGpuHtml = renderRouted(
      React.createElement(Builder, {
        db: {
          gpu: {
            rtx_4060_twin: {
              gpu_id: "rtx_4060_twin",
              name: "Zotac RTX 4060 Twin Edge",
              is_reference_only: false,
            },
          },
        },
        build: { gpu: "rtx_4060_twin" },
        result: null,
      })
    );
    assert.match(retailGpuHtml, /shopee\.com\.my\/search\?keyword=Zotac/);
    assert.match(retailGpuHtml, /lazada\.com\.my\/catalog\/\?q=Zotac/);

    // Drawer with missing PSU length -> Length: Unknown (never 140mm)
    const drawerHtml = renderRouted(
      React.createElement(Builder, {
        initialDrawer: "psu",
        build: { psu: "psu_unknown_len" },
        db: {
          psu: {
            psu_unknown_len: {
              psu_id: "psu_unknown_len",
              name: "Generic 650W PSU",
              form_factor: "ATX",
              length_mm: null,
              wattage: 650,
              efficiency: "80+ Bronze",
              price: null,
              msrp: null,
              data_status: "UNAVAILABLE",
              is_available: false,
            },
          },
        },
        result: null,
      })
    );
    assert.doesNotMatch(drawerHtml, /140mm|RM 0\.00|RM NaN/);
    assert.match(drawerHtml, /Length: Unknown/);
    assert.match(drawerHtml, /Price Unavailable/);

    // Invalid BOM totals (null, NaN, bad string) -> no throw, no RM NaN
    for (const badFinancials of [
      { purchasable_total_rm: null, total_cost_rm: null, reference_only_value_rm: null },
      { purchasable_total_rm: Number.NaN, total_cost_rm: 3200, reference_only_value_rm: Number.NaN },
      { total_cost_rm: "invalid" },
    ]) {
      const bomHtml = renderRouted(
        React.createElement(Builder, {
          db: {},
          build: {},
          initialBomData: {
            report_title: "EcoBuild BOM",
            workload_target: "Cyberpunk 2077 (1080p)",
            has_reference_only_components: false,
            system_telemetry: { predicted_fps: null, fps_1pct_low: null },
            compatibility: { overall_status: "COMPATIBLE" },
            warnings: [],
            financials: badFinancials,
            components: [
              {
                category: "GPU",
                name: "Test Reference GPU",
                is_reference_only: true,
                is_purchasable: false,
                data_status: "REFERENCE_ONLY",
                price_rm: null,
                msrp_rm: null,
                shopee_link: "https://shopee.com.my/should-not-render",
              },
            ],
          },
        })
      );
      assert.match(bomHtml, /Price Unavailable/);
      assert.doesNotMatch(bomHtml, /RM NaN|should-not-render/);
    }
  });

  await t.test("AMB-14: Energy calculator handles missing CPU TDP, GPU TDP, and PSU efficiency while disclosing LETM 35W & idle 45W", () => {
    const missingCpu = calculateEnergyEstimate({
      cpu: { name: "Unknown TDP CPU", tdp_watts: null },
      gpu: { name: "RTX 4060", tdp_watts: 115 },
      psu: { efficiency: "80+ Gold" },
    });
    assert.equal(missingCpu.isComplete, false);
    assert.equal(missingCpu.wallLoadWatts, null);
    assert.deepEqual(missingCpu.missingInputs, ["CPU rated TDP"]);

    const energyMissingCpuHtml = renderRouted(
      React.createElement(Energy, {
        build: { cpu: "c_missing", gpu: "g_ok", psu: "p_ok" },
        db: {
          cpu: { c_missing: { name: "Mystery CPU", tdp_watts: null } },
          gpu: { g_ok: { name: "RTX 4060", tdp_watts: 115 } },
          psu: { p_ok: { name: "Gold PSU", efficiency: "80+ Gold" } },
        },
      })
    );
    assert.match(energyMissingCpuHtml, /Energy Calculation Incomplete/);
    assert.match(energyMissingCpuHtml, /CPU rated TDP/);
    assert.doesNotMatch(energyMissingCpuHtml, /\b65W\b/);

    const missingGpu = calculateEnergyEstimate({
      cpu: { name: "Core i5-12400F", tdp_watts: 65 },
      gpu: { name: "Unknown TDP GPU", tdp_watts: null },
      psu: { efficiency: null },
    });
    assert.equal(missingGpu.isComplete, false);
    assert.equal(missingGpu.efficiencyAssumed, true);
    assert.equal(missingGpu.psuEfficiency, 0.82);
    assert.deepEqual(missingGpu.missingInputs, ["GPU rated TDP"]);

    const energyMissingGpuHtml = renderRouted(
      React.createElement(Energy, {
        build: { cpu: "c_ok", gpu: "g_missing", psu: "p_missing_eff" },
        db: {
          cpu: { c_ok: { name: "Core i5-12400F", tdp_watts: 65 } },
          gpu: { g_missing: { name: "Mystery GPU", tdp_watts: null } },
          psu: { p_missing_eff: { name: "Generic PSU", efficiency: null } },
        },
      })
    );
    assert.match(energyMissingGpuHtml, /Energy Calculation Incomplete/);
    assert.match(energyMissingGpuHtml, /GPU rated TDP/);
    assert.match(energyMissingGpuHtml, /Assumed 82% baseline — efficiency rating unavailable/);
    assert.match(energyMissingGpuHtml, /35W/);
    assert.match(energyMissingGpuHtml, /45W/);
    assert.doesNotMatch(energyMissingGpuHtml, /\b115W\b/);

    const validEnergy = calculateEnergyEstimate({
      cpu: { tdp_watts: 65 },
      gpu: { tdp_watts: 115 },
      psu: { efficiency: "80+ Gold" },
      gamingHours: 4,
      idleHours: 4,
      tnbRateTier: 0.516,
    });
    assert.equal(validEnergy.isComplete, true);
    assert.equal(LETM_AUXILIARY_LOAD_WATTS, 35);
    assert.equal(validEnergy.componentLoadWatts, 65 + 115 + 35);
    assert.equal(validEnergy.wallLoadWatts, Math.round(215 / 0.9));

    const energyValidHtml = renderRouted(
      React.createElement(Energy, {
        build: { cpu: "c_ok", gpu: "g_ok", psu: "p_ok" },
        db: {
          cpu: { c_ok: { name: "Core i5-12400F", tdp_watts: 65 } },
          gpu: { g_ok: { name: "RTX 4060", tdp_watts: 115 } },
          psu: { p_ok: { name: "Gold PSU", efficiency: "80+ Gold" } },
        },
      })
    );
    assert.match(energyValidHtml, /35W/);
    assert.match(energyValidHtml, /45W/);
    assert.match(energyValidHtml, /LETM/);
    assert.match(energyValidHtml, /239[\s\S]{0,60}Watts/);
    assert.doesNotMatch(energyValidHtml, /Auxiliary Platform Load[\s\S]{0,220}>50W</);
  });

  await t.test("AMB-18: Home copy & frontend source files contain zero stale marketing/technical claims", () => {
    const homeHtml = renderRouted(React.createElement(Home));
    assert.match(homeHtml, /Decision Support System/);
    assert.match(homeHtml, /Branch-and-Bound Build Optimization/);
    assert.doesNotMatch(homeHtml, /real-time|Knapsack/i);

    const frontendFiles = collectSourceFiles(path.join(frontendRoot, "src"), [".js", ".jsx"]);
    for (const filePath of frontendFiles) {
      const src = fs.readFileSync(filePath, "utf8");
      const rel = path.relative(repoRoot, filePath);
      assert.doesNotMatch(src, /API CONNECTED/, `Stale 'API CONNECTED' found in ${rel}`);
      assert.doesNotMatch(src, /LIVE SYSTEM/, `Stale 'LIVE SYSTEM' found in ${rel}`);
      assert.doesNotMatch(src, /10 Tolerance Rules/, `Stale '10 Tolerance Rules' found in ${rel}`);
      assert.doesNotMatch(src, /RM\s*820/, `Stale 'RM 820' found in ${rel}`);
      assert.doesNotMatch(src, /100% physical clearance/i, `Stale '100% physical clearance' found in ${rel}`);
      assert.doesNotMatch(src, /real-time/i, `Stale 'real-time' claim found in ${rel}`);
      assert.doesNotMatch(src, /knapsack/i, `Stale 'knapsack' claim found in ${rel}`);
    }
  });
});
