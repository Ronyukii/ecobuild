# EcoBuild — Stage 2B: Benchmark Score Reconciliation & Calibration-Impact Analysis

**Date:** 3 December 2026  
**Project:** EcoBuild: A Web-Based PC Builder with Performance and Thermal Prediction  
**Stage:** Stage 2B (Read-Only Analysis & Decision Preparation — Zero Code, Fixture, or DB Mutations)  
**Inputs Audited:** `backend/data/benchmark_score_provenance.v1.json` (`52` canonical records, `36` observations `OBS-01`–`OBS-36`), `backend/data/gpu_models.json`, `backend/data/cpu_models.json`, `backend/data/gpus.json`, `backend/data/calibration_dataset.json`, `backend/app/real_engine.py`, `backend/app/evaluate_accuracy.py`, `backend/app/score_provenance.py`.

---

## 1. Executive Summary & Recommended Decisions

Stage 2B evaluates whether each of EcoBuild's six Stage 2A `PROVISIONAL` pilot GPUs (and the `amd_ryzen_7_7800x3d` CPU engine anchor) retains a defensible `base_score`, requires revision in Stage 2C, or needs additional evidence first, and quantifies the counterfactual impact on EcoBuild's heuristic FPS engine (`calculate_heuristic_performance()`) and in-sample calibration dataset (`VAL-01`–`VAL-19`).

| Canonical ID | Current `base_score` | Stage 2A Conf. / Status | Eligible Median (`n`) | Clean Stock/Ref Median (`n`) | Delta vs. Current (`Eligible` / `Stock`) | Stage 2B Recommended Action (`S2B-D1`–`D6`) |
|---|---:|---|---:|---:|---|---|
| **`nv_rtx_4070`** | `18000` *(anchor)* | `MEDIUM` / `PROVISIONAL` | `17965.0` (`2`) | `17866` (`3`) | `-0.19%` / `-0.74%` | **Retain `18000`** (`PROVISIONAL`). Difference is noise (`<= 0.74%`); `18000` is `REFERENCE_GPU_SCORE`. |
| **`nv_rtx_4060`** | `10500` | `MEDIUM` / `PROVISIONAL` | `10741` (`1`) | `10661.5` (`2`) / `10582` (`3` w/ VBIOS) | `+2.30%` / `+1.54%` / `+0.78%` | **Retain `10500`** (`PROVISIONAL`). Only `n=1` eligible; no FE card; VBIOS ambiguity; shifting worsens 1% Low calibration. |
| **`nv_rtx_4080_super`** | `29000` | `HIGH` / `PROVISIONAL` | `28605` (`3`) | `28680.0` (`4`) | `-1.36%` / `-1.10%` | **Retain `29000`** *(or consider `VERIFIED_BASELINE` only if policy allows small tolerance)*. Small delta (`1.36%`); lowering to `28605` inverts below unaudited `nv_rtx_5070_ti` (`28800`). |
| **`nv_rtx_5080`** | `36000` | `MEDIUM` / `PROVISIONAL` | **`32222.5`** (`2`) | `31987` (`3` incl. CB) | **`-10.49%`** / **`-11.15%`** | **Propose Revision to `32223`** *(3-pub option: `31987`)*. Resolves false tie with `nv_rtx_4090` (`36000`), eliminates `6` false CPU-bottleneck triggers, zero `VAL-01`–`19` impact. |
| **`amd_rx_7800_xt`** | `19000` | `HIGH` / `PROVISIONAL` | `19111` (`3`) | `19022.5` (`4`) | `+0.58%` / `+0.12%` | **Retain `19000`** *(candidate for `VERIFIED_BASELINE` if small rounding policy approved)*. Bounded tightly within `2.33%` spread (`+0.12%` to `+0.58%`). |
| **`intel_arc_b580`** | `13600` | `MEDIUM` / `PROVISIONAL` | *(None, `0`)* | `14753.0` (`2` LE cond.) / `14819` (`3` w/ CB) | **`+8.48%`** / **`+8.96%`** | **Require 1–2 `ELIGIBLE_CANDIDATE` runs OR conditional-policy exception to `14753`**. Legacy `13600` understates LE runs by `+8.48%–8.96%`, but `0` runs pass full metadata completeness. |
| **`amd_ryzen_7_7800x3d`** | `42000` *(CPU anchor)* | `NULL` / `ENGINE_ANCHOR_UNDOCUMENTED` | `—` | `—` | Unresolved | **Retain `42000` & `ENGINE_ANCHOR_UNDOCUMENTED`**. Used directly in `7/19` calibration cases; requires gaming-specific CPU evidence, not PassMark/Cinebench. |

