/**
 * frontend/tests/batch4_contracts.test.mjs
 *
 * Automated frontend regression tests for Phase 2.5 Batch 4B:
 * - Shared extractApiErrorMessage handling string, FastAPI 422 array, object, null, and invalid details
 * - Zero '[object Object]' leakage in user-facing error messages
 * - Optimize.jsx renders separated pruning counters & verification disclosures
 */

import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { createServer } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");

test("Batch 4B error detail extractor & Optimize telemetry disclosures", async (t) => {
  const vite = await createServer({
    root: frontendRoot,
    server: { middlewareMode: true, hmr: false },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  t.after(() => vite.close());

  const helpersMod = await vite.ssrLoadModule("/src/utils/uiStateHelpers.js");
  const optMod = await vite.ssrLoadModule("/src/pages/Optimize.jsx");
  const { extractApiErrorMessage } = helpersMod;
  const Optimize = optMod.default;

  await t.test("extractApiErrorMessage safely formats all backend error shapes", () => {
    // 1. String detail
    assert.equal(
      extractApiErrorMessage({ detail: "Unsupported resolution '720p'." }, "Fallback"),
      "Unsupported resolution '720p'."
    );

    // 2. FastAPI 422 validation error array detail
    const fastapi422 = extractApiErrorMessage(
      {
        detail: [
          {
            type: "float_parsing",
            loc: ["body", "budget"],
            msg: "Input should be a valid number",
            input: "abc",
          },
          {
            type: "missing",
            loc: ["body", "game_name"],
            msg: "Field required",
          },
        ],
      },
      "Validation failed"
    );
    assert.equal(fastapi422, "budget: Input should be a valid number; game_name: Field required");
    assert.doesNotMatch(fastapi422, /\[object Object\]/);

    // 3. Structured object detail (infeasible optimization 422 & seed 422)
    assert.equal(
      extractApiErrorMessage(
        {
          detail: {
            code: "INFEASIBLE_CONFIGURATION",
            message: "No compatible storage configuration exists in the catalog.",
            pruning_summary: { primary_combinations: 10 },
          },
        },
        "Fallback"
      ),
      "No compatible storage configuration exists in the catalog."
    );

    assert.equal(
      extractApiErrorMessage(
        {
          detail: {
            message: "Catalog referential integrity validation failed: CPU 'x' -> unknown",
            invalid_references: [{ category: "CPU", product_id: "x" }],
          },
        },
        "Fallback"
      ),
      "Catalog referential integrity validation failed: CPU 'x' -> unknown"
    );

    // 4. Null / missing detail / empty / unexpected formats fall back safely
    for (const badPayload of [null, undefined, {}, { detail: null }, { detail: [] }, { detail: { nested: {} } }, 404, false]) {
      const msg = extractApiErrorMessage(badPayload, "Request failed cleanly.");
      assert.equal(msg, "Request failed cleanly.");
      assert.doesNotMatch(msg, /\[object Object\]/);
    }

    // 5. Raw string payload
    assert.equal(extractApiErrorMessage("  Gateway timeout  ", "Fallback"), "Gateway timeout");
  });

  await t.test("Optimize.jsx renders separated pruning counters & verification disclosures", () => {
    const html = renderToStaticMarkup(
      React.createElement(
        MemoryRouter,
        null,
        React.createElement(Optimize, {
          setBuild: () => {},
          setRes: () => {},
          backendUrl: "http://localhost:8000",
          initialResult: {
            cpu: { cpu_id: "c1", name: "Core i5-12400F", price: 520 },
            mobo: { mobo_id: "m1", name: "B660M", price: 450 },
            gpu: { gpu_id: "g1", name: "RTX 4060", price: 1300 },
            ram: { ram_id: "r1", name: "16GB DDR4", price: 180 },
            cooler: { cooler_id: "cl1", name: "AG400", price: 95 },
            case: { case_id: "cs1", name: "4000D", price: 380 },
            psu: { psu_id: "p1", name: "650W", price: 250 },
            storage: { storage_id: "s1", name: "1TB NVMe", price: 270 },
            total_price_rm: 3445,
            composite_gaming_score: 62.5,
            catalog_game_fps: { "Cyberpunk 2077": 80 },
            pricing_source: "Catalog MSRP Fallback",
            compatibility: {
              overall_status: "WARNING",
              is_compatible: true,
              counts: { total: 19, compatible: 18, warning: 1, unverified: 0, incompatible: 0 },
              checks: [
                {
                  check_id: "storage_mobo_interface",
                  category: "Storage",
                  status: "WARNING",
                  message: "Only 1x M.2 slot available.",
                },
              ],
            },
            optimizer_telemetry: {
              search_space_pruning: {
                primary_combinations: 120,
                pruned_by_budget_limit: 40,
                pruned_by_physical_clearance: 12,
                pruned_by_compatibility_total: 35,
                feasible_candidates_simulated: 45,
              },
              selection_rationales: {
                processor: "Selected Core i5-12400F.",
                storage: "Selected 1TB NVMe with 1x M.2 slot notice.",
              },
              assumptions_and_disclosures: [
                "Physical clearance verification relied on HARDWARE_DIMENSIONS reference lookup for case.max_gpu_len_mm.",
              ],
            },
          },
        })
      )
    );
    assert.match(html, /Physical Clearance/);
    assert.match(html, /All Compat Gates/);
    assert.match(html, />12</);
    assert.match(html, />35</);
    assert.match(html, /Assumptions &amp; Verification Disclosures/);
    assert.match(html, /HARDWARE_DIMENSIONS reference lookup/);
  });
});
