# EcoBuild — Stage 3A: Complete GPU Provenance Ingestion & Reconciliation Proposal

**Date:** 4 December 2026  
**Scope:** Secondary-data ingestion of primary **3DMark Time Spy Graphics Score** observations across the remaining `17` previously `LEGACY_UNVERIFIED` desktop GPUs (achieving **`23/23` (`100%`) GPU provenance coverage**), followed by user-authorized score reconciliation on `4` discrepant GPU models (`nv_rtx_5070_ti`, `nv_rtx_5070`, `intel_arc_b570`, `intel_arc_a750`) and their `5` retail fallback SKUs.  
**Engine & Score Discipline:** **Zero** changes to `real_engine.py`, thermal equations, calibration records (`VAL-01`–`VAL-19`), holdout records (`VAL-20`–`VAL-31`), CPU provenance records (`29` CPUs; SHA-256 `30b1cd1aaf9e016f3ef6905314b18507b5e56973587190750d502deafa7fa825`), or Neon databases.

---

## 1. Provenance Registry Transition Summary

| Governance Status | Stage 2C (Before) | Stage 3A (After) | Scope |
|---|---:|---:|---|
| **`PROVISIONAL`** | `6` | **`23`** | **`23 / 23` (100%) Desktop GPUs** backed by primary Time Spy Graphics evidence |
| **`ENGINE_ANCHOR_UNDOCUMENTED`** | `1` | `1` | `amd_ryzen_7_7800x3d` (`42000`) — queued for Stage 3B |
| **`LEGACY_UNVERIFIED`** | `45` | **`28`** | Remaining `28 / 29` CPUs (`0` unverified GPUs remain) — queued for Stage 3B |
| **`VERIFIED_BASELINE`** | `0` | `0` | All `active_source_record_id` pointers remain `null` pending reconciliation sign-off |
| **Total Records / Observations** | `52` / `36` | **`52` / `86`** | `23` `ELIGIBLE_CANDIDATE` • `54` `CONDITIONALLY_ELIGIBLE` • `9` `OBSERVATION_ONLY` |

All `50` newly ingested observations (`ts_obs37`–`ts_obs86`) come from clickable `https://` primary hardware reviews across **LanOC Reviews**, **Notebookcheck**, **ComputerBase**, **KitGuru**, and **Overclocking.com**.

---

## 2. 17-GPU Evidence vs. Legacy `base_score` Audit

| Canonical Model ID | Curr Score | Obs Count | Observed Median | Range (Min–Max) | Delta vs Curr | Spread | Confidence | Stage 3A Recommendation |
|---|---:|---:|---:|---|---:|---:|---|---|
| `nv_rtx_5090` | `48000` | `3` | `48663.0` | `47760–48895` | `+1.38%` | `2.33%` | `HIGH` | **Retain `48000`** (`±1.5%` band) |
| **`nv_rtx_5070_ti`** | `28800` | `3` | **`27727.0`** | `27445–27949` | **`-3.73%`** | `1.82%` | `HIGH` | **Reconcile candidate -> `27727`** |
| **`nv_rtx_5070`** | `23200` | `3` | **`22221.0`** | `22096–22267` | **`-4.22%`** | `0.77%` | `HIGH` | **Reconcile candidate -> `22221`** |
| `nv_rtx_4090` | `36000` | `4` | `36704.5` | `36101–37130` | `+1.96%` | `2.80%` | `HIGH` | **Retain `36000`** (`<2%`, holds `VAL-28..31` stability) |
| `nv_rtx_4070_ti_super` | `24500` | `3` | `24293.0` | `23695–24404` | `-0.84%` | `2.92%` | `HIGH` | **Retain `24500`** (`<1%`) |
| `nv_rtx_4070_super` | `21000` | `3` | `20809.0` | `20671–20867` | `-0.91%` | `0.94%` | `HIGH` | **Retain `21000`** (`<1%`, zero holdout `VAL-20..27` churn) |
| `nv_rtx_3060_ti` | `11800` | `4` | `11925.5` | `11590–11967` | `+1.06%` | `3.16%` | `HIGH` | **Retain `11800`** (`~1%`) |
| `nv_rtx_3060_12gb` | `8700` | `3` | `8637.0` | `8559–9109` | `-0.72%` | `6.37%` | `MEDIUM` | **Retain `8700`** (locks `VAL-04` anchor; factory-OC Zotac outlier) |
| **`intel_arc_b570`** | `11800` | `2` | **`12664.0`** | `12473–12855` | **`+7.32%`** | `3.02%` | `MEDIUM` | **Reconcile candidate -> `12473`** (or defer alongside `intel_arc_b580`) |
| **`intel_arc_a750`** | `11000` | `3` | **`12407.0`** | `12386–12624` | **`+12.79%`** | `1.92%` | `HIGH` | **Reconcile priority -> `12407`** (materially under-scored legacy value) |
| `amd_rx_7900_xtx` | `29000` | `4` | `30221.5` | `28720–32205` | `+4.21%` | `11.53%` | `MEDIUM` | **Retain `29000`** (stock ref median `29699.0`, `+2.41%`; Merc 310 OC skews 4-run median) |
| `amd_rx_7900_gre` | `21500` | `2` | `20959.5` | `20820–21099` | `-2.51%` | `1.33%` | `HIGH` | **Retain `21500`** (`~2.5%` marginal difference; 2 publishers) |
| `amd_rx_7700_xt` | `17000` | `3` | `16812.0` | `16777–16839` | `-1.11%` | `0.37%` | `HIGH` | **Retain `17000`** (`-1.11%`) |
| `amd_rx_7600_xt` | `11200` | `2` | `11023.5` | `10744–11303` | `-1.58%` | `5.07%` | `MEDIUM` | **Retain `11200`** (sits symmetrically between LanOC & KitGuru) |
| `amd_rx_7600` | `10800` | `3` | `10989.0` | `10806–11062` | `+1.75%` | `2.33%` | `HIGH` | **Retain `10800`** (matches MBA launch `10806`) |
| `amd_rx_6700_xt` | `12500` | `3` | `11945.0` | `11473–12858` | `-4.44%` | `11.59%` | `MEDIUM` | **Retain `12500`** (spans 2021 `11473`–`11945` to 2024 driver `12858`) |
| `amd_rx_6600` | `8200` | `2` | `8030.5` | `7979–8082` | `-2.07%` | `1.28%` | `HIGH` | **Retain `8200`** (locks `VAL-03` & `VAL-12` calibration anchors; `-2.07%`) |