### Key Analytical Takeaways
1. **No In-Sample Calibration Degradation for Primary Targets:** Neither `nv_rtx_5080` nor `intel_arc_b580` appears in `backend/data/calibration_dataset.json` (`VAL-01`–`VAL-19`). Reconciling `nv_rtx_5080` (`36000 -> 32223`) and optionally `intel_arc_b580` (`13600 -> 14753`) leaves all `VAL-01`–`VAL-19` Avg/1% Low metrics untouched (`MAE 30.32 / 33.84 FPS`, `RMSE 50.40 / 59.62 FPS`, `MAPE 11.56% / 17.54%`, `R² 0.9053 / 0.6703`).
2. **Reconciling `nv_rtx_5080` Fixes Artificial Bottleneck False-Positives:** Because `36000` overstates RTX 5080 Time Spy Graphics by `~11.7%` over its `32222.5` FE median, the inflated GPU throughput triggers `6` false-positive CPU-bottleneck warnings even on top-end CPUs (`amd_ryzen_7_7800x3d`, `intel_i7_14700kf`, `amd_ryzen_9_7950x3d`). Updating `nv_rtx_5080` to `32223` clears all `6` false flags and restores correct hierarchy below `nv_rtx_4090` (`36000`).
3. **Micro-Adjustments Under ~2% Are Counterproductive Without Cross-Catalog Audits:** Adjusting `nv_rtx_4080_super` by `-1.36%` (`29000 -> 28605`) in isolation inverts its ranking below the unaudited `nv_rtx_5070_ti` (`28800`), while nudging `nv_rtx_4060` (`10500 -> 10662`, `+1.54%`) slightly degrades in-sample 1% Low FPS (`MAPE 17.54% -> 17.86%`) across its `7` calibration cases.

---

## 2. Methodology & Reconciliation Criteria

- **Target Construct:** 3DMark Time Spy Graphics Score (`2560×1440`, DirectX 12, `points`). Overall Time Spy, Extreme, Steel Nomad, and game FPS are excluded from score calculations.
- **Definitions:**
  $$\text{spread\_percent} = \frac{\max - \min}{\min} \times 100, \qquad \text{deviation\_pct} = \frac{\text{median} - \text{current\_base\_score}}{\text{current\_base\_score}} \times 100$$
- **Evidence Sufficiency & Stability Thresholds Used in Stage 2B:**
  1. **Material Deviation Threshold (`> 2.5%`):** Reviewer hardware/driver/Windows variance across clean Time Spy Graphics runs is typically `1%–3%` (`1.08%–2.33%` observed on `nv_rtx_4070`, `nv_rtx_4080_super`, `amd_rx_7800_xt`). Adjustments `<= ~2%` provide negligible signal while risking churn against unaudited catalog peers.
  2. **Qualification Gate (`>= 2` Independent `ELIGIBLE_CANDIDATE` Sources):** Required before a score adjustment can be recommended as high-confidence evidence (`VERIFIED_BASELINE` in `score_provenance.py:382–446` additionally requires `active_source_record_id` pointing to a `HIGH`-confidence observation + explicit `reconciliation_rule` if `observed_value != current_base_score`).
  3. **Catalog Neighbor Guard:** An isolated adjustment on 1 pilot GPU must not invert its relative ordering against an adjacent `LEGACY_UNVERIFIED` GPU without evidence on that neighbor.
- **Offline Counterfactual Matrix (`B2.2`):** Tested across `calibration_dataset.json` (`19` in-sample cases via temporary fixture directories passed to `evaluate_dataset(..., offline=True)`) and a balanced **`432`-configuration evaluation matrix** (`6` pilot GPUs × `6` CPUs [`intel_i3_12100f`, `intel_i5_12400f`, `amd_ryzen_5_7600`, `amd_ryzen_7_7800x3d`, `intel_i7_14700kf`, `amd_ryzen_9_7950x3d`] × `4` games × `3` resolutions at `cooler_max_tdp=250`, `case_airflow_coef=1.0`, `ambient_temp=30.0`, `ram_channels=2`).

---

## 3. B2.1 — Individual Six-GPU Reconciliation Analyses

### 3.1 NVIDIA GeForce RTX 4070 (`nv_rtx_4070`)
- **Current State:** `base_score = 18000` (`is_engine_anchor = true`, `engine_anchor_ref = "real_engine.REFERENCE_GPU_SCORE"`, `PROVISIONAL`, confidence `MEDIUM`, `active_source_record_id = null`).
- **Ingested Observations (`8` total):**
  - `ELIGIBLE_CANDIDATE` (`2`): `OBS-31` KitGuru FE `18064`, `OBS-15` LanOC 2023 launch FE `17866` *(D3 primary)*.
  - `CONDITIONALLY_ELIGIBLE` (`3`): `OBS-32` PurePC FE `17716` (omits driver & RAM cap), `OBS-01` ComputerBase `17557` (FE-linked `88185`, HVCI ON), `OBS-33` Notebookcheck KFA2 EX Gamer `17827` (segregated `+60 MHz` / `215W` factory-OC).
  - `OBSERVATION_ONLY` (`3`): `OBS-10` LanOC 2025 FE rerun `17752`, `OBS-16` Zotac Amp Airo `18147`, `OBS-17` MSI Ventus 3X `17857`.
