# EcoBuild — Stage 2C: Approved GPU Score Reconciliation Implementation Report

**Date:** 3 December 2026  
**Authorization:** User approval of Stage 2B recommended options (`S2B-D1`–`S2B-D7` in `reports/STAGE2B_GPU_SCORE_RECONCILIATION_AND_IMPACT.md`)  
**Scope:** Canonical & retail fallback `nv_rtx_5080` score reconciliation, provenance registry update, test suite alignment, offline validation, and executed Neon staging sync documentation (Runs #5 & #6 on 3 December 2026). **Zero** changes to engine code, schema validators, migrations, CPUs, other GPUs, or unapproved database tables.

---

## 1. Approved Stage 2B Decisions Implemented (`S2B-D1`–`S2B-D7`)

| Decision ID | Target Model / Scope | Stage 2B State | Stage 2C Applied Change | Rationale |
|---|---|---:|---:|---|
| **`S2B-D1`** | `nv_rtx_4070` (`REFERENCE_GPU_SCORE`) | `18000` (`PROVISIONAL`, `MEDIUM`) | **Retained `18000`** | `-0.19%` (`17965.0` FE eligible median) within reviewer variance; preserves engine denominator. |
| **`S2B-D2`** | `nv_rtx_4060` | `10500` (`PROVISIONAL`, `MEDIUM`) | **Retained `10500`** | Only `n=1` `ELIGIBLE_CANDIDATE`, VBIOS `2460/2490 MHz` ambiguity, `7/19` calibration anchor. |
| **`S2B-D3`** | `nv_rtx_4080_super` | `29000` (`PROVISIONAL`, `HIGH`) | **Retained `29000`** | Avoids `-1.36%` churn and inverting behind unaudited `nv_rtx_5070_ti` (`28800`). |
| **`S2B-D4`** | `nv_rtx_5080` | `36000` (`PROVISIONAL`, `MEDIUM`) | **Updated `36000 -> 32223`** (`-10.49%`; conf `MEDIUM -> HIGH`) | Aligns with rounded `ELIGIBLE_CANDIDATE` FE median `32222.5` (`32642`, `31803`, `2.64%` spread), resolves tie with `nv_rtx_4090` (`36000`), and removes `6` false CPU bottlenecks. |
| **`S2B-D5`** | `intel_arc_b580` | `13600` (`PROVISIONAL`, `MEDIUM`) | **Retained `13600`** (`PROVISIONAL`) | `+8.48%`–`+8.96%` conditional median exists (`14753`–`14819`), but `0` runs pass `ELIGIBLE_CANDIDATE` metadata gate yet. |
| **`S2B-D6`** | `amd_rx_7800_xt` | `19000` (`PROVISIONAL`, `HIGH`) | **Retained `19000`** | `+0.12%` to `+0.58%` within `2.33%` confirmed MBA spread (`18928`–`19369`). |
| **`S2B-D7`** | Governance & Retail Sync & CPU Anchor | All `PROVISIONAL` (`active_source_record_id = null`); CPU `42000` undocumented | Retained `PROVISIONAL` (`null` active pointers); synced `gpus.json` RTX 5080 SKUs to `32223`; preserved `amd_ryzen_7_7800x3d = 42000` | Preserves conservative `n>=3` / holdout governance gate; keeps retail fallback parity on `rtx_5080_gaming_oc` and `rtx_5080_ventus`. |

---

## 2. Modified & Preserved Files Audit

### Authorized Files Modified
1. **`backend/data/gpu_models.json`**
   - Pre-SHA-256: `fe024b00573b7672416f1ae32963f9d5009596fd5853df2b595443d4a0611db3` (`9,642` B, `369` CRLF)
   - Post-SHA-256: `8dda8e9ff72377e876211dc4b3521214e5853c000e8316bc94aacaab6db6e7ce` (`9,642` B, `369` CRLF)
   - Change: `nv_rtx_5080.base_score`: `36000 -> 32223` (`1` line changed).
2. **`backend/data/gpus.json`**
   - Pre-SHA-256: `e865b8c735b71d6e643d21a2cd84601133a311c844cb703c3dc868aa1747296b` (`15,020` B, `561` CRLF)
   - Post-SHA-256: `093ac6034884bbb695986c866f49b4dafa1f036ec1dea237285749679a256a75` (`15,020` B, `561` CRLF)
   - Change: `rtx_5080_gaming_oc.base_score` (`36000 -> 32223`) and `rtx_5080_ventus.base_score` (`35800 -> 32223`) (`2` lines changed).
3. **`backend/data/benchmark_score_provenance.v1.json`**
   - Pre-SHA-256: `3378c5c23b2eee09dff4aa035f45d87321d90d3479c2c37edea11f24c9c33fdf` (`128,343` B, `2,256` CRLF)
   - Post-SHA-256: `c71d33cf9b5cbe921f4df2ec12d453563a8320340cd5f57e082a1b6a28140ed6` (`128,306` B, `2,256` CRLF)
   - Change: updated `generated_at_utc` (`"2026-12-03T15:08:00Z"`) and `nv_rtx_5080` parent provenance metadata (`current_base_score = 32223`, `evidence_confidence = "HIGH"`, `PROVISIONAL`, `CONSISTENT`, `active_source_record_id = null`, updated `reconciliation_rule` / `conflict_notes` / `notes` / `limitations`). All `4` observations verbatim; all `29` CPUs (`SHA-256: 30b1cd1aaf9e016f3ef6905314b18507b5e56973587190750d502deafa7fa825`) and all `22` other GPUs unchanged.
4. **`backend/tests/test_phase3a1b_batch2_score_provenance.py`** — updated `STAGE2A_PILOT_GPU_EXPECTED["nv_rtx_5080"]` and Stage 2C assertions in `test_stage2a_pilot_gpu_provenance_coverage_and_decisions`.
5. **`backend/tests/test_catalog_seeder_isolation.py`** — updated `STAGE2A_PILOT_GPU_CONFIDENCE["nv_rtx_5080"] = "HIGH"`.
6. **`reports/STAGE2C_GPU_SCORE_RECONCILIATION_IMPLEMENTATION.md`** (this report).

### Confirmed Protected & Untouched Scope
- `backend/app/*` (`git diff -- backend/app/` = `0` bytes): [real_engine.py](file:///d:/Projects/CSP600/ecobuild/backend/app/real_engine.py), [thermal_engine.py](file:///d:/Projects/CSP600/ecobuild/backend/app/thermal_engine.py), [score_provenance.py](file:///d:/Projects/CSP600/ecobuild/backend/app/score_provenance.py), [catalog_seeder.py](file:///d:/Projects/CSP600/ecobuild/backend/app/catalog_seeder.py), [models.py](file:///d:/Projects/CSP600/ecobuild/backend/app/models.py), [migrations.py](file:///d:/Projects/CSP600/ecobuild/backend/app/migrations.py), [scraper.py](file:///d:/Projects/CSP600/ecobuild/backend/app/scraper.py).
- `backend/data/cpu_models.json`, `backend/data/cpus.json`, `backend/data/calibration_dataset.json`, `backend/data/validation_holdout_dataset.json` (`0` bytes diff).
- `backend/scripts/*` (`audit_phase25_staging_completeness.py`, `backfill_phase25_staging_specs.py`, `bootstrap_phase1_staging.py`) untouched.
- Zero Git commits, staging, resets, or Neon database connections performed.

---

## 3. Offline Schema, Calibration & Pytest Verification Results

1. **Provenance Schema Validator (`load_and_validate_score_provenance`):**
   - Returned `52` validated records (`45` `LEGACY_UNVERIFIED`, `1` CPU `ENGINE_ANCHOR_UNDOCUMENTED`, `6` GPU `PROVISIONAL`, `0` `VERIFIED_BASELINE`).
   - Confidence counts: `3` `HIGH` (`nv_rtx_4080_super`, `nv_rtx_5080`, `amd_rx_7800_xt`), `3` `MEDIUM` (`nv_rtx_4070`, `nv_rtx_4060`, `intel_arc_b580`), `46` `None`.
   - Exact canonical CPU subset SHA-256 preserved (`30b1cd1aaf9e016f3ef6905314b18507b5e56973587190750d502deafa7fa825`).
2. **Offline In-Sample Calibration Check (`evaluate_dataset`, `VAL-01`–`VAL-19`):**
   - `avg_metrics`: `{'mae': 30.32, 'rmse': 50.4, 'mape': 11.56, 'r2': 0.9053, 'n': 19}` (**identical** to pre-Stage-2C baseline).
   - `low_metrics`: `{'mae': 33.84, 'rmse': 59.62, 'mape': 17.54, 'r2': 0.6703, 'n': 19}` (**identical** to pre-Stage-2C baseline).
3. **Isolated Backend Pytest Suites (`SQLALCHEMY_DATABASE_URL="sqlite:///:memory:"`):**
   - Ran across `test_phase3a1b_batch2_score_provenance.py`, `test_catalog_seeder_isolation.py`, `test_simulation.py`, `test_wave1_correctness.py`, `test_wave2_evaluation.py`, `test_phase1_catalog_separation.py`, `test_phase25_batch5a1_specs.py`:
   - **Result:** **`86 passed, 3 warnings in 11.75s`** (`0` failed).
   - *(Note on legacy Phase-1 script `backend/tests/test_engine.py`: tested separately against a temporary scratch file-backed SQLite DB because it uses `app.main` directly rather than isolated SQLite fixtures; it recorded `1 passed, 6 failed` due to pre-existing stale Phase-1 hardware IDs (`"rtx_4060"`, `"z790"`, `"b660m"`, `"itx_compact"`, `"psu_550w"`, `"rtx_4090"` returning `404`), unrelated to Stage 2C.)*

---

## 4. Executed Neon Staging Verification (Runs #5 & #6 — Completed 3 December 2026)

Executed on Neon staging branch `ecobuild-migration-test` (`neondb`) using isolated `seed_database_from_dir(clean=False)` supplying only `gpu_models.json`, `gpus.json`, and `benchmark_score_provenance.v1.json`.

- **Captured Evidence Files (`D:\Projects\CSP600\ecobuild_staging_evidence\Stage2C\`):**
  - `run5_pre.json`: captured `2026-12-03T07:29:13.742218+00:00` (SHA-256: `f261e8ee456d7850639ffa0b9b7f8d627452c1401e36c650fc822273acdb4357`)
  - `run5_post.json`: captured `2026-12-03T07:29:15.233106+00:00` (SHA-256: `457f6d92ccb03043d99c7ca6cb79f8bdc3b4b05549f66a0d11bb6e81750c61c8`)
  - `run6_post.json`: captured `2026-12-03T07:29:36.888063+00:00` (SHA-256: `15bb1d37bc5f842b0cd299ebb9d1459d98380058207fba244bfd6650d993f6b9`)

- **Verified Post-Commit Mutations (`run5_pre` -> `run5_post`):**
  - `gpu_model.nv_rtx_5080`: `base_score = 32223` (was `36000`), `score_status = "PROVISIONAL"`, `score_confidence = "HIGH"` (was `"MEDIUM"`), `active_benchmark_source_record_id = null`.
  - Retail `gpu`: `rtx_5080_gaming_oc = 32223` (was `36000`), `rtx_5080_ventus = 32223` (was `35800`).
  - Fingerprint diff: only the 3 expected GPU fingerprints changed — `gpu:full` (`ae17efcfcf77` -> `a00b64a6c40d`), `gpu_model:full` (`38e5b7e2e852` -> `d338a4d60c8a`), and `gpu_model:non_provenance` (`aa9b9961c283` -> `5a436b3a6174`). All remaining 12/15 fingerprints and 12/13 table counts (`case: 14`, `cooler: 14`, `cpu: 29`, `cpu_model: 29`, `feedback_report: 1`, `gpu_model: 23`, `motherboard: 19`, `psu: 16`, `ram: 13`, `scraped_price: 464`, `storage: 12`, `visitor_stat: 96`) stayed identical.

- **Wrapper Script Verification Note (Benign):** Run #5 printed `FAILED_POST_COMMIT_VERIFICATION` solely because the wrapper script hardcoded `'gpus': 21` (actual `gpus.json` contains `28` rows) and expected zero row-count growth while `clean=False` legitimately backfilled `1` missing retail GPU row (`gpu: 27 -> 28 -> 28`).
- **Run #6 Idempotency Result:** `status = "PASSED"`, `committed = true`, `idempotency_verified = true`, `drifted_fingerprints = []` (`0/15` drifted between `run5_post.json` and `run6_post.json`), and all `13/13` row counts remained identical (`gpu: 28 -> 28`).

- [x] Run isolated `seed_database_from_dir(clean=False)` with `gpu_models.json`, `gpus.json`, and `benchmark_score_provenance.v1.json` verified against the post-edit SHA-256 hashes above.
- [x] Verify `gpu_model.nv_rtx_5080`: `base_score = 32223`, `score_status = 'PROVISIONAL'`, `score_confidence = 'HIGH'`, `active_benchmark_source_record_id = NULL`.
- [x] Verify `gpu.rtx_5080_gaming_oc` and `gpu.rtx_5080_ventus`: `base_score = 32223`.
- [x] Verify all other `22` `gpu_model` rows, all `29` `cpu_model` rows, and all non-RTX-5080 retail/pricing rows remain unchanged, followed by a repeat idempotency check.