---

## 3. Calibration & Holdout Zero-Impact Check

Notice that **none** of the 4 recommended reconciliation candidates (`intel_arc_a750`, `intel_arc_b570`, `nv_rtx_5070`, `nv_rtx_5070_ti`) appear in either `calibration_dataset.json` (`VAL-01`–`VAL-19`) or `validation_holdout_dataset.json` (`VAL-20`–`VAL-31`):
- Retaining `nv_rtx_4070_super` (`21000`), `nv_rtx_4090` (`36000`), `nv_rtx_3060_12gb` (`8700`), and `amd_rx_6600` (`8200`) keeps all calibration and holdout benchmarks untouched.

---

## 4. Applied Stage 3A Reconciliation Audit (Authorized & Verified)

Following explicit user authorization on 4 December 2026, the `4` canonical GPU reconciliations and `5` retail fallback SKU synchronizations were applied with zero calibration or holdout regression:

| Fixture | Target ID | Old Score | New Score | Delta | Basis |
|---|---|---:|---:|---:|---|
| `gpu_models.json` | `nv_rtx_5070_ti` | `28800` | **`27727`** | `-3.73%` | 3-publisher median (ComputerBase ref exact, `1.82%` spread) |
| `gpu_models.json` | `nv_rtx_5070` | `23200` | **`22221`** | `-4.22%` | 3-publisher median (LanOC FE exact, `0.77%` spread) |
| `gpu_models.json` | `intel_arc_b570` | `11800` | **`12473`** | `+5.70%` | ComputerBase stock reference (avoids ASRock OC factory-OC bias) |
| `gpu_models.json` | `intel_arc_a750` | `11000` | **`12407`** | `+12.79%` | 3-publisher median (ComputerBase ref exact, `1.92%` spread) |
| `gpus.json` | `rtx_5070_ti_tuf` | `28800` | **`27727`** | `-3.73%` | Canonical fallback sync |
| `gpus.json` | `rtx_5070_s_twin` | `23200` | **`22221`** | `-4.22%` | Canonical fallback sync |
| `gpus.json` | `rtx_5070_gaming_oc` | `23500` | **`22221`** | `-5.44%` | Canonical fallback sync (eliminated unverified AIB inflation) |
| `gpus.json` | `arc_b570_challenger` | `11800` | **`12473`** | `+5.70%` | Canonical fallback sync |
| `gpus.json` | `arc_a750_le` | `11000` | **`12407`** | `+12.79%` | Canonical fallback sync |

### Verification Checksums & Invariance
- **`backend/data/gpu_models.json`:** `8dda8e9ff72377e876211dc4b3521214e5853c000e8316bc94aacaab6db6e7ce` → **`8ffba7b7a4d11f08ddecbd4c0660ac646246e603b3f3d7d42c5f361458b3febb`**
- **`backend/data/gpus.json`:** `093ac6034884bbb695986c866f49b4dafa1f036ec1dea237285749679a256a75` → **`4595e6487df333097fdfc16a33b959488315d68a71493aa8c20c0d41979e58ab`**
- **`backend/data/benchmark_score_provenance.v1.json`:** `c9c649ea3f09636e8cdf5ddd05df6d470a0c1c4cee48042633a9fa7280a3d230` → **`87c06780ac728cc209e548b02ba0eba703276f8a4ade478630b6b8ba3bc5db54`**
- **29-CPU subset SHA-256 preserved:** `30b1cd1aaf9e016f3ef6905314b18507b5e56973587190750d502deafa7fa825`
- **In-sample calibration (`VAL-01`–`VAL-19`, offline):** Avg `MAE 30.32 FPS, RMSE 50.40 FPS, MAPE 11.56%, R² 0.9053`; 1% Low `MAE 33.84 FPS, RMSE 59.62 FPS, MAPE 17.54%, R² 0.6703` (identical).
- **Independent holdout (`VAL-20`–`VAL-31`, offline):** Avg `MAE 45.67 FPS, RMSE 57.34 FPS, MAPE 27.12%, R² 0.5781`; 1% Low `MAE 47.98 FPS, RMSE 61.58 FPS, MAPE 36.66%, R² -0.3076` (identical).