- **Reconciliation Metrics:**
  - `ELIGIBLE_CANDIDATE` (`n=2`: `17866, 18064`): Median **`17965.0`** (`Mean 17965`, `Spread 1.11%`) -> **`-35.0` pts (`-0.19%` vs `18000`)**.
  - Confirmed FE Stock (`n=3`: `17716, 17866, 18064`): Median **`17866`** (`Mean 17882`, `Spread 1.96%`) -> **`-134` pts (`-0.74%`)**.
  - Stock FE + CB (`n=4`: `17557–18064`): Median `17791.0` (`Spread 2.89%`) -> `-209.0` pts (`-1.16%`).
  - All `8` ingested (`17557–18147`): Median `17842.0` (`Spread 3.36%`) -> `-158.0` pts (`-0.88%`).
- **Neighbor Ranking:** Between `#11 amd_rx_7800_xt (19000)` and `#13 amd_rx_7700_xt (17000)`. No ties or inversions.
- **Limitation & Calibration Role:** `18000` is the literal GPU reference denominator (`REFERENCE_GPU_SCORE`) in `real_engine.py`, backing `VAL-05`, `VAL-06`, `VAL-07`, `VAL-13`, `VAL-14`, `VAL-16`, `VAL-19` (`7/19` calibration cases). Observations reflect the launch 12GB GDDR6X specification.
- **Recommended Decision (`S2B-D1`):** **Retain `18000`.** Keep `PROVISIONAL` in Stage 2C *(or confirm explicitly that anchor `18000` remains frozen as normalized reference even if later promoted under a representative FE rule)*.

---

### 3.2 NVIDIA GeForce RTX 4060 (`nv_rtx_4060`)
- **Current State:** `base_score = 10500` (`PROVISIONAL`, confidence `MEDIUM`, `active_source_record_id = null`).
- **Ingested Observations (`8` total):**
  - `ELIGIBLE_CANDIDATE` (`1`): `OBS-18` PC Perspective ASUS DUAL verified stock (`2460 MHz`, 3-run avg) **`10741`**.
  - `CONDITIONALLY_ELIGIBLE` (`4`): `OBS-19` PurePC MSI Ventus `10582` (MSRP non-OC spec `2460 MHz`, lacks driver/RAM cap/GPU-Z VBIOS check), `OBS-21` KitGuru MSI Ventus `10448` (`2460` active vs `2490` VBIOS Default Clock), `OBS-02` ComputerBase `10596` (mixed `2490` MSI + `2460` PNY review `84658`, HVCI ON), `OBS-11` LanOC 2025 Zotac OC `10565` (segregated `+30 MHz` OC).
  - `OBSERVATION_ONLY` (`3`): `OBS-14` LanOC 2023 Asus Dual `10682`, `OBS-20` PurePC 2024 retest `10604`, `OBS-27` LanOC 2023 Zotac OC `10558`.
- **Reconciliation Metrics:**
  - `ELIGIBLE_CANDIDATE` (`n=1`): **`10741`** (`Spread 0.0%`) -> **`+241` pts (`+2.30%`)**.
  - Confirmed Stock-Spec (`n=2`: `10582, 10741`): Median **`10661.5`** (`Spread 1.50%`) -> **`+161.5` pts (`+1.54%`)**.
  - Stock + KitGuru VBIOS Caveat (`n=3`: `10448, 10582, 10741`): Median **`10582`** (`Mean 10590.33`, `Spread 2.80%`) -> **`+82` pts (`+0.78%`)**.
  - Incl. CB / All `8`: Median `10589.0` (`Spread 2.80%`) -> `+89.0` pts (`+0.85%`).
- **Neighbor Ranking:** `#20 amd_rx_7600 (10800) > #21 nv_rtx_4060 (10500) > #22 nv_rtx_3060_12gb (8700)`. Unchanged under all candidate values (`10582`–`10741`).
- **Limitation & Calibration Role:** No Founders Edition reference SKU exists; only `n=1` source meets `ELIGIBLE_CANDIDATE`; MSI press samples carry `2460`/`2490 MHz` VBIOS ambiguity; `nv_rtx_4060` (`rtx_4060_twin`) underpins `7/19` calibration cases (`VAL-01, 02, 10, 11, 15, 17, 18`), and retail `rtx_4060_eagle` still carries `10600` in `gpus.json`.
- **Recommended Decision (`S2B-D2`):** **Retain `10500`** and remain `PROVISIONAL` (`+0.78%` to `+1.54%` multi-source offset does not justify changing a heavily calibrated anchor with `n=1` eligible source; obtain 1 more clean verified `2460 MHz` stock-AIB `ELIGIBLE_CANDIDATE` run if promotion is desired).

---

### 3.3 NVIDIA GeForce RTX 4080 SUPER (`nv_rtx_4080_super`)
- **Current State:** `base_score = 29000` (`PROVISIONAL`, confidence `HIGH`, `active_source_record_id = null`).
- **Ingested Observations (`6` total):**
  - `ELIGIBLE_CANDIDATE` (`3`): `OBS-28` KitGuru FE `28755`, `OBS-30` Notebookcheck Zotac Trinity Black FE-clock-matched `28605`, `OBS-25` LanOC 2024 launch FE `28448` *(D3 primary)*.
  - `CONDITIONALLY_ELIGIBLE` (`2`): `OBS-29` PurePC FE `29000` (omits driver & RAM cap), `OBS-03` ComputerBase `27920` (mixed FE/TUF-OC `86810`, HVCI ON).
  - `OBSERVATION_ONLY` (`1`): `OBS-08` LanOC 2025 FE rerun `28525`.
