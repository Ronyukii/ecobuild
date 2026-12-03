# EcoBuild — Independent Out-of-Sample Holdout Validation Report

**Date:** 3 December 2026  
**Dataset File:** [`backend/data/validation_holdout_dataset.json`](file:///D:/Projects/CSP600/ecobuild/backend/data/validation_holdout_dataset.json)  
**Sample Size:** `12` Independent Cases (`VAL-20`–`VAL-31`) across `Cyberpunk 2077`, `CS2`, and `Elden Ring` (`1080p`, `1440p`, `4K`)  
**Engine Version:** `2.1 (Decoupled Frame-Time Pipeline)` — **Zero** engine, coefficient, or calibration modifications were performed.

---

## 1. Methodology & Anti-Leakage Protocol

To evaluate EcoBuild's out-of-sample generalization without data leakage or post-hoc overfitting:

1. **Zero Parameter Tuning:** `real_engine.py`, model equations, `REFERENCE_GPU_SCORE`, `REFERENCE_CPU_SCORE`, and `calibration_dataset.json` (`VAL-01`–`VAL-19`) were kept completely frozen before and after holdout collection.
2. **Primary Published Reviewer Evidence:** Every observation (`VAL-20`–`VAL-31`) was extracted directly from primary TechPowerUp review benchmark pages and minimum/1% low FPS tables (`TPU Custom Scene`, native rasterization, RT off, verified test-setup hardware, OS, RAM, and drivers):
   - *NVIDIA GeForce RTX 4070 Super Founders Edition Review* (by W1zzard, Jan 16, 2024): `VAL-20`–`VAL-27` (`i9-14900K` + `RTX 4070 SUPER` & `RX 7800 XT`)
   - *Intel Core i5-14600K Review* (by W1zzard, Oct 17, 2023): `VAL-28`–`VAL-31` (`i5-14600K Stock -> i5_14600KF` & `Ryzen 7 7800X3D` + `RTX 4090`)
3. **Zero Synthetic Environment Imputation:** Unreported physical components (`mobo_id`, `cooler_id`, `case_id`, `ram_id`, `psu_id`, `storage_id`, `ambient_temp_c`) remain strictly `null` in accordance with `benchmark_schema.v2.json`. When evaluated with default evaluator assumptions (`220 W` cooler, `1.0` airflow coefficient, `30.0 °C` Malaysian ambient), results honestly reflect production heuristic behavior.
4. **Zero Cherry-Picking:** All `12` collected observations are retained verbatim, including `4` flagship `RTX 4090` (`450 W`) cases that expose a concrete model limitation in the analytical LETM thermal model.

---

## 2. Aggregate Out-of-Sample Results (`N = 12`)

| Metric | Average FPS (`N = 12`) | 1% Low FPS (`N = 12`) |
|---|---:|---:|
| **MAE** | `45.67 FPS` | `47.98 FPS` |
| **RMSE** | `57.34 FPS` | `61.58 FPS` |
| **MAPE** | `27.12%` | `36.66%` |
| **R²** | `0.5781` | `-0.3076` |

---

## 3. Stratified Diagnostic Breakdown (Key Engineering Findings)

Splitting the holdout cases by physical TDP class isolates **two clear, evidence-backed findings** for FYP evaluation and future work:

| Cohort | Cases | Avg FPS MAE | Avg FPS RMSE | Avg FPS MAPE | Avg FPS R² | 1% Low MAE | 1% Low RMSE | 1% Low MAPE | 1% Low R² |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Sub-450W Mainstream / Enthusiast (`RTX 4070 SUPER`, `RX 7800 XT`)** | `VAL-20`–`VAL-27` (`N=8`) | `29.96 FPS` | `40.64 FPS` | `19.82%` | `0.8528` | `22.14 FPS` | `26.40 FPS` | `19.94%` | `0.8263` |
| **450W Flagship GPU (`RTX 4090`)** | `VAL-28`–`VAL-31` (`N=4`) | `77.08 FPS` | `81.25 FPS` | `41.72%` | — | `99.68 FPS` | `102.79 FPS` | `70.10%` | — |

### Diagnostic Explanations

1. **LETM Single-Divisor GPU Thermal Artifact on 450W GPUs (`gpu_tdp / 280.0`):**  
   In `real_engine.py`, `calculate_lumped_thermals()` computes `gpu_junction_rise = (gpu_tdp / 280.0) * 32.0` assuming a fixed `280 W` GPU cooler capacity rather than scaling cooling capacity for high-wattage aftermarket 3-fan/vapor-chamber flagships. For the `450 W` `RTX 4090` at `30 °C` ambient + `1.0` airflow (`VAL-28`–`VAL-31`), `t_gpu` exceeds `86 °C` unconditionally (`GPU THROTTLING`), penalizing both predicted Average FPS (`~30%–53%` under-prediction) and 1% Low FPS (`~69%–71%` under-prediction). Meanwhile, `1080p` and `1440p` predictions for sub-450W cards (`RTX 4070 SUPER` `220 W`, `RX 7800 XT` `263 W`) achieve strong out-of-sample fidelity (`R² = 0.8528` Avg, `R² = 0.8263` 1% Low) even despite `i9-14900K` triggering `CPU THROTTLING` on the default `220 W` evaluator cooler (`253 W` CPU TDP).
2. **4K Resolution Scaling Over-Prediction (`VAL-22`, `VAL-27`):**  
   Across both `Cyberpunk 2077 4K` (`39.0` ref vs `49.0` pred) and `CS2 4K` (`129.3` ref vs `171.0` pred), EcoBuild's linear `4K` scaling over-predicts GPU frame rates relative to observed `3840x2160` Ultra rasterization results.
3. **Methodology Note — Uncapped vs. Stock `Elden Ring` (`VAL-30`, `VAL-31`):**  
   TechPowerUp's CPU review measures `Elden Ring` using an uncapped custom scene above the retail `60 FPS` frame lock, matching EcoBuild's `"Maximum Preset / Uncapped / DX12"` game profile definition.

---

## 4. Per-Case Verification Matrix (`VAL-20`–`VAL-31`, Default Evaluator Baseline: `220W Cooler / 1.0 Airflow / 30°C`)

| ID | Hardware Config | Game & Res | Ref Avg | Pred Avg | Diff (Pred-Ref) | Avg APE | Ref 1% Low | Pred 1% Low | 1% APE | Thermal Status | Primary Source |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `VAL-20` | `i9-14900K` + `RTX 4070 SUPER` | `Cyberpunk 2077 (1080p)` | `140.5` | `105.0` | `-35.5` | `25.27%` | `106.5` | `84.0` | `21.13%` | `CPU THROTTLING` | [TPU RTX 4070S p.14](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/14.html) |
| `VAL-21` | `i9-14900K` + `RTX 4070 SUPER` | `Cyberpunk 2077 (1440p)` | `86.4` | `84.0` | `-2.4` | `2.78%` | `73.9` | `67.0` | `9.34%` | `CPU THROTTLING` | [TPU RTX 4070S p.14](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/14.html) |
| `VAL-22` | `i9-14900K` + `RTX 4070 SUPER` | `Cyberpunk 2077 (4K)` | `39.0` | `49.0` | `+10.0` | `25.64%` | `33.3` | `32.0` | `3.90%` | `CPU THROTTLING` | [TPU RTX 4070S p.14](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/14.html) |
| `VAL-23` | `i9-14900K` + `RX 7800 XT` | `Cyberpunk 2077 (1080p)` | `132.2` | `91.0` | `-41.2` | `31.16%` | `111.4` | `73.0` | `34.47%` | `CPU THROTTLING` | [TPU RTX 4070S p.14](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/14.html) |
| `VAL-24` | `i9-14900K` + `RX 7800 XT` | `Cyberpunk 2077 (1440p)` | `86.2` | `72.0` | `-14.2` | `16.47%` | `75.0` | `58.0` | `22.67%` | `CPU THROTTLING` | [TPU RTX 4070S p.14](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/14.html) |
| `VAL-25` | `i9-14900K` + `RTX 4070 SUPER` | `CS2 (1080p)` | `387.5` | `297.0` | `-90.5` | `23.35%` | `250.0` | `208.0` | `16.80%` | `CPU THROTTLING` | [TPU RTX 4070S p.13](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/13.html) |
| `VAL-26` | `i9-14900K` + `RTX 4070 SUPER` | `CS2 (1440p)` | `262.2` | `258.0` | `-4.2` | `1.60%` | `168.6` | `181.0` | `7.35%` | `CPU THROTTLING` | [TPU RTX 4070S p.13](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/13.html) |
| `VAL-27` | `i9-14900K` + `RTX 4070 SUPER` | `CS2 (4K)` | `129.3` | `171.0` | `+41.7` | `32.25%` | `83.4` | `120.0` | `43.88%` | `CPU THROTTLING` | [TPU RTX 4070S p.13](https://www.techpowerup.com/review/nvidia-geforce-rtx-4070-super-founders-edition/13.html) |
| `VAL-28` | `i5-14600KF` + `RTX 4090` | `Cyberpunk 2077 (1080p)` | `167.3` | `96.0` | `-71.3` | `42.62%` | `134.8` | `40.0` | `70.33%` | `GPU THROTTLING` | [TPU i5-14600K p.18](https://www.techpowerup.com/review/intel-core-i5-14600k/18.html) |
| `VAL-29` | `Ryzen 7 7800X3D` + `RTX 4090` | `Cyberpunk 2077 (1080p)` | `215.4` | `101.0` | `-114.4` | `53.11%` | `146.9` | `46.0` | `68.69%` | `GPU THROTTLING` | [TPU i5-14600K p.18](https://www.techpowerup.com/review/intel-core-i5-14600k/18.html) |
| `VAL-30` | `i5-14600KF` + `RTX 4090` | `Elden Ring (1080p)` | `149.9` | `105.0` | `-44.9` | `29.95%` | `130.9` | `39.0` | `70.21%` | `GPU THROTTLING` | [TPU i5-14600K p.18](https://www.techpowerup.com/review/intel-core-i5-14600k/18.html) |
| `VAL-31` | `Ryzen 7 7800X3D` + `RTX 4090` | `Elden Ring (1080p)` | `188.8` | `111.0` | `-77.8` | `41.21%` | `156.0` | `45.0` | `71.15%` | `GPU THROTTLING` | [TPU i5-14600K p.18](https://www.techpowerup.com/review/intel-core-i5-14600k/18.html) |
