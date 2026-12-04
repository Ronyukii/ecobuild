# EcoBuild — Stage 3B: Complete CPU Benchmark Provenance & Throughput Scale Analysis

**Date:** 4 December 2026  
**Scope:** Secondary-data ingestion of primary editorial **Cinebench R23 Multi-Core** (`nT`) benchmark evidence across all **`29 / 29` (`100%`) desktop CPUs** (`15` Intel LGA1700 + `14` AMD AM4/AM5), closing out **`100%` (`52 / 52`)** canonical hardware provenance across EcoBuild with **`0` `LEGACY_UNVERIFIED`** and **`0` `ENGINE_ANCHOR_UNDOCUMENTED`** models remaining.  
**Engine & Fixture Discipline:** **Zero** modifications to `real_engine.py`, `cpu_models.json`, `cpus.json`, `gpu_models.json`, `gpus.json`, `calibration_dataset.json`, `validation_holdout_dataset.json`, or Neon databases. All `23` GPU provenance records (`86` observations, SHA-256 `f70529d5cda9c14c0667cb3d1d1b583b793bd7b02e24cd4d0d6565867f15b40f`) remain byte-for-byte unchanged.

---

## 1. Combined Registry Status (`52 / 52` Canonical Models)

| Governance Status | After Stage 3A | After Stage 3B | Total Traceable Evidence |
|---|---:|---:|---|
| **`PROVISIONAL`** | `23` (GPUs only) | **`52` (`23` GPUs + `29` CPUs)** | `168` primary observations (`86` GPU + `82` CPU) |
| **`ENGINE_ANCHOR_UNDOCUMENTED`** | `1` (`amd_ryzen_7_7800x3d`) | **`0`** | Anchor `42000` now documented alongside `3` primary R23 runs (`17600`, `18261`, `18475`) |
| **`LEGACY_UNVERIFIED`** | `28` (all other CPUs) | **`0`** | **100% legacy-unverified phase-out completed** |
| **`VERIFIED_BASELINE`** | `0` | `0` | All `active_source_record_id` pointers remain `null` (engine scale preserved provisionally) |

Qualification totals across all `168` ingested observations: **`37` `ELIGIBLE_CANDIDATE`**, **`122` `CONDITIONALLY_ELIGIBLE`**, **`9` `OBSERVATION_ONLY`** (`0` crowdsourced/blacklisted domains).

---

## 2. Scale Alignment Discovery: Why Raw R23 Scores Are NOT Dropped Directly Into `cpu_models.json`

Across all `29` CPUs, EcoBuild's legacy synthetic CPU `base_score` correlates strongly with primary editorial **Cinebench R23 Multi-Core** medians (**Pearson `r = 0.9686`, `R² = 0.9382`**), following two clear structural regimes:

1. **Non-X3D Throughput Alignment (`1.48×`–`1.99×`, median `1.755×`):** Legacy `base_score` values sit on a ~`1.75×` upscaled multi-core throughput scale relative to Cinebench R23 Multi-Core (`14200`–`60500` vs `7939`–`38517` R23 pts).
2. **AMD 3D V-Cache Gaming Uplift (`2.23×`–`2.30×`):** The `3` X3D parts (`amd_ryzen_7_5700x3d`, `amd_ryzen_7_5800x3d`, `amd_ryzen_7_7800x3d`) intentionally encode ~`+25%–31%` gaming-workload uplift above their pure R23 rendering score (specifically setting `amd_ryzen_7_7800x3d = 42000`, which serves as `real_engine.REFERENCE_CPU_SCORE`).
3. **Engine & Calibration Preservation:** Replacing `cpu_models.json` `base_score` values with raw `1:1` Cinebench R23 scores (`42000 -> 18261`) without recalibrating protected equations in `real_engine.py` would immediately break FPS prediction accuracy across `VAL-01`–`VAL-19` and `VAL-20`–`VAL-31`. Therefore, all `29` CPU `base_score` values are retained provisionally (`PROVISIONAL`, `active_source_record_id = null`), with exact scale factors and R23 citations recorded transparently in `benchmark_score_provenance.v1.json`.