- **Reconciliation Metrics:**
  - `ELIGIBLE_CANDIDATE` (`n=3`: `28448, 28605, 28755`): Median **`28605`** (`Mean 28602.67`, `Spread 1.08%`) -> **`-395` pts (`-1.36%`)**.
  - Confirmed Stock/FE (`n=4`: `28448–29000`): Median **`28680.0`** (`Mean 28702`, `Spread 1.94%`) -> **`-320.0` pts (`-1.10%`)**.
  - Stock/FE + CB (`n=5`): Median `28605` (`Spread 3.87%`) -> `-395` pts (`-1.36%`).
  - All `6` ingested: Median `28565.0` (`Spread 3.87%`) -> `-435.0` pts (`-1.50%`).
- **Neighbor Ranking Risk (`CRITICAL FINDING`):**
  - Current catalog: `#4 amd_rx_7900_xtx (29000)` = `#5 nv_rtx_4080_super (29000)` > `#6 nv_rtx_5070_ti (28800)`.
  - If revised to `28605` (`-1.36%`) without auditing `#4` and `#6`, `nv_rtx_4080_super` drops to **`#6` behind unaudited `nv_rtx_5070_ti (28800)`**.
  - Also underpins `VAL-08` & `VAL-09` (`2/19` calibration cases): `28605` slightly worsens `VAL-08` (`117 -> 115` vs ref `132`) while barely shifting `VAL-09` (`76 -> 75` vs ref `68`).
- **Recommended Decision (`S2B-D3`):** **Retain `29000`** for now (avoid `1.36%` churn and unaudited `5070 Ti` ranking inversion; `OBS-29` also shows exact `29000` on Win10 `22H2`). Candidate for `VERIFIED_BASELINE` only if the `score_provenance.py` reconciliation policy explicitly tolerates `<= 2%` rounding (`active_source_record_id = OBS-28` / `28755` or `OBS-30` / `28605`) OR after auditing `nv_rtx_5070_ti` and `amd_rx_7900_xtx`.

---

### 3.4 NVIDIA GeForce RTX 5080 (`nv_rtx_5080`)
- **Current State:** `base_score = 36000` (`PROVISIONAL`, confidence `MEDIUM`, conflict `CONSISTENT`, `active_source_record_id = null`).
- **Ingested Observations (`4` total):**
  - `ELIGIBLE_CANDIDATE` (`2`): `OBS-07` LanOC FE `32642` (`572.02`, `9800X3D`), `OBS-24` Notebookcheck FE `31803` (`572.12`, `14900K`).
  - `CONDITIONALLY_ELIGIBLE` (`1`): `OBS-04` ComputerBase `31987` (`88185`, FE-linked `91176`, HVCI ON).
  - `OBSERVATION_ONLY` (`1`): `OBS-13` LanOC MSI Vanguard SOC `33379` (factory-OC AIB, same pub).
- **Reconciliation Metrics:**
  - `ELIGIBLE_CANDIDATE` (`n=2`: `31803, 32642`): Median **`32222.5`** (`Mean 32222.5`, `Spread 2.64%`) -> **`-3777.5` pts (`-10.49%` below `36000`)**.
  - FE + CB (`n=3`: `31803, 31987, 32642`): Median **`31987`** (`Mean 32144`, `Spread 2.64%`) -> **`-4013` pts (`-11.15%`)**.
  - All `4` ingested (even incl. OC `33379`): Median `32314.5` (`Spread 4.96%`) -> `-3685.5` pts (`-10.24%`).
- **Neighbor Ranking Fix:** Currently `#2 nv_rtx_4090 (36000)` and `#3 nv_rtx_5080 (36000)` are **tied** (`36000`), and `nv_rtx_5080` sits `+24.1%` above `#4/#5 amd_rx_7900_xtx / nv_rtx_4080_super (29000)`. Setting `nv_rtx_5080 = 32223` (or `31987`) cleanly resolves the tie below `nv_rtx_4090` (`36000`) while staying comfortably `#3`, `+11.1%` above `29000`.
- **Retail Fallback Note (`gpus.json`):** Linked retail SKUs currently hold `36000` (`rtx_5080_gaming_oc`) and `35800` (`rtx_5080_ventus`), which are ignored at runtime when canonical `gpu_models` is active (`score_source == "canonical"`) but should stay synchronized if canonical changes.
- **Recommended Decision (`S2B-D4`):** **Propose revising `nv_rtx_5080` to `32223`** (rounded `ELIGIBLE_CANDIDATE` FE median `32222.5`; sensitivity option `31987` yields near-identical engine behavior). **Clear majority evidence (`-10.49%` across consistent FE runs, zero `VAL-01`–`19` regression, fixes `6` false CPU bottleneck triggers).** *(Optional Stage 2B/2C hardening: add 1 more `ELIGIBLE_CANDIDATE` RTX 5080 FE review such as KitGuru/TechPowerUp if `VERIFIED_BASELINE` with `n>=3` eligible is desired.)*