---

## 3. Complete 29-CPU Primary Evidence & Scale Table

| Canonical Model ID | Legacy `base_score` | Ingested Obs | R23 Median (pts) | Legacy / R23 Ratio | Spread | Confidence | SKU Mapping / Notes |
|---|---:|---:|---:|---:|---:|---|---|
| `intel_i3_12100f` | `14200` | `3` | `8527.0` | `1.67×` | `11.11%` | `HIGH` | Exact SKU (`TPU`, `ComputerBase`, `eTeknix`) |
| `intel_i3_13100f` | `15100` | `2` | `8424.0` | `1.79×` | `9.43%` | `MEDIUM` | Exact SKU (`Hardwareluxx`, `eTeknix`) |
| `intel_i3_14100f` | `15800` | `2` | `7939.0` | `1.99×` | `12.14%` | `MEDIUM` | `KitGuru` exact + `eTeknix` `i3-14100` focal |
| `intel_i5_12400f` | `19500` | `3` | `11801.0` | `1.65×` | `3.36%` | `HIGH` | `TPU` exact + `CB`/`eTeknix` `i5-12400` sibling |
| `intel_i5_12600kf` | `27500` | `3` | `17528.0` | `1.57×` | `0.89%` | `HIGH` | Identical-compute `i5-12600K` (`TPU`, `CB`, `HLX`) |
| `intel_i5_13400f` | `25500` | `3` | `14311.0` | `1.78×` | `6.83%` | `HIGH` | Exact SKU (`TPU` focal, `CB`, `HLX`) |
| `intel_i5_13500` | `31000` | `3` | `17838.0` | `1.74×` | `21.33%` | `MEDIUM` | Exact SKU (`HLX` 65W, `CB` 65W, `TechSpot` unlocked PL) |
| `intel_i5_13600kf` | `37800` | `3` | `24029.0` | `1.57×` | `2.83%` | `HIGH` | Identical-compute `i5-13600K` (`TPU`, `CB`, `HLX`) |
| `intel_i5_14400f` | `26200` | `3` | `13734.0` | `1.91×` | `9.90%` | `HIGH` | Exact SKU (`CB` focal, `KitGuru` focal, `eTeknix`) |
| `intel_i5_14600kf` | `39000` | `3` | `23506.0` | `1.66×` | `4.02%` | `HIGH` | Identical-compute `i5-14600K` (`TPU`, `LanOC`, `eTeknix`) |
| `intel_i7_12700kf` | `33800` | `3` | `22882.0` | `1.48×` | `1.02%` | `HIGH` | Identical-compute `i7-12700K` (`TPU`, `CB`, `HLX`) |
| `intel_i7_13700kf` | `45800` | `3` | `30770.0` | `1.49×` | `1.08%` | `HIGH` | Identical-compute `i7-13700K` (`TPU`, `CB`, `HLX`) |
| `intel_i7_14700kf` | `51800` | `3` | `33751.0` | `1.53×` | `3.85%` | `HIGH` | Identical-compute `i7-14700K` (`TPU`, `CB`, `eTeknix`) |
| `intel_i9_13900k` | `59000` | `3` | `37666.0` | `1.57×` | `2.72%` | `HIGH` | Exact SKU (`TPU`, `HLX`, `LanOC`) |
| `intel_i9_14900k` | `60500` | `3` | `38517.0` | `1.57×` | `3.67%` | `HIGH` | Exact SKU (`TPU`, `CB`, `eTeknix`) |
| `amd_ryzen_5_5500` | `18000` | `2` | `10429.5` | `1.73×` | `1.87%` | `HIGH` | Exact SKU (`CB` focal, `PurePC.pl`) |
| `amd_ryzen_5_5600` | `21500` | `3` | `11030.0` | `1.95×` | `1.58%` | `HIGH` | Exact SKU (`TPU` focal, `KitGuru` focal, `PurePC.pl`) |
| `amd_ryzen_5_5600x` | `22200` | `3` | `11247.0` | `1.97×` | `3.01%` | `HIGH` | Exact SKU (`TPU`, `KitGuru`, `CB`) |
| `amd_ryzen_7_5700x` | `26500` | `3` | `13583.0` | `1.95×` | `3.84%` | `HIGH` | Exact SKU (`TPU`, `KitGuru` focal, `CB` focal) |
| `amd_ryzen_7_5700x3d` | `30000` | `1` | `13089.0` | `2.29×` | `0.00%` | `MEDIUM` | **Single ungated editorial R23 source** (`PC Gamer` focal); X3D uplift |
| `amd_ryzen_7_5800x3d` | `32000` | `3` | `14221.0` | `2.25×` | `3.84%` | `HIGH` | Exact SKU (`TPU`, `KitGuru`, `TechSpot`); X3D uplift |
| `amd_ryzen_5_7500f` | `26000` | `3` | `14049.0` | `1.85×` | `6.41%` | `HIGH` | Exact SKU (`CB` focal, `Profesional Review`, `iXBT`) |
| `amd_ryzen_5_7600` | `27000` | `3` | `14344.0` | `1.88×` | `1.68%` | `HIGH` | Exact SKU (`TPU`, `TechSpot` focal, `CB`) |
| `amd_ryzen_5_7600x` | `28500` | `3` | `15204.0` | `1.87×` | `0.62%` | `HIGH` | Exact SKU (`TPU`, `KitGuru` focal, `TechSpot`) |
| `amd_ryzen_7_7700` | `33500` | `3` | `18710.0` | `1.79×` | `3.20%` | `HIGH` | Exact SKU (`TPU`, `TechSpot` focal, `CB`) |
| `amd_ryzen_7_7700x` | `35000` | `3` | `19901.0` | `1.76×` | `0.41%` | `HIGH` | Exact SKU (`TPU`, `KitGuru`, `TechSpot`) |
| `amd_ryzen_7_7800x3d` | `42000` | `3` | `18261.0` | `2.30×` | `4.79%` | `HIGH` | **Engine Anchor** (`TPU`, `KitGuru`, `CB`); X3D gaming uplift |
| `amd_ryzen_9_7900x3d` | `51000` | `3` | `27541.0` | `1.85×` | `2.15%` | `HIGH` | Exact SKU (`CB`, `Hardwareluxx` focal, `OC3D` focal) |
| `amd_ryzen_9_7950x3d` | `62000` | `3` | `35769.0` | `1.73×` | `2.02%` | `HIGH` | Exact SKU (`TPU`, `KitGuru`, `TechSpot`) |

---

## 4. Transparent Methodological Disclosures

1. **Single-Source Flag on `amd_ryzen_7_5700x3d`:** Most primary outlets had migrated to Cinebench 2024 before the 2024 Ryzen 7 5700X3D launch (or tested gaming-only). Only `1` ungated primary editorial publisher (`PC Gamer`, `13089` pts) provides Cinebench R23 Multi-Core, so its conflict status is tagged `SINGLE_SOURCE` with `MEDIUM` confidence.
2. **Intel F/KF Identical-Compute Siblings:** Major hardware review outlets predominantly test K/non-F press review samples (`i5-12600K`, `i5-13600K`, `i5-14600K`, `i7-12700K`, `i7-13700K`, `i7-14700K`, `i5-12400`, `i3-14100`), which have identical P/E core counts, clock speeds, L2/L3 cache, and TDP/power limits to their `F`/`KF` retail counterparts (differing solely in fused-off iGPU). Every such observation explicitly marks `"sku_match": "identical_compute_igpu_sibling"` in provenance metadata.