---

### 3.5 AMD Radeon RX 7800 XT (`amd_rx_7800_xt`)
- **Current State:** `base_score = 19000` (`PROVISIONAL`, confidence `HIGH`, `active_source_record_id = null`).
- **Ingested Observations (`6` total):**
  - `ELIGIBLE_CANDIDATE` (`3`): `OBS-26` LanOC 2023 MBA `18928` *(D3 primary)*, `OBS-34` KitGuru MBA `19111`, `OBS-36` Notebookcheck MBA `19369`.
  - `CONDITIONALLY_ELIGIBLE` (`2`): `OBS-35` PurePC MBA `18934` (omits driver/RAM cap), `OBS-05` ComputerBase `19079` (`88185`, MBA-linked, HVCI ON).
  - `OBSERVATION_ONLY` (`1`): `OBS-09` LanOC 2025 MBA rerun `19558` (`+630` pt driver/platform gain).
- **Reconciliation Metrics:**
  - `ELIGIBLE_CANDIDATE` (`n=3`: `18928, 19111, 19369`): Median **`19111`** (`Mean 19136`, `Spread 2.33%`) -> **`+111` pts (`+0.58%`)**.
  - Confirmed MBA (`n=4`: `18928–19369`): Median **`19022.5`** (`Mean 19085.5`, `Spread 2.33%`) -> **`+22.5` pts (`+0.12%`)**.
  - MBA + CB (`n=5`): Median `19079` (`Spread 2.33%`) -> `+79` pts (`+0.42%`).
  - All `6` ingested: Median `19095.0` (`Spread 3.33%`) -> `+95.0` pts (`+0.50%`).
- **Neighbor Ranking:** `#10 nv_rtx_4070_super (21000) > #11 amd_rx_7800_xt (19000) > #12 nv_rtx_4070 (18000)`. Unchanged.
- **Recommended Decision (`S2B-D6`):** **Retain `19000`.** Legacy `19000` sits squarely inside the confirmed MBA interval (`18928–19369`, only `+0.12%` from the 4-publisher confirmed MBA median and `+0.58%` from `19111`), with zero calibration entries affected. Strongest candidate alongside `nv_rtx_4080_super` for future `VERIFIED_BASELINE` promotion if a multi-source representative-rounding policy is ratified (`OBS-34`: `19111` within `0.58%`).

---

### 3.6 Intel Arc B580 (`intel_arc_b580`)
- **Current State:** `base_score = 13600` (`PROVISIONAL`, confidence `MEDIUM`, conflict `CONSISTENT`, `active_source_record_id = null`).
- **Ingested Observations (`4` total — `0` `ELIGIBLE_CANDIDATE`):**
  - `CONDITIONALLY_ELIGIBLE` (`4`): `OBS-22` Notebookcheck Intel LE `14662` (omits OS; `2400 MHz` box typo vs `2670 MHz` table), `OBS-23` PurePC Intel LE `14844` (omits driver & RAM cap; HVCI ON), `OBS-06` ComputerBase `14819` (`88185`, LE-linked, omits driver/SKU/CPU confirm; HVCI ON), `OBS-12` FunkyKit ASRock Steel Legend `14801` (segregated `2800 MHz` factory-OC; page chart plots Overall `15601` while screenshot shows Graphics `14801`).
- **Reconciliation Metrics:**
  - `ELIGIBLE_CANDIDATE` (`n=0`): None.
  - Confirmed Stock LE (`n=2`: `14662, 14844`): Median **`14753.0`** (`Mean 14753`, `Spread 1.24%`) -> **`+1153.0` pts (`+8.48%` above `13600`)**.
  - LE + CB (`n=3`: `14662, 14819, 14844`): Median **`14819`** (`Mean 14775`, `Spread 1.24%`) -> **`+1219` pts (`+8.96%`)**.
  - All `4` conditional (incl. OC `14801`): Median **`14810.0`** (`Spread 1.24%`) -> `+1210.0` pts (`+8.90%`).
- **Neighbor Ranking:** `#13 amd_rx_7700_xt (17000) > #14 intel_arc_b580 (13600 -> 14753) > #15 amd_rx_6700_xt (12500)`. No rank swap or inversion.
- **Evidence Governance Tension:** Across 4 independent publishers (`Notebookcheck`, `PurePC`, `ComputerBase`, `FunkyKit`), Arc B580 scores cluster tightly within `1.24%` (`14662–14844`) — demonstrating clearly that legacy `13600` understates Arc B580 Time Spy Graphics by `~8.5%–9.0%`. However, **`0` runs satisfy full `ELIGIBLE_CANDIDATE` mandatory metadata**, so B580 cannot move to `VERIFIED_BASELINE` yet under current policy.
- **Recommended Decision (`S2B-D5` — Present Explicit Two-Option Choice to User):**
  - **Option A (Strict Gate — Recommended):** Keep `intel_arc_b580 = 13600` (`PROVISIONAL`) until `1–2` fully documented stock-LE `ELIGIBLE_CANDIDATE` Time Spy Graphics reviews are gathered in Stage 2C/B3-F, then revise `base_score`.
  - **Option B (Pragmatic Conditional Update):** Revise `13600 -> 14753` (confirmed LE conditional median `OBS-22, 23`) while retaining `score_status = "PROVISIONAL"` (`active_source_record_id = null`) and keeping metadata gaps documented, because `4` independent publishers agree within `1.24%` and `0` calibration entries break.

---

## 4. B2.2 — Offline Calibration & Prediction Impact Analysis

### 4.1 Tested Counterfactual Scenarios
- **`S0` Baseline:** `nv_rtx_4070=18000`, `nv_rtx_4060=10500`, `nv_rtx_4080_super=29000`, `nv_rtx_5080=36000`, `amd_rx_7800_xt=19000`, `intel_arc_b580=13600`.
- **`S_A` Recommended (`5080` only):** `nv_rtx_5080=32223` (`S_A2` sensitivity: `31987`). All others unchanged.
- **`S_B` Major Discrepancies:** `nv_rtx_5080=32223`, `intel_arc_b580=14753` (`S_B2` sensitivity: `31987` / `14819`).
- **`S_C` Full 6-GPU Median Alignment Counterfactual:** `nv_rtx_4070=17965`, `nv_rtx_4060=10662`, `nv_rtx_4080_super=28605`, `nv_rtx_5080=32223`, `amd_rx_7800_xt=19111`, `intel_arc_b580=14753`.

### 4.2 In-Sample Calibration Dataset Impact (`VAL-01`–`VAL-19`)
> *Note: Metrics below measure fit on the existing `19` **in-sample calibration configurations** (`12` external + `7` internal anchors); independent holdout validation (`validation_holdout_dataset.json`) remains empty (`0` cases).*

| Scenario | Avg FPS MAE / RMSE | Avg FPS MAPE / `R²` | 1% Low MAE / RMSE | 1% Low MAPE / `R²` | Changed Records out of `19` |
|---|---:|---:|---:|---:|---:|
| **`S0` Baseline** | `30.32` / `50.40` | `11.56%` / `0.9053` | `33.84` / `59.62` | `17.54%` / `0.6703` | `—` |
| **`S_A` (`5080=32223`) / `S_A2` (`31987`)** | `30.32` / `50.40` | `11.56%` / `0.9053` | `33.84` / `59.62` | `17.54%` / `0.6703` | **`0`** *(identical)* |
| **`S_B` (`5080=32223, B580=14753`) / `S_B2`** | `30.32` / `50.40` | `11.56%` / `0.9053` | `33.84` / `59.62` | `17.54%` / `0.6703` | **`0`** *(identical)* |
| **`S_C` (All `6` Medians)** | `30.37` / `50.43` | `11.53%` / `0.9052` | `34.21` / `60.01` | `17.86%` / `0.6660` | **`9`** *(avg changed on `4`, 1% Low changed on `7`)* |

In `S_C`, shifting `nv_rtx_4060` (`+162`) and `nv_rtx_4080_super` (`-395`) caused small regressions on `VAL-08` (`117 -> 115` Avg / `93 -> 92` Low vs ref `132 / 105`), `VAL-09` (`76 -> 75` Avg), `VAL-10` (`116 -> 114` Low vs ref `240`), `VAL-11` (`66 -> 65` Low vs ref `175`), `VAL-15` (`86 -> 84` Low vs ref `155`), and `VAL-17` (`67 -> 65` Low vs ref `76`), improving only `VAL-01` (`71 -> 72` Avg) and `VAL-14` (`273 -> 274` Low).

### 4.3 Full `432`-Case CPU × GPU × Game × Resolution Matrix Impact

| Scenario | Thermal Diff (`cpu_temp_c` / `gpu_temp_c`) | Changed Avg FPS Cases (`n / 432`) | Avg FPS Delta Range | 1% Low FPS Delta Range | Bottleneck Flips (`bottleneck_detected`) | Dominant Stage Shifts (`CPU <-> GPU`) |
|---|---:|---:|---|---|---:|---:|
| **`S_A` (`5080=32223`)** | `0.0 °C` | `13` (`13/72` on RTX 5080) | `-26` to `0` FPS (`-10.77%` to `0.0%`) | `-17` to `+29` FPS (`-10.0%` to `+28.57%`) | **`6`** (`True -> False` on `5080`) | **`4`** (`CPU -> GPU` on `5080`) |
| **`S_A2` (`5080=31987`)** | `0.0 °C` | `13` (`13/72` on RTX 5080) | `-28` to `0` FPS (`-11.25%` to `0.0%`) | `-18` to `+31` FPS (`-11.54%` to `+28.57%`) | **`7`** (`True -> False` on `5080`) | **`5`** (`CPU -> GPU` on `5080`) |
| **`S_B` (`5080=32223, B580=14753`)** | `0.0 °C` | `62` (`13` on `5080`, `49` on `B580`) | `5080`: `-26..0`; `B580`: `0..+26` (`+10.53%`) | `5080`: `-17..+29`; `B580`: `-30..+19` | **`7`** (`6` on `5080`, `1` `False->True` on `B580`) | **`6`** (`4` on `5080`, `2` `GPU->CPU` on `B580`) |
| **`S_C` (All `6` Medians)** | `0.0 °C` | `160` across all `6` GPUs | `4070`: `-1..0`; `4060`: `0..+5`; `4080S`: `-5..0`; `7800XT`: `0..+2` | Up to `±4%` on non-5080/B580 GPUs | **`8`** (`S_B` + `1` `False->True` on `4060`) | **`9`** (`S_B` + `2` on `4080S` + `1` on `7800XT`) |

#### Concrete End-User Impact Examples (`S0 -> S_A` on RTX 5080, `S0 -> S_B` on Arc B580)
- **Why `nv_rtx_5080` Avg FPS changes in only `13/72` cases while 1% Low changes broadly:** At `1080p` and in esports titles (`CS2`, `Valorant`), most CPU pairings (`i3-12100F` through `7800X3D`) already CPU-limit `t_frame = max(t_cpu, t_gpu) + t_sync`, keeping Avg FPS pinned (`373 -> 373` FPS in Valorant 4K on `7800X3D`). Meanwhile, lowering `gpu_score` from `36000` -> `32223` reduces `bottleneck_severity_pct` and **clears `6` false `bottleneck_detected = True` flags**, removing unfair `bottleneck_stutter_penalty` deductions:
  - `amd_ryzen_7_7800x3d + nv_rtx_5080` (`Cyberpunk 2077 1440p`): Avg FPS stays **`112 -> 112`**, 1% Low improves **`67 -> 78`**, **`bottleneck_detected` flips `True -> False`** (`severity 18.8% -> 0.0%`).
  - `amd_ryzen_7_7800x3d + nv_rtx_5080` (`Cyberpunk 2077 4K`): GPU-limited Avg FPS drops **`89 -> 80` (`-10.1%`)**, 1% Low **`71 -> 64`**.
  - `amd_ryzen_9_7950x3d + nv_rtx_5080` (`Cyberpunk 2077 1440p`): GPU-limited Avg FPS drops **`136 -> 123` (`-9.56%`)**, 1% Low **`109 -> 99`**.
  - `amd_ryzen_7_7800x3d + nv_rtx_5080` (`CS2 4K`) & `intel_i7_14700kf` (`Valorant 4K`, `Elden Ring 1440p`) & `amd_ryzen_9_7950x3d` (`Elden Ring 1080p`) & `amd_ryzen_5_7600` (`Elden Ring 4K`): all flip `bottleneck_detected: True -> False`.
- **Intel Arc B580 (`13600 -> 14753`, `S_B`):** Raises GPU-limited FPS across `49/72` cases by `+5.76%` to `+10.53%` (e.g., `7800X3D + B580` in `Cyberpunk 2077 1080p` rises `88 -> 94`, `1440p` rises `68 -> 74`, `CS2 1080p` rises `259 -> 275`), while triggering `1` realistic budget-CPU warning (`i3-12100F + Cyberpunk 1440p`: `bottleneck_detected False -> True`, `severity 18.6%`).
- **Thermal Model Invariance:** Verified `0.0 °C` change across all `432` cases in every scenario because the thermal engine depends strictly on `cpu_tdp`, `gpu_tdp`, `cooler_max_tdp`, `case_airflow_coef`, and `ambient_temp`, not `base_score`.

---

## 5. B2.3 — CPU Engine Anchor Assessment (`amd_ryzen_7_7800x3d = 42000`)

- **Engine & Calibration Entanglement:** `REFERENCE_CPU_SCORE = 42000` scales `t_cpu_ms` globally inside `real_engine.py` and anchors `7/19` calibration cases (`VAL-05, 06, 07, 13, 14, 16, 19`). All `29` canonical CPUs currently have `0` ingested provenance observations (`1` `ENGINE_ANCHOR_UNDOCUMENTED`, `28` `LEGACY_UNVERIFIED`).
- **Sensitivity Quantified:** Varying `42000` by `±10%` (`37800` / `46200`) leaves GPU-bound `Cyberpunk 2077 1080p` on `nv_rtx_4070` untouched (`111 FPS`), while shifting CPU-bound `Valorant 1080p` by `-6.2% / +5.8%` (`422 / 450 / 476 FPS`) and `CS2 1080p` by `-6.9% / +6.5%` (`271 / 291 / 310 FPS`) and `nv_rtx_5080` `Cyberpunk 2077 1080p` by `-7.1% / +7.1%` (`104 / 112 / 120 FPS`).
- **Why Productivity Benchmarks Cannot Validate It:** Multi-core synthetic scores (PassMark CPU Mark, Cinebench R23/2024 nT) systematically under-rank 3D V-Cache gaming processors like `amd_ryzen_7_7800x3d` relative to higher-core Intel/AMD productivity SKUs (note in `cpu_models.json`, `7800X3D` is already ranked below `i7-13700KF` `45800` and `i7-14700KF` `51800` despite trading blows or leading in CPU-bound gaming). Promoting `42000` using productivity ratios would invert EcoBuild's CPU gaming hierarchy.
- **Stage 2B Recommendation (`S2B-D7`):** **Preserve `amd_ryzen_7_7800x3d = 42000` as `ENGINE_ANCHOR_UNDOCUMENTED`.** Define a dedicated CPU gaming benchmark construct first (e.g., documented 3DMark Time Spy CPU Score / 1080p CPU-limited multi-game geomean under verified memory/HVCI configs) in a later CPU-focused phase.

---

## 6. Unresolved Issues & Limitations

1. **Empty Holdout Validation Dataset:** `backend/data/validation_holdout_dataset.json` contains `[]` (`0` cases). All calibration impact figures are strictly **in-sample** checks on `VAL-01`–`VAL-19`, not independent out-of-sample generalization tests.
2. **Remaining Catalog Unaudited (`45/52` Models):** `17/23` GPUs (including `nv_rtx_5080` neighbor `nv_rtx_4090 = 36000` and `nv_rtx_4080_super` neighbors `amd_rx_7900_xtx = 29000` and `nv_rtx_5070_ti = 28800`) and all `29/29` CPUs have zero ingested observations.
3. **Retail `gpus.json` Synchronization:** If `nv_rtx_5080` (`36000 -> 32223`) or `intel_arc_b580` (`13600 -> 14753`) is revised in Stage 2C, fallback `base_score` values in `backend/data/gpus.json` (`rtx_5080_gaming_oc=36000`, `rtx_5080_ventus=35800`, `arc_b580_limited=13600`) should also be reviewed for consistency (with authorization, since `gpus.json` is protected).
4. **Governance Promotion Constraint (`VERIFIED_BASELINE`):** Under `score_provenance.py:382–446`, `VERIFIED_BASELINE` requires a non-null `active_source_record_id` referencing one existing observation (`confidence == "HIGH"`). If EcoBuild adopts multi-publisher rounded medians (e.g. `32223` from `32642` & `31803`, or `19000` retained against `18928, 19111, 19369`), Stage 2C must decide whether to point `active_source_record_id` to the median-nearest `ELIGIBLE_CANDIDATE` with a clear `reconciliation_rule`, or keep all six pilot GPUs at `PROVISIONAL` (`active_source_record_id = null`) until that policy is ratified.

---

## 7. Explicit Stage 2C Decisions Requiring User Approval

Please review and confirm `S2B-D1` through `S2B-D7` before any Stage 2C edits are authorized:

| Decision ID | Scope | Recommended Option | Alternative Option |
|---|---|---|---|
| **`S2B-D1`** | `nv_rtx_4070` (`18000`) | **Retain `18000`** as frozen engine anchor (`-0.19%` vs `17965.0` FE eligible median). | Adjust `18000 -> 17965` (minimal value, disturbs `REFERENCE_GPU_SCORE`). |
| **`S2B-D2`** | `nv_rtx_4060` (`10500`) | **Retain `10500`** (`PROVISIONAL`; only `n=1` eligible, `7` calibration cases). | Adjust `10500 -> 10662` or `10582` (slightly hurts 1% Low calibration). |
| **`S2B-D3`** | `nv_rtx_4080_super` (`29000`) | **Retain `29000`** (avoids `-1.36%` churn & inverting behind unaudited `nv_rtx_5070_ti = 28800`). | Adjust `29000 -> 28605` (only viable after auditing `nv_rtx_5070_ti` & `amd_rx_7900_xtx`). |
| **`S2B-D4`** | `nv_rtx_5080` (`36000`) | **Update `36000 -> 32223`** (`ELIGIBLE_CANDIDATE` FE median `32222.5` rounded; fixes tie w/ `4090` & `6` false bottlenecks). | Use `31987` (3-pub incl. CB) OR add 1 more `ELIGIBLE_CANDIDATE` review before updating. |
| **`S2B-D5`** | `intel_arc_b580` (`13600`) | **Hold `13600` (`PROVISIONAL`) & collect `1–2` `ELIGIBLE_CANDIDATE` stock-LE runs** *(strict gate)*. | Approve conditional-consensus exception updating **`13600 -> 14753`** (`PROVISIONAL`). |
| **`S2B-D6`** | `amd_rx_7800_xt` (`19000`) | **Retain `19000`** (`+0.12%` to `+0.58%` within `2.33%` spread). | Adjust `19000 -> 19111` (`+0.58%`, minimal impact). |
| **`S2B-D7`** | `score_status` & `gpus.json` & CPU Anchor | Keep **`amd_ryzen_7_7800x3d = 42000` (`ENGINE_ANCHOR_UNDOCUMENTED`)** untouched; confirm whether qualified `HIGH` GPUs (`nv_rtx_4080_super`, `amd_rx_7800_xt`, or revised `nv_rtx_5080`) stay `PROVISIONAL` (`active_source_record_id = null`) or promote to `VERIFIED_BASELINE` using nearest-median `active_source_record_id`, and confirm whether `gpus.json` fallback scores sync with any approved Stage 2C changes. | Keep all pilot GPUs `PROVISIONAL` throughout Stage 2C until holdout dataset validation is also completed. |
