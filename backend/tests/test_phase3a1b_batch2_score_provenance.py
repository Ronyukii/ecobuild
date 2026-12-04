"""
backend/tests/test_phase3a1b_batch2_score_provenance.py

Phase 3A-1b Regression Suite — Score Provenance Foundation & Stage 2A Pilot Ingestion:
1. Registry schema, completeness (29 CPU + 23 GPU = 52), Stage 2A classification
   (1 CPU ENGINE_ANCHOR_UNDOCUMENTED + 6 PROVISIONAL pilot GPUs across 36 traceable
   observations + 45 LEGACY_UNVERIFIED, NULL active_source_record_id), and strict
   rejection of orphans, duplicates, score mismatches, invalid statuses, cross-model
   source pointers, and unsubstantiated verified claims.
2. SQLite & PostgreSQL non-destructive idempotent migrations adding the 6 nullable
   provenance metadata columns without defaults while preserving base_score NOT NULL.
3. Canonical seeding validation, atomic rejection without partial updates, and
   preservation of existing provenance metadata when the registry file is absent.
4. Backward-compatible canonical CPU/GPU API serialization and unchanged retail
   product `score_source` & prediction engine behavior.
"""

from collections import Counter
import copy
import json
import os
import shutil
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("SQLALCHEMY_DATABASE_URL", "sqlite:///:memory:")

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app import main as app_main
from app import migrations as app_migrations
from app import models, schemas
from app.database import enable_sqlite_foreign_keys
from app.real_engine import (
    REFERENCE_CPU_SCORE,
    REFERENCE_GPU_SCORE,
    calculate_heuristic_performance,
)
from app.score_provenance import (
    KNOWN_ENGINE_ANCHORS,
    MAX_SOURCE_RECORD_ID_LENGTH,
    PROVENANCE_FILENAME,
    ScoreProvenanceValidationError,
    load_and_validate_score_provenance,
    load_score_provenance_file,
    validate_score_provenance,
)

DATA_DIR = BACKEND_DIR / "data"


def _load_fixture_json(filename: str):
    with open(DATA_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


def _sample_observation(
    source_record_id: str = "obs_gpu_nv_rtx_4070_001",
    observed_value: float = 18000,
    *,
    confidence: str = "HIGH",
    evidence_type: str = "reviewer_direct_measurement",
    source_url: str = "https://example.invalid/timespy-rtx-4070",
    retrieval_date: str = "2026-11-24",
):
    return {
        "source_record_id": source_record_id,
        "observed_value": observed_value,
        "score_metric": "3DMark Time Spy Graphics Score",
        "score_unit": "points",
        "benchmark_tool": "3DMark Time Spy",
        "benchmark_version": "1.2",
        "test_configuration": {
            "gpu_board_model": "Reference Founders Edition",
            "driver_version": "551.86",
            "os": "Windows 11",
        },
        "source_title": "Synthetic Unit Test Benchmark Review",
        "source_url": source_url,
        "source_publisher": "Synthetic Reviewer Lab",
        "observation_date": "2026-11-20",
        "retrieval_date": retrieval_date,
        "evidence_type": evidence_type,
        "confidence": confidence,
        "notes": "Synthetic observation constructed strictly in-memory for validator unit testing.",
        "limitations": None,
    }


def _find_record(registry: dict, model_id: str) -> dict:
    for rec in registry["records"]:
        if rec["canonical_model_id"] == model_id:
            return rec
    raise AssertionError(f"Record {model_id!r} not found in test registry")


def _make_seeded_temp_db(tmp_path: Path, fixture_dir: Path = DATA_DIR, clean: bool = True):
    eng = create_engine(f"sqlite:///{tmp_path / 'prov_test.db'}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = Session()
    app_main._seed_database_from_dir(db, fixture_dir, clean=clean)
    return eng, Session, db


STAGE2A_PILOT_GPU_EXPECTED = {
    "nv_rtx_4070": ("PROVISIONAL", "MEDIUM"),
    "nv_rtx_4060": ("PROVISIONAL", "MEDIUM"),
    "nv_rtx_4080_super": ("PROVISIONAL", "HIGH"),
    "nv_rtx_5080": ("PROVISIONAL", "HIGH"),
    "amd_rx_7800_xt": ("PROVISIONAL", "HIGH"),
    "intel_arc_b580": ("PROVISIONAL", "MEDIUM"),
}

STAGE3A_ALL_GPU_EXPECTED = {
    **STAGE2A_PILOT_GPU_EXPECTED,
    "nv_rtx_5090": ("PROVISIONAL", "HIGH"),
    "nv_rtx_5070_ti": ("PROVISIONAL", "HIGH"),
    "nv_rtx_5070": ("PROVISIONAL", "HIGH"),
    "nv_rtx_4090": ("PROVISIONAL", "HIGH"),
    "nv_rtx_4070_ti_super": ("PROVISIONAL", "HIGH"),
    "nv_rtx_4070_super": ("PROVISIONAL", "HIGH"),
    "nv_rtx_3060_ti": ("PROVISIONAL", "HIGH"),
    "nv_rtx_3060_12gb": ("PROVISIONAL", "MEDIUM"),
    "intel_arc_b570": ("PROVISIONAL", "MEDIUM"),
    "intel_arc_a750": ("PROVISIONAL", "HIGH"),
    "amd_rx_7900_xtx": ("PROVISIONAL", "MEDIUM"),
    "amd_rx_7900_gre": ("PROVISIONAL", "HIGH"),
    "amd_rx_7700_xt": ("PROVISIONAL", "HIGH"),
    "amd_rx_7600_xt": ("PROVISIONAL", "MEDIUM"),
    "amd_rx_7600": ("PROVISIONAL", "HIGH"),
    "amd_rx_6700_xt": ("PROVISIONAL", "MEDIUM"),
    "amd_rx_6600": ("PROVISIONAL", "HIGH"),
}

STAGE2A_PILOT_OBS_COUNTS = {
    "nv_rtx_4070": 8,
    "nv_rtx_4060": 8,
    "nv_rtx_4080_super": 6,
    "nv_rtx_5080": 4,
    "amd_rx_7800_xt": 6,
    "intel_arc_b580": 4,
}

STAGE3A_ALL_GPU_OBS_COUNTS = {
    **STAGE2A_PILOT_OBS_COUNTS,
    "nv_rtx_5090": 3,
    "nv_rtx_5070_ti": 3,
    "nv_rtx_5070": 3,
    "nv_rtx_4090": 4,
    "nv_rtx_4070_ti_super": 3,
    "nv_rtx_4070_super": 3,
    "nv_rtx_3060_ti": 4,
    "nv_rtx_3060_12gb": 3,
    "intel_arc_b570": 2,
    "intel_arc_a750": 3,
    "amd_rx_7900_xtx": 4,
    "amd_rx_7900_gre": 2,
    "amd_rx_7700_xt": 3,
    "amd_rx_7600_xt": 2,
    "amd_rx_7600": 3,
    "amd_rx_6700_xt": 3,
    "amd_rx_6600": 2,
}

STAGE3B_ALL_CPU_EXPECTED = {
    "intel_i3_12100f": ("PROVISIONAL", "HIGH"),
    "intel_i3_13100f": ("PROVISIONAL", "MEDIUM"),
    "intel_i3_14100f": ("PROVISIONAL", "MEDIUM"),
    "intel_i5_12400f": ("PROVISIONAL", "HIGH"),
    "intel_i5_12600kf": ("PROVISIONAL", "HIGH"),
    "intel_i5_13400f": ("PROVISIONAL", "HIGH"),
    "intel_i5_13500": ("PROVISIONAL", "MEDIUM"),
    "intel_i5_13600kf": ("PROVISIONAL", "HIGH"),
    "intel_i5_14400f": ("PROVISIONAL", "HIGH"),
    "intel_i5_14600kf": ("PROVISIONAL", "HIGH"),
    "intel_i7_12700kf": ("PROVISIONAL", "HIGH"),
    "intel_i7_13700kf": ("PROVISIONAL", "HIGH"),
    "intel_i7_14700kf": ("PROVISIONAL", "HIGH"),
    "intel_i9_13900k": ("PROVISIONAL", "HIGH"),
    "intel_i9_14900k": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_5_5500": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_5_5600": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_5_5600x": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_7_5700x": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_7_5700x3d": ("PROVISIONAL", "MEDIUM"),
    "amd_ryzen_7_5800x3d": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_5_7500f": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_5_7600": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_5_7600x": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_7_7700": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_7_7700x": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_7_7800x3d": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_9_7900x3d": ("PROVISIONAL", "HIGH"),
    "amd_ryzen_9_7950x3d": ("PROVISIONAL", "HIGH"),
}

STAGE3B_ALL_CPU_OBS_COUNTS = {
    "intel_i3_12100f": 3,
    "intel_i3_13100f": 2,
    "intel_i3_14100f": 2,
    "intel_i5_12400f": 3,
    "intel_i5_12600kf": 3,
    "intel_i5_13400f": 3,
    "intel_i5_13500": 3,
    "intel_i5_13600kf": 3,
    "intel_i5_14400f": 3,
    "intel_i5_14600kf": 3,
    "intel_i7_12700kf": 3,
    "intel_i7_13700kf": 3,
    "intel_i7_14700kf": 3,
    "intel_i9_13900k": 3,
    "intel_i9_14900k": 3,
    "amd_ryzen_5_5500": 2,
    "amd_ryzen_5_5600": 3,
    "amd_ryzen_5_5600x": 3,
    "amd_ryzen_7_5700x": 3,
    "amd_ryzen_7_5700x3d": 1,
    "amd_ryzen_7_5800x3d": 3,
    "amd_ryzen_5_7500f": 3,
    "amd_ryzen_5_7600": 3,
    "amd_ryzen_5_7600x": 3,
    "amd_ryzen_7_7700": 3,
    "amd_ryzen_7_7700x": 3,
    "amd_ryzen_7_7800x3d": 3,
    "amd_ryzen_9_7900x3d": 3,
    "amd_ryzen_9_7950x3d": 3,
}

STAGE2A_EXPECTED_OBS_KEYS = frozenset(
    {
        "source_record_id",
        "observed_value",
        "score_metric",
        "score_unit",
        "benchmark_tool",
        "benchmark_version",
        "source_title",
        "source_publisher",
        "source_url",
        "observation_date",
        "retrieval_date",
        "evidence_type",
        "confidence",
        "test_configuration",
        "notes",
        "limitations",
    }
)


class TestProductionProvenanceRegistry:
    def test_registry_covers_exact_52_canonical_models(self):
        cpu_models = _load_fixture_json("cpu_models.json")
        gpu_models = _load_fixture_json("gpu_models.json")
        registry = load_score_provenance_file(DATA_DIR / PROVENANCE_FILENAME)

        assert registry["schema_version"] == "1.0.0"
        assert registry["artifact_id"] == "benchmark_score_provenance.v1"
        assert len(cpu_models) == 29
        assert len(gpu_models) == 23
        assert len(registry["records"]) == 52

        cpu_recs = [r for r in registry["records"] if r["hardware_category"] == "CPU"]
        gpu_recs = [r for r in registry["records"] if r["hardware_category"] == "GPU"]
        assert len(cpu_recs) == 29
        assert len(gpu_recs) == 23

        meta_map = load_and_validate_score_provenance(
            DATA_DIR, cpu_models=cpu_models, gpu_models=gpu_models
        )
        assert meta_map is not None
        assert len(meta_map) == 52

        cpu_scores = {m["model_id"]: m["base_score"] for m in cpu_models}
        gpu_scores = {m["model_id"]: m["base_score"] for m in gpu_models}
        for rec in registry["records"]:
            expected = (
                cpu_scores[rec["canonical_model_id"]]
                if rec["hardware_category"] == "CPU"
                else gpu_scores[rec["canonical_model_id"]]
            )
            assert rec["current_base_score"] == expected

    def test_initial_classification_anchors_and_legacy_unverified(self):
        registry = load_score_provenance_file(DATA_DIR / PROVENANCE_FILENAME)

        anchors = [r for r in registry["records"] if r["score_status"] == "ENGINE_ANCHOR_UNDOCUMENTED"]
        provisional = [r for r in registry["records"] if r["score_status"] == "PROVISIONAL"]
        legacy = [r for r in registry["records"] if r["score_status"] == "LEGACY_UNVERIFIED"]
        verified = [r for r in registry["records"] if r["score_status"] == "VERIFIED_BASELINE"]

        assert len(anchors) == 0
        assert len(provisional) == 52
        assert len(legacy) == 0
        assert verified == []

        prov_map = {(r["hardware_category"], r["canonical_model_id"]): r for r in provisional}
        expected_all = {
            **{("GPU", cid): vals for cid, vals in STAGE3A_ALL_GPU_EXPECTED.items()},
            **{("CPU", cid): vals for cid, vals in STAGE3B_ALL_CPU_EXPECTED.items()},
        }
        assert set(prov_map.keys()) == set(expected_all.keys())
        for key, (exp_status, exp_conf) in expected_all.items():
            rec = prov_map[key]
            assert rec["score_status"] == exp_status
            assert rec["evidence_confidence"] == exp_conf
            exp_conflict = "SINGLE_SOURCE" if key == ("CPU", "amd_ryzen_7_5700x3d") else "CONSISTENT"
            assert rec["evidence_conflict_status"] == exp_conflict
            assert rec["active_source_record_id"] is None

        r7_7800x3d = prov_map[("CPU", "amd_ryzen_7_7800x3d")]
        assert r7_7800x3d["current_base_score"] == REFERENCE_CPU_SCORE == 42000
        assert r7_7800x3d["is_engine_anchor"] is True
        assert r7_7800x3d["engine_anchor_ref"] == "real_engine.REFERENCE_CPU_SCORE"
        assert len(r7_7800x3d["observations"]) == 3

    def test_stage2a_pilot_gpu_provenance_coverage_and_decisions(self):
        registry = load_score_provenance_file(DATA_DIR / PROVENANCE_FILENAME)
        gpu_fixture_scores = {m["model_id"]: m["base_score"] for m in _load_fixture_json("gpu_models.json")}
        rec_map = {(r["hardware_category"], r["canonical_model_id"]): r for r in registry["records"]}

        # Stage 3B: All 29 CPUs now have primary Cinebench R23 Multi-Core provenance (total 82 observations)
        cpu_fixture_scores = {m["model_id"]: m["base_score"] for m in _load_fixture_json("cpu_models.json")}
        cpu_recs = [r for r in registry["records"] if r["hardware_category"] == "CPU"]
        assert len(cpu_recs) == 29
        assert all(r["score_status"] == "PROVISIONAL" and r["active_source_record_id"] is None for r in cpu_recs)

        # D2: nv_rtx_4070 transitions to PROVISIONAL while preserving anchor=True, ref, 18000, and null active pointer
        rtx4070 = rec_map[("GPU", "nv_rtx_4070")]
        assert rtx4070["score_status"] == "PROVISIONAL"
        assert rtx4070["is_engine_anchor"] is True
        assert rtx4070["engine_anchor_ref"] == "real_engine.REFERENCE_GPU_SCORE"
        assert rtx4070["current_base_score"] == REFERENCE_GPU_SCORE == 18000
        assert rtx4070["active_source_record_id"] is None
        assert "must not be presented as validating" in rtx4070["notes"]
        assert "pending Stage 2B reconciliation" in rtx4070["limitations"]

        # Stage 2C (S2B-D4): nv_rtx_5080 reconciled to 32223 (HIGH, PROVISIONAL); intel_arc_b580 remains at 13600 pending ELIGIBLE evidence
        rtx5080 = rec_map[("GPU", "nv_rtx_5080")]
        assert rtx5080["current_base_score"] == 32223
        assert rtx5080["score_status"] == "PROVISIONAL"
        assert rtx5080["evidence_confidence"] == "HIGH"
        assert rtx5080["active_source_record_id"] is None
        assert rtx5080["evidence_conflict_status"] == "CONSISTENT"
        assert "32222.5" in rtx5080["conflict_notes"]
        assert "-10.49%" in rtx5080["conflict_notes"]
        assert "36000" in rtx5080["conflict_notes"]
        assert "36000" in rtx5080["limitations"]

        b580 = rec_map[("GPU", "intel_arc_b580")]
        assert b580["current_base_score"] == 13600
        assert b580["evidence_conflict_status"] == "CONSISTENT"
        assert "+8.48%" in b580["conflict_notes"]
        assert "14753.0" in b580["conflict_notes"]
        assert "13600" in b580["limitations"]

        # Stage 3A Applied Reconciliations: 4 GPUs aligned to verified Time Spy Graphics baselines
        stage3a_reconciled = {
            "nv_rtx_5070_ti": (27727, "HIGH"),
            "nv_rtx_5070": (22221, "HIGH"),
            "intel_arc_b570": (12473, "MEDIUM"),
            "intel_arc_a750": (12407, "HIGH"),
        }
        for cid, (exp_score, exp_conf) in stage3a_reconciled.items():
            rec = rec_map[("GPU", cid)]
            assert rec["current_base_score"] == exp_score
            assert gpu_fixture_scores[cid] == exp_score
            assert rec["score_status"] == "PROVISIONAL"
            assert rec["evidence_confidence"] == exp_conf
            assert rec["active_source_record_id"] is None
            assert rec["evidence_conflict_status"] == "CONSISTENT"

        # D3 & D5: 36 unique observations (8, 8, 6, 4, 6, 4), 11 ELIGIBLE / 16 CONDITIONAL / 9 OBSERVATION_ONLY
        all_obs = {}
        qual_counts = Counter()
        rejected_fragments = (
            "benchmarks.ul.com",
            "3dmark.com",
            "techpowerup.com",
            "notebookcheck.org",
            "fpshq",
            "userbenchmark",
            "passmark",
            "pcgameshardware",
            "tomshardware",
            "guru3d",
            "open_gpu_benchmarks",
        )
        for cid, expected_count in STAGE3A_ALL_GPU_OBS_COUNTS.items():
            rec = rec_map[("GPU", cid)]
            assert rec["current_base_score"] == gpu_fixture_scores[cid]
            assert len(rec["observations"]) == expected_count
            for obs in rec["observations"]:
                assert set(obs.keys()) == STAGE2A_EXPECTED_OBS_KEYS
                sid = obs["source_record_id"]
                assert sid not in all_obs
                all_obs[sid] = obs
                qual = obs["test_configuration"]["research_qualification"]
                assert qual in {"ELIGIBLE_CANDIDATE", "CONDITIONALLY_ELIGIBLE", "OBSERVATION_ONLY"}
                assert obs["notes"].startswith(f"[{qual}] ")
                qual_counts[qual] += 1
                url_lower = (obs["source_url"] or "").lower()
                assert not any(frag in url_lower for frag in rejected_fragments)

        assert len(all_obs) == 86
        assert dict(qual_counts) == {
            "ELIGIBLE_CANDIDATE": 23,
            "CONDITIONALLY_ELIGIBLE": 54,
            "OBSERVATION_ONLY": 9,
        }

        cpu_rejected_fragments = (
            "userbenchmark",
            "passmark",
            "cpubenchmark",
            "cpu-monkey",
            "nanoreview",
            "fpshq",
        )
        for cid, expected_count in STAGE3B_ALL_CPU_OBS_COUNTS.items():
            rec = rec_map[("CPU", cid)]
            assert rec["current_base_score"] == cpu_fixture_scores[cid]
            assert len(rec["observations"]) == expected_count
            for obs in rec["observations"]:
                assert set(obs.keys()) == STAGE2A_EXPECTED_OBS_KEYS
                sid = obs["source_record_id"]
                assert sid not in all_obs
                all_obs[sid] = obs
                qual = obs["test_configuration"]["research_qualification"]
                assert qual in {"ELIGIBLE_CANDIDATE", "CONDITIONALLY_ELIGIBLE", "OBSERVATION_ONLY"}
                assert obs["notes"].startswith(f"[{qual}] ")
                qual_counts[qual] += 1
                url_lower = (obs["source_url"] or "").lower()
                assert not any(frag in url_lower for frag in cpu_rejected_fragments)

        assert len(all_obs) == 168
        assert dict(qual_counts) == {
            "ELIGIBLE_CANDIDATE": 37,
            "CONDITIONALLY_ELIGIBLE": 122,
            "OBSERVATION_ONLY": 9,
        }

        # D3 LanOC primary launch runs promoted vs 2025 comparison reruns demoted
        d3_expected = {
            "ts_obs15_nv_rtx_4070_lanoc_fe_2023_04": "ELIGIBLE_CANDIDATE",
            "ts_obs10_nv_rtx_4070_lanoc_fe_2025_01": "OBSERVATION_ONLY",
            "ts_obs25_nv_rtx_4080_super_lanoc_fe_2024_01": "ELIGIBLE_CANDIDATE",
            "ts_obs08_nv_rtx_4080_super_lanoc_fe_2025_01": "OBSERVATION_ONLY",
            "ts_obs26_amd_rx_7800_xt_lanoc_ref_2023_09": "ELIGIBLE_CANDIDATE",
            "ts_obs09_amd_rx_7800_xt_lanoc_ref_2025_01": "OBSERVATION_ONLY",
        }
        for sid, exp_qual in d3_expected.items():
            assert all_obs[sid]["test_configuration"]["research_qualification"] == exp_qual
            assert all_obs[sid]["notes"].startswith(f"[{exp_qual}] ")

        # No fabricated 3DMark versions; Cinebench R23 CPU versions match "R23"; ambiguous/unknown limitations preserved
        bv_non_null = [
            (sid, o["benchmark_version"])
            for sid, o in all_obs.items()
            if o["benchmark_tool"] == "3DMark Time Spy" and o["benchmark_version"] is not None
        ]
        assert bv_non_null == [
            (
                "ts_obs12_intel_arc_b580_funkykit_asrock_oc_2024_12",
                "v1.2 (GUI v2.30.8330 64; SystemInfo v5.76.1304)",
            )
        ]
        assert all(
            o["benchmark_version"] == "R23"
            for o in all_obs.values()
            if o["benchmark_tool"] == "Cinebench R23"
        )
        assert all_obs["ts_obs21_nv_rtx_4060_kitguru_msi_ventus_2023_06"]["test_configuration"]["gpuz_default_clock_mhz"] == 2490
        assert all_obs["ts_obs22_intel_arc_b580_notebookcheck_le_2025_01"]["test_configuration"]["os"] == "NOT DISCLOSED"
        assert all_obs["ts_obs01_nv_rtx_4070_computerbase_2024_07"]["test_configuration"]["hvci_status"] == "Enabled"
        assert "15601" in all_obs["ts_obs12_intel_arc_b580_funkykit_asrock_oc_2024_12"]["limitations"]
        assert "factory_oc" in all_obs["ts_obs33_nv_rtx_4070_notebookcheck_kfa2_oc_2023_05"]["test_configuration"]["clock_state"]


class TestProvenanceValidationRules:
    def _validated_inputs(self):
        cpu_models = _load_fixture_json("cpu_models.json")
        gpu_models = _load_fixture_json("gpu_models.json")
        registry = copy.deepcopy(load_score_provenance_file(DATA_DIR / PROVENANCE_FILENAME))
        return registry, cpu_models, gpu_models

    def test_rejects_duplicate_canonical_id(self):
        registry, cpu_models, gpu_models = self._validated_inputs()
        registry["records"].append(
            {**copy.deepcopy(_find_record(registry, "nv_rtx_4060")), "provenance_record_id": "dup_rec"}
        )
        with pytest.raises(ScoreProvenanceValidationError, match="nv_rtx_4060"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_rejects_missing_canonical_model_and_orphan_id(self):
        registry, cpu_models, gpu_models = self._validated_inputs()
        # Drop an existing record -> missing
        registry["records"] = [r for r in registry["records"] if r["canonical_model_id"] != "nv_rtx_4060"]
        with pytest.raises(ScoreProvenanceValidationError, match="nv_rtx_4060"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # Replace missing entry with an unknown orphan ID -> rejected
        orphan = copy.deepcopy(registry["records"][0])
        orphan["provenance_record_id"] = "prov_orphan_gpu"
        orphan["canonical_model_id"] = "nv_rtx_9999_fake"
        orphan["hardware_category"] = "GPU"
        orphan["is_engine_anchor"] = False
        orphan["engine_anchor_ref"] = None
        orphan["score_status"] = "LEGACY_UNVERIFIED"
        registry["records"].append(orphan)
        with pytest.raises(ScoreProvenanceValidationError, match="orphan"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_rejects_hardware_category_mismatch(self):
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["hardware_category"] = "CPU"
        with pytest.raises(ScoreProvenanceValidationError, match="mismatch"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_rejects_fixture_base_score_mismatch(self):
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "intel_i5_12400f")
        rec["current_base_score"] += 1
        with pytest.raises(ScoreProvenanceValidationError, match="does not match canonical fixture base_score"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_rejects_invalid_status_and_confidence_values(self):
        registry, cpu_models, gpu_models = self._validated_inputs()
        _find_record(registry, "nv_rtx_4060")["score_status"] = "OFFICIAL_CONFIRMED"
        with pytest.raises(ScoreProvenanceValidationError, match="score_status invalid"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        registry, cpu_models, gpu_models = self._validated_inputs()
        leg_rec = _find_record(registry, "intel_i5_12400f")
        leg_rec["score_status"] = "LEGACY_UNVERIFIED"
        leg_rec["observations"] = []
        leg_rec["evidence_confidence"] = "LOW"
        leg_rec["evidence_conflict_status"] = "NONE_NO_EVIDENCE"
        with pytest.raises(ScoreProvenanceValidationError, match="evidence_confidence must be null"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        registry, cpu_models, gpu_models = self._validated_inputs()
        _find_record(registry, "nv_rtx_3060_12gb")["evidence_confidence"] = "CERTAIN"
        with pytest.raises(ScoreProvenanceValidationError, match="evidence_confidence invalid"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_rejects_fabricated_observations_on_legacy_or_anchor_status(self):
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "intel_i5_12400f")
        rec["score_status"] = "LEGACY_UNVERIFIED"
        rec["observations"] = [_sample_observation("obs_leg_01", 19500)]
        rec["evidence_confidence"] = "HIGH"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["active_source_record_id"] = "obs_leg_01"
        with pytest.raises(ScoreProvenanceValidationError, match="LEGACY_UNVERIFIED"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        registry, cpu_models, gpu_models = self._validated_inputs()
        non_anchor = _find_record(registry, "nv_rtx_4060")
        non_anchor["score_status"] = "ENGINE_ANCHOR_UNDOCUMENTED"
        non_anchor["is_engine_anchor"] = True
        non_anchor["engine_anchor_ref"] = "fake.ref"
        with pytest.raises(ScoreProvenanceValidationError, match="ENGINE_ANCHOR_UNDOCUMENTED"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_rejects_duplicate_and_cross_model_and_missing_active_source_references(self):
        # 1. Invalid nonexistent active source
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "PROVISIONAL"
        rec["evidence_confidence"] = "LOW"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["observations"] = [_sample_observation("obs_4060_1", 10500, confidence="LOW")]
        rec["active_source_record_id"] = "obs_does_not_exist"
        with pytest.raises(ScoreProvenanceValidationError, match="does not match any observation"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 2. Cross-model source pointer (even when source model appears later in list)
        registry, cpu_models, gpu_models = self._validated_inputs()
        cpu_rec = _find_record(registry, "intel_i5_12400f")
        gpu_rec = _find_record(registry, "nv_rtx_4060")
        gpu_rec["score_status"] = "PROVISIONAL"
        gpu_rec["evidence_confidence"] = "LOW"
        gpu_rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        gpu_rec["observations"] = [_sample_observation("obs_owned_by_gpu_4060", 10500, confidence="LOW")]
        gpu_rec["active_source_record_id"] = "obs_owned_by_gpu_4060"
        gpu_rec["limitations"] = "Single unverified source."

        cpu_rec["score_status"] = "PROVISIONAL"
        cpu_rec["evidence_confidence"] = "LOW"
        cpu_rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        cpu_rec["observations"] = [_sample_observation("obs_owned_by_cpu_12400f", 19500, confidence="LOW")]
        cpu_rec["active_source_record_id"] = "obs_owned_by_gpu_4060"
        cpu_rec["limitations"] = "Wrong cross-model pointer test."
        with pytest.raises(ScoreProvenanceValidationError, match="cross-model reference not allowed"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 3. Duplicate source_record_id across models
        registry, cpu_models, gpu_models = self._validated_inputs()
        r1 = _find_record(registry, "nv_rtx_4060")
        r2 = _find_record(registry, "intel_i5_12400f")
        for r, val in ((r1, 10500), (r2, 19500)):
            r["score_status"] = "PROVISIONAL"
            r["evidence_confidence"] = "LOW"
            r["evidence_conflict_status"] = "SINGLE_SOURCE"
            r["observations"] = [_sample_observation("obs_shared_dup_id", val, confidence="LOW")]
            r["active_source_record_id"] = "obs_shared_dup_id"
            r["limitations"] = "Duplicate obs ID test."
        with pytest.raises(ScoreProvenanceValidationError, match="is duplicated"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_rejects_verified_baseline_missing_required_evidence(self):
        # Missing observations
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_3060_12gb")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["observations"] = []
        with pytest.raises(ScoreProvenanceValidationError, match="VERIFIED_BASELINE"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # LOW confidence cannot support VERIFIED_BASELINE
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "LOW"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["observations"] = [_sample_observation("obs_4060_low", 10500, confidence="LOW")]
        rec["active_source_record_id"] = "obs_4060_low"
        with pytest.raises(ScoreProvenanceValidationError, match="VERIFIED_BASELINE"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # CONTRADICTORY evidence cannot be VERIFIED_BASELINE
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "CONTRADICTORY"
        rec["observations"] = [
            _sample_observation("obs_4060_a", 10500, confidence="HIGH"),
            _sample_observation("obs_4060_b", 12500, confidence="HIGH"),
        ]
        rec["active_source_record_id"] = "obs_4060_a"
        rec["reconciliation_rule"] = "selected_primary_stock_run"
        with pytest.raises(ScoreProvenanceValidationError, match="CONTRADICTORY"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # Missing source_url on active observation rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["observations"] = [_sample_observation("obs_4060_nourl", 10500, source_url=None)]
        rec["active_source_record_id"] = "obs_4060_nourl"
        with pytest.raises(ScoreProvenanceValidationError, match="source_url"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_accepts_multi_observation_verified_and_contradictory_provisional(self):
        registry, cpu_models, gpu_models = self._validated_inputs()

        # Multiple consistent observations preserved without silent averaging
        gpu_rec = _find_record(registry, "nv_rtx_4060")
        gpu_rec["score_status"] = "VERIFIED_BASELINE"
        gpu_rec["evidence_confidence"] = "HIGH"
        gpu_rec["score_metric"] = "3DMark Time Spy Graphics Score"
        gpu_rec["score_unit"] = "points"
        gpu_rec["evidence_conflict_status"] = "CONSISTENT"
        gpu_rec["reconciliation_rule"] = "explicit_primary_stock_reference_matching_existing_score"
        gpu_rec["observations"] = [
            _sample_observation("obs_4060_ref_a", 10500, confidence="HIGH"),
            _sample_observation("obs_4060_ref_b", 10620, confidence="MEDIUM"),
        ]
        gpu_rec["active_source_record_id"] = "obs_4060_ref_a"

        # Contradictory observations retained explicitly under PROVISIONAL
        cpu_rec = _find_record(registry, "intel_i5_12400f")
        cpu_rec["score_status"] = "PROVISIONAL"
        cpu_rec["evidence_confidence"] = "LOW"
        cpu_rec["evidence_conflict_status"] = "CONTRADICTORY"
        cpu_rec["reconciliation_rule"] = "legacy_score_pending_scale_reconciliation"
        cpu_rec["limitations"] = "Contradictory preliminary measurements; not verified."
        cpu_rec["observations"] = [
            _sample_observation("obs_12400_a", 18000, confidence="LOW", evidence_type="rescaled_or_model_derived"),
            _sample_observation("obs_12400_b", 21000, confidence="LOW", evidence_type="rescaled_or_model_derived"),
        ]
        cpu_rec["active_source_record_id"] = "obs_12400_a"

        result = validate_score_provenance(registry, cpu_models, gpu_models)
        assert result[("GPU", "nv_rtx_4060")] == {
            "score_status": "VERIFIED_BASELINE",
            "score_confidence": "HIGH",
            "active_benchmark_source_record_id": "obs_4060_ref_a",
        }
        assert result[("CPU", "intel_i5_12400f")] == {
            "score_status": "PROVISIONAL",
            "score_confidence": "LOW",
            "active_benchmark_source_record_id": "obs_12400_a",
        }
        assert len(gpu_rec["observations"]) == 2
        assert gpu_rec["observations"][0]["observed_value"] == 10500
        assert gpu_rec["observations"][1]["observed_value"] == 10620

    @pytest.mark.parametrize("bad_value", [["bad"], {"bad": 1}, 123, True])
    def test_malformed_types_across_fields_raise_validation_error_not_typeerror(self, bad_value):
        # 1. Parent-level string/enum fields
        for field_name in (
            "hardware_category",
            "score_status",
            "evidence_confidence",
            "evidence_conflict_status",
            "canonical_model_id",
            "canonical_model_name",
            "active_source_record_id",
            "engine_anchor_ref",
        ):
            registry, cpu_models, gpu_models = self._validated_inputs()
            rec = _find_record(registry, "nv_rtx_4060")
            rec[field_name] = copy.deepcopy(bad_value)
            with pytest.raises(ScoreProvenanceValidationError):
                validate_score_provenance(registry, cpu_models, gpu_models)

        # 2. Null where string/enum is required on active observation fields
        for obs_field in ("evidence_type", "confidence"):
            for obs_bad in (copy.deepcopy(bad_value), None):
                registry, cpu_models, gpu_models = self._validated_inputs()
                rec = _find_record(registry, "nv_rtx_4060")
                rec["score_status"] = "PROVISIONAL"
                rec["evidence_confidence"] = "LOW"
                rec["evidence_conflict_status"] = "SINGLE_SOURCE"
                rec["limitations"] = "Malformed observation enum test."
                obs = _sample_observation("obs_malformed_enum", 10500)
                obs[obs_field] = obs_bad
                rec["observations"] = [obs]
                rec["active_source_record_id"] = "obs_malformed_enum"
                with pytest.raises(ScoreProvenanceValidationError):
                    validate_score_provenance(registry, cpu_models, gpu_models)

    def test_null_rejected_for_required_parent_string_and_enum_fields(self):
        for field_name in (
            "hardware_category",
            "score_status",
            "evidence_conflict_status",
            "canonical_model_id",
            "canonical_model_name",
        ):
            registry, cpu_models, gpu_models = self._validated_inputs()
            rec = _find_record(registry, "nv_rtx_4060")
            rec[field_name] = None
            with pytest.raises(ScoreProvenanceValidationError):
                validate_score_provenance(registry, cpu_models, gpu_models)

    def test_source_record_id_100_char_limit_enforced(self):
        # Exactly 100 chars: accepted
        id_100 = "s" * MAX_SOURCE_RECORD_ID_LENGTH
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "PROVISIONAL"
        rec["evidence_confidence"] = "LOW"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["limitations"] = "Boundary length test."
        rec["observations"] = [_sample_observation(id_100, 10500, confidence="LOW")]
        rec["active_source_record_id"] = id_100
        result = validate_score_provenance(registry, cpu_models, gpu_models)
        assert result[("GPU", "nv_rtx_4060")]["active_benchmark_source_record_id"] == id_100

        # 101 chars in observation source_record_id: rejected
        id_101 = "s" * (MAX_SOURCE_RECORD_ID_LENGTH + 1)
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "PROVISIONAL"
        rec["evidence_confidence"] = "LOW"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["limitations"] = "Over-limit observation ID test."
        rec["observations"] = [_sample_observation(id_101, 10500, confidence="LOW")]
        rec["active_source_record_id"] = id_101
        with pytest.raises(ScoreProvenanceValidationError, match="maximum length of 100"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 101 chars in active_source_record_id alone: rejected even if observation is 100 chars
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "PROVISIONAL"
        rec["evidence_confidence"] = "LOW"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["limitations"] = "Over-limit active pointer test."
        rec["observations"] = [_sample_observation(id_100, 10500, confidence="LOW")]
        rec["active_source_record_id"] = id_101
        with pytest.raises(ScoreProvenanceValidationError, match="maximum length of 100"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_engine_anchor_exact_parity_and_non_anchor_exclusions(self):
        # Wrong engine_anchor_ref on RTX 4070 rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        _find_record(registry, "nv_rtx_4070")["engine_anchor_ref"] = "real_engine.WRONG_REF"
        with pytest.raises(ScoreProvenanceValidationError, match="engine_anchor_ref"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # is_engine_anchor=False on Ryzen 7 7800X3D rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        _find_record(registry, "amd_ryzen_7_7800x3d")["is_engine_anchor"] = False
        with pytest.raises(ScoreProvenanceValidationError, match="is_engine_anchor"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # Score drift on engine anchor (even if fixture is mutated in isolation) rejected against KNOWN_ENGINE_ANCHORS
        registry, cpu_models, gpu_models = self._validated_inputs()
        for m in gpu_models:
            if m["model_id"] == "nv_rtx_4070":
                m["base_score"] = 19000
        _find_record(registry, "nv_rtx_4070")["current_base_score"] = 19000
        with pytest.raises(ScoreProvenanceValidationError, match="engine anchor constant"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # Non-null engine_anchor_ref on non-anchor model rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        _find_record(registry, "nv_rtx_4060")["engine_anchor_ref"] = "real_engine.REFERENCE_GPU_SCORE"
        with pytest.raises(ScoreProvenanceValidationError, match="engine_anchor_ref must be null"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_canonical_name_parity_and_duplicate_fixture_detection(self):
        # Mismatched canonical_model_name rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        _find_record(registry, "nv_rtx_4060")["canonical_model_name"] = "NVIDIA RTX 4060 Renamed"
        with pytest.raises(ScoreProvenanceValidationError, match="does not match canonical fixture name"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # Duplicate model_id inside supplied canonical fixture array rejected (never overwritten)
        registry, cpu_models, gpu_models = self._validated_inputs()
        gpu_models.append(copy.deepcopy(gpu_models[0]))
        with pytest.raises(ScoreProvenanceValidationError, match="Duplicate canonical GPU model_id"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        registry, cpu_models, gpu_models = self._validated_inputs()
        cpu_models.append(copy.deepcopy(cpu_models[0]))
        with pytest.raises(ScoreProvenanceValidationError, match="Duplicate canonical CPU model_id"):
            validate_score_provenance(registry, cpu_models, gpu_models)

    def test_verified_baseline_metric_unit_conflict_url_and_date_consistency(self):
        # 1. Active observation score_metric mismatch rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        obs = _sample_observation("obs_metric_mismatch", 10500, confidence="HIGH")
        obs["score_metric"] = "3DMark Fire Strike Graphics Score"
        rec["observations"] = [obs]
        rec["active_source_record_id"] = "obs_metric_mismatch"
        with pytest.raises(ScoreProvenanceValidationError, match="score_metric"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 2. Active observation score_unit mismatch rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        obs = _sample_observation("obs_unit_mismatch", 10500, confidence="HIGH")
        obs["score_unit"] = "fps"
        rec["observations"] = [obs]
        rec["active_source_record_id"] = "obs_unit_mismatch"
        with pytest.raises(ScoreProvenanceValidationError, match="score_unit"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 3. SINGLE_SOURCE rejected when 2 observations exist
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        rec["reconciliation_rule"] = "explicit_primary_stock_run"
        rec["observations"] = [
            _sample_observation("obs_single_a", 10500, confidence="HIGH"),
            _sample_observation("obs_single_b", 10550, confidence="HIGH"),
        ]
        rec["active_source_record_id"] = "obs_single_a"
        with pytest.raises(ScoreProvenanceValidationError, match="SINGLE_SOURCE"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 4. Multiple consistent observations without reconciliation_rule rejected
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "CONSISTENT"
        rec["reconciliation_rule"] = None
        rec["observations"] = [
            _sample_observation("obs_norec_a", 10500, confidence="HIGH"),
            _sample_observation("obs_norec_b", 10550, confidence="HIGH"),
        ]
        rec["active_source_record_id"] = "obs_norec_a"
        with pytest.raises(ScoreProvenanceValidationError, match="reconciliation_rule"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 5. AMBIGUOUS rejected for VERIFIED_BASELINE
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "AMBIGUOUS"
        rec["observations"] = [_sample_observation("obs_ambig", 10500, confidence="HIGH")]
        rec["active_source_record_id"] = "obs_ambig"
        with pytest.raises(ScoreProvenanceValidationError, match="AMBIGUOUS"):
            validate_score_provenance(registry, cpu_models, gpu_models)

        # 6. Non-HTTP(S) URL rejected and invalid ISO-8601 date rejected
        for bad_url in ("ftp://example.invalid/run", "not-a-url", "https://bad url/run"):
            registry, cpu_models, gpu_models = self._validated_inputs()
            rec = _find_record(registry, "nv_rtx_4060")
            rec["score_status"] = "PROVISIONAL"
            rec["evidence_confidence"] = "MEDIUM"
            rec["evidence_conflict_status"] = "SINGLE_SOURCE"
            rec["limitations"] = "URL validation test."
            rec["observations"] = [_sample_observation("obs_bad_url", 10500, source_url=bad_url)]
            rec["active_source_record_id"] = "obs_bad_url"
            with pytest.raises(ScoreProvenanceValidationError, match="source_url"):
                validate_score_provenance(registry, cpu_models, gpu_models)

        for bad_date in ("Nov 2026", "2026-13-45", "24-11-2026"):
            registry, cpu_models, gpu_models = self._validated_inputs()
            rec = _find_record(registry, "nv_rtx_4060")
            rec["score_status"] = "PROVISIONAL"
            rec["evidence_confidence"] = "MEDIUM"
            rec["evidence_conflict_status"] = "SINGLE_SOURCE"
            rec["limitations"] = "ISO date validation test."
            obs = _sample_observation("obs_bad_date", 10500, retrieval_date=bad_date)
            obs["observation_date"] = bad_date
            rec["observations"] = [obs]
            rec["active_source_record_id"] = "obs_bad_date"
            with pytest.raises(ScoreProvenanceValidationError, match="ISO-8601"):
                validate_score_provenance(registry, cpu_models, gpu_models)

        # Valid ISO-8601 datetime with trailing Z accepted
        registry, cpu_models, gpu_models = self._validated_inputs()
        rec = _find_record(registry, "nv_rtx_4060")
        rec["score_status"] = "VERIFIED_BASELINE"
        rec["evidence_confidence"] = "HIGH"
        rec["score_metric"] = "3DMark Time Spy Graphics Score"
        rec["score_unit"] = "points"
        rec["evidence_conflict_status"] = "SINGLE_SOURCE"
        obs = _sample_observation("obs_iso_dt", 10500, confidence="HIGH", retrieval_date="2026-11-24T15:00:00Z")
        obs["observation_date"] = "2026-11-20T08:30:00+00:00"
        rec["observations"] = [obs]
        rec["active_source_record_id"] = "obs_iso_dt"
        validated = validate_score_provenance(registry, cpu_models, gpu_models)
        assert validated[("GPU", "nv_rtx_4060")]["active_benchmark_source_record_id"] == "obs_iso_dt"


class TestScoreProvenanceDatabaseAndMigrations:
    def test_sqlite_migration_adds_six_nullable_columns_idempotently(self, tmp_path):
        eng = create_engine(
            f"sqlite:///{tmp_path / 'legacy_pre_b2.db'}",
            connect_args={"check_same_thread": False},
        )
        try:
            with eng.begin() as conn:
                conn.execute(
                    text(
                        """
                        CREATE TABLE cpu_model (
                            model_id VARCHAR(50) PRIMARY KEY,
                            name VARCHAR(100) NOT NULL,
                            brand VARCHAR(20) NOT NULL,
                            architecture VARCHAR(50),
                            socket VARCHAR(20) NOT NULL,
                            tdp_watts INTEGER NOT NULL,
                            base_score INTEGER NOT NULL,
                            pcie_gen INTEGER,
                            cores_total INTEGER,
                            threads_total INTEGER,
                            is_reference_only BOOLEAN NOT NULL DEFAULT 0
                        );
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TABLE gpu_model (
                            model_id VARCHAR(50) PRIMARY KEY,
                            name VARCHAR(100) NOT NULL,
                            brand VARCHAR(20) NOT NULL,
                            architecture VARCHAR(50),
                            base_score INTEGER NOT NULL,
                            tdp_watts INTEGER NOT NULL,
                            vram_gb INTEGER NOT NULL,
                            bus_width_bits INTEGER,
                            pcie_gen INTEGER,
                            pcie_lanes INTEGER,
                            power_connector VARCHAR(50),
                            min_pcie_cables INTEGER,
                            chipset_search_term VARCHAR(50),
                            is_reference_only BOOLEAN NOT NULL DEFAULT 0
                        );
                        """
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO cpu_model (model_id, name, brand, socket, tdp_watts, base_score, is_reference_only) "
                        "VALUES ('amd_ryzen_7_7800x3d', 'AMD Ryzen 7 7800X3D', 'AMD', 'AM5', 120, 42000, 0);"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO gpu_model (model_id, name, brand, base_score, tdp_watts, vram_gb, is_reference_only) "
                        "VALUES ('nv_rtx_4070', 'NVIDIA GeForce RTX 4070', 'NVIDIA', 18000, 200, 12, 1);"
                    )
                )

            report1 = app_migrations.run_schema_migrations(eng, raise_on_orphans=True)
            assert report1["dialect"] == "sqlite"

            report2 = app_migrations.run_schema_migrations(eng, raise_on_orphans=True)
            assert report2["rebuilt_tables"] == []
            assert report2["dropped_defaults"] == []

            expected_cols = {
                "score_status",
                "score_confidence",
                "active_benchmark_source_record_id",
            }
            with eng.connect() as conn:
                for tbl in ("cpu_model", "gpu_model"):
                    col_rows = conn.execute(text(f"PRAGMA table_info('{tbl}')")).fetchall()
                    by_name = {r[1]: r for r in col_rows}
                    for cname in expected_cols:
                        assert cname in by_name
                        assert by_name[cname][3] == 0, f"{tbl}.{cname} must be nullable"
                        assert by_name[cname][4] is None, f"{tbl}.{cname} must have no SQL default"
                    assert by_name["base_score"][3] == 1, f"{tbl}.base_score must remain NOT NULL"

                cpu_row = conn.execute(
                    text(
                        "SELECT base_score, score_status, score_confidence, active_benchmark_source_record_id "
                        "FROM cpu_model WHERE model_id='amd_ryzen_7_7800x3d'"
                    )
                ).fetchone()
                assert cpu_row == (42000, None, None, None)

                gpu_row = conn.execute(
                    text(
                        "SELECT base_score, score_status, score_confidence, active_benchmark_source_record_id "
                        "FROM gpu_model WHERE model_id='nv_rtx_4070'"
                    )
                ).fetchone()
                assert gpu_row == (18000, None, None, None)
        finally:
            eng.dispose()

    def test_orm_retains_nullable_provenance_only_on_canonical_tables(self):
        inspector_cpu = {c.name: c for c in models.CPU.__table__.columns}
        inspector_gpu = {c.name: c for c in models.GPU.__table__.columns}
        for col in ("score_status", "score_confidence", "active_benchmark_source_record_id"):
            assert col not in inspector_cpu
            assert col not in inspector_gpu
            assert models.CPUModel.__table__.columns[col].nullable is True
            assert models.CPUModel.__table__.columns[col].default is None
            assert models.CPUModel.__table__.columns[col].server_default is None
            assert models.GPUModel.__table__.columns[col].nullable is True
            assert models.GPUModel.__table__.columns[col].default is None
            assert models.GPUModel.__table__.columns[col].server_default is None

        assert models.CPUModel.__table__.columns["base_score"].nullable is False
        assert models.GPUModel.__table__.columns["base_score"].nullable is False

    def test_postgresql_migration_ddl_and_planner_idempotency(self):
        executed_sql = []

        class _MockConn:
            def execute(self, stmt):
                executed_sql.append(str(stmt))
                return None

        app_migrations._ensure_postgresql_additive_columns(_MockConn())
        for tbl in ("cpu_model", "gpu_model"):
            for col, typ in (
                ("score_status", "VARCHAR(40)"),
                ("score_confidence", "VARCHAR(16)"),
                ("active_benchmark_source_record_id", "VARCHAR(100)"),
            ):
                expected = f"ALTER TABLE {tbl} ADD COLUMN IF NOT EXISTS {col} {typ};"
                assert expected in executed_sql
                assert "DEFAULT" not in expected

        # Accidental server defaults must be stripped by planner and become idempotent on next pass
        accidental_defaults = {
            ("cpu_model", "score_status"): "'LEGACY_UNVERIFIED'::character varying",
            ("gpu_model", "score_confidence"): "'HIGH'::character varying",
        }
        plan1 = app_migrations.plan_postgresql_migrations(
            existing_defaults=accidental_defaults,
            existing_fks={"cpu": [], "gpu": []},
            orphans={"cpu": [], "gpu": []},
        )
        assert "ALTER TABLE cpu_model ALTER COLUMN score_status DROP DEFAULT;" in plan1["statements"]
        assert "ALTER TABLE gpu_model ALTER COLUMN score_confidence DROP DEFAULT;" in plan1["statements"]

        plan2 = app_migrations.plan_postgresql_migrations(
            existing_defaults={("scraped_price", "is_available"): "false"},
            existing_fks={
                "cpu": [{"referred_table": "cpu_model", "constrained_columns": ["model_id"], "referred_columns": ["model_id"]}],
                "gpu": [{"referred_table": "gpu_model", "constrained_columns": ["model_id"], "referred_columns": ["model_id"]}],
            },
            orphans={"cpu": [], "gpu": []},
        )
        assert plan2["statements"] == []

    def test_sqlite_migration_removes_injected_defaults_and_preserves_rows_and_fks(self, tmp_path):
        eng = create_engine(
            f"sqlite:///{tmp_path / 'legacy_injected_defaults.db'}",
            connect_args={"check_same_thread": False},
        )
        enable_sqlite_foreign_keys(eng)
        try:
            with eng.begin() as conn:
                conn.execute(
                    text(
                        """
                        CREATE TABLE cpu_model (
                            model_id VARCHAR(50) PRIMARY KEY,
                            name VARCHAR(100) NOT NULL,
                            brand VARCHAR(20) NOT NULL,
                            architecture VARCHAR(50),
                            socket VARCHAR(20) NOT NULL,
                            tdp_watts INTEGER NOT NULL,
                            base_score INTEGER NOT NULL,
                            pcie_gen INTEGER,
                            cores_total INTEGER,
                            threads_total INTEGER,
                            is_reference_only BOOLEAN NOT NULL DEFAULT 0,
                            score_status VARCHAR(40) DEFAULT 'FAKE_STATUS',
                            score_confidence VARCHAR(16) DEFAULT 'HIGH',
                            active_benchmark_source_record_id VARCHAR(100) DEFAULT 'fake_obs'
                        );
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TABLE gpu_model (
                            model_id VARCHAR(50) PRIMARY KEY,
                            name VARCHAR(100) NOT NULL,
                            brand VARCHAR(20) NOT NULL,
                            architecture VARCHAR(50),
                            base_score INTEGER NOT NULL,
                            tdp_watts INTEGER NOT NULL,
                            vram_gb INTEGER NOT NULL,
                            bus_width_bits INTEGER,
                            pcie_gen INTEGER,
                            pcie_lanes INTEGER,
                            power_connector VARCHAR(50),
                            min_pcie_cables INTEGER,
                            chipset_search_term VARCHAR(50),
                            is_reference_only BOOLEAN NOT NULL DEFAULT 0,
                            score_status VARCHAR(40) DEFAULT 'FAKE_STATUS',
                            score_confidence VARCHAR(16) DEFAULT 'HIGH',
                            active_benchmark_source_record_id VARCHAR(100) DEFAULT 'fake_obs'
                        );
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TABLE cpu (
                            cpu_id VARCHAR(50) PRIMARY KEY,
                            model_id VARCHAR(50) REFERENCES cpu_model(model_id),
                            name VARCHAR(100) NOT NULL,
                            brand VARCHAR(50),
                            socket VARCHAR(20) NOT NULL,
                            tdp_watts INTEGER NOT NULL,
                            base_score INTEGER NOT NULL,
                            pcie_gen INTEGER,
                            is_reference_only BOOLEAN NOT NULL DEFAULT 0,
                            price NUMERIC(7, 2) NOT NULL
                        );
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TABLE gpu (
                            gpu_id VARCHAR(50) PRIMARY KEY,
                            model_id VARCHAR(50) REFERENCES gpu_model(model_id),
                            name VARCHAR(100) NOT NULL,
                            brand VARCHAR(50),
                            chipset_search_term VARCHAR(50),
                            pcie_slot VARCHAR(20) NOT NULL,
                            pcie_lanes INTEGER,
                            tdp_watts INTEGER NOT NULL,
                            base_score INTEGER NOT NULL,
                            vram_gb INTEGER,
                            length_mm INTEGER,
                            fan_count INTEGER,
                            slot_thickness NUMERIC(3, 1),
                            power_connector VARCHAR(20),
                            min_pcie_cables INTEGER,
                            is_legacy BOOLEAN DEFAULT 0,
                            is_reference_only BOOLEAN NOT NULL DEFAULT 0,
                            price NUMERIC(7, 2) NOT NULL
                        );
                        """
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO cpu_model (model_id, name, brand, socket, tdp_watts, base_score, is_reference_only, score_status, score_confidence, active_benchmark_source_record_id) "
                        "VALUES ('amd_ryzen_7_7800x3d', 'AMD Ryzen 7 7800X3D', 'AMD', 'AM5', 120, 42000, 0, 'ENGINE_ANCHOR_UNDOCUMENTED', NULL, NULL);"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO gpu_model (model_id, name, brand, base_score, tdp_watts, vram_gb, is_reference_only, score_status, score_confidence, active_benchmark_source_record_id) "
                        "VALUES ('nv_rtx_4070', 'NVIDIA GeForce RTX 4070', 'NVIDIA', 18000, 200, 12, 1, 'ENGINE_ANCHOR_UNDOCUMENTED', NULL, NULL);"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO cpu (cpu_id, model_id, name, brand, socket, tdp_watts, base_score, is_reference_only, price) "
                        "VALUES ('ryzen_7800X3D', 'amd_ryzen_7_7800x3d', 'AMD Ryzen 7 7800X3D', 'AMD', 'AM5', 120, 42000, 0, 1899.00);"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO gpu (gpu_id, model_id, name, brand, pcie_slot, tdp_watts, base_score, is_reference_only, price) "
                        "VALUES ('rtx_4070_dual', 'nv_rtx_4070', 'NVIDIA GeForce RTX 4070 Reference', 'NVIDIA', 'PCIe_x16', 200, 18000, 1, 2799.00);"
                    )
                )

            report1 = app_migrations.run_schema_migrations(eng, raise_on_orphans=True)
            assert set(report1["rebuilt_tables"]) >= {"cpu_model", "gpu_model"}
            for tbl in ("cpu_model", "gpu_model"):
                for col in ("score_status", "score_confidence", "active_benchmark_source_record_id"):
                    assert (tbl, col) in report1["dropped_defaults"]

            report2 = app_migrations.run_schema_migrations(eng, raise_on_orphans=True)
            assert report2["rebuilt_tables"] == []
            assert report2["dropped_defaults"] == []

            with eng.begin() as conn:
                for tbl in ("cpu_model", "gpu_model"):
                    info = {r[1]: r for r in conn.execute(text(f"PRAGMA table_info('{tbl}')")).fetchall()}
                    for col in ("score_status", "score_confidence", "active_benchmark_source_record_id"):
                        assert info[col][3] == 0, f"{tbl}.{col} must remain nullable"
                        assert info[col][4] is None, f"{tbl}.{col} server default must be removed"
                    assert info["base_score"][3] == 1

                # Raw SQL insert omitting provenance columns must now yield SQL NULL (not old defaults)
                conn.execute(
                    text(
                        "INSERT INTO cpu_model (model_id, name, brand, socket, tdp_watts, base_score, is_reference_only) "
                        "VALUES ('cm_raw_post_mig', 'Raw CPU', 'AMD', 'AM5', 65, 25000, 0);"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO gpu_model (model_id, name, brand, base_score, tdp_watts, vram_gb, is_reference_only) "
                        "VALUES ('gm_raw_post_mig', 'Raw GPU', 'NVIDIA', 10500, 115, 8, 0);"
                    )
                )
                assert conn.execute(
                    text(
                        "SELECT score_status, score_confidence, active_benchmark_source_record_id "
                        "FROM cpu_model WHERE model_id='cm_raw_post_mig'"
                    )
                ).fetchone() == (None, None, None)
                assert conn.execute(
                    text(
                        "SELECT score_status, score_confidence, active_benchmark_source_record_id "
                        "FROM gpu_model WHERE model_id='gm_raw_post_mig'"
                    )
                ).fetchone() == (None, None, None)

                # Pre-existing row data & child FKs preserved intact
                assert conn.execute(
                    text("SELECT base_score, score_status FROM cpu_model WHERE model_id='amd_ryzen_7_7800x3d'")
                ).fetchone() == (42000, "ENGINE_ANCHOR_UNDOCUMENTED")
                assert conn.execute(
                    text("SELECT base_score, score_status FROM gpu_model WHERE model_id='nv_rtx_4070'")
                ).fetchone() == (18000, "ENGINE_ANCHOR_UNDOCUMENTED")
                assert conn.execute(text("SELECT model_id FROM cpu WHERE cpu_id='ryzen_7800X3D'")).scalar() == "amd_ryzen_7_7800x3d"
                assert conn.execute(text("SELECT model_id FROM gpu WHERE gpu_id='rtx_4070_dual'")).scalar() == "nv_rtx_4070"
                assert conn.execute(text("PRAGMA foreign_key_check;")).fetchall() == []
        finally:
            eng.dispose()


class TestProvenanceSeedingBehaviour:
    def test_valid_registry_populates_canonical_metadata_without_altering_base_score(self, tmp_path):
        eng, _Session, db = _make_seeded_temp_db(tmp_path)
        try:
            cpu_expected = {m["model_id"]: m["base_score"] for m in _load_fixture_json("cpu_models.json")}
            gpu_expected = {m["model_id"]: m["base_score"] for m in _load_fixture_json("gpu_models.json")}

            cpus = db.query(models.CPUModel).all()
            gpus = db.query(models.GPUModel).all()
            assert len(cpus) == 29
            assert len(gpus) == 23

            for row in cpus:
                assert row.base_score == cpu_expected[row.model_id]
                assert row.active_benchmark_source_record_id is None
                exp_status, exp_conf = STAGE3B_ALL_CPU_EXPECTED[row.model_id]
                assert row.score_status == exp_status
                assert row.score_confidence == exp_conf

            for row in gpus:
                assert row.base_score == gpu_expected[row.model_id]
                assert row.active_benchmark_source_record_id is None
                exp_status, exp_conf = STAGE3A_ALL_GPU_EXPECTED.get(
                    row.model_id,
                    ("LEGACY_UNVERIFIED", None),
                )
                assert row.score_status == exp_status
                assert row.score_confidence == exp_conf
        finally:
            db.close()
            eng.dispose()

    def test_invalid_registry_prevents_partial_updates_and_clean_wipe(self, tmp_path):
        db_dir = tmp_path / "db"
        db_dir.mkdir()
        eng, _Session, db = _make_seeded_temp_db(db_dir)
        try:
            bad_dir = tmp_path / "bad_fixtures"
            shutil.copytree(DATA_DIR, bad_dir, ignore=shutil.ignore_patterns("__pycache__"))

            bad_reg = load_score_provenance_file(bad_dir / PROVENANCE_FILENAME)
            _find_record(bad_reg, "nv_rtx_4060")["current_base_score"] = 99999
            (bad_dir / PROVENANCE_FILENAME).write_text(json.dumps(bad_reg), encoding="utf-8")

            for clean_flag in (False, True):
                with pytest.raises(HTTPException) as exc_info:
                    app_main._seed_database_from_dir(db, bad_dir, clean=clean_flag)
                assert exc_info.value.status_code == 422

            assert db.query(models.CPUModel).count() == 29
            assert db.query(models.GPUModel).count() == 23
            rtx4060 = db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4060").first()
            assert rtx4060.base_score == 10500
            assert rtx4060.score_status == "PROVISIONAL"
            assert rtx4060.score_confidence == "MEDIUM"
        finally:
            db.close()
            eng.dispose()

    def test_missing_registry_leaves_new_rows_null_and_preserves_existing_metadata(self, tmp_path):
        no_prov_dir = tmp_path / "no_prov_fixtures"
        shutil.copytree(
            DATA_DIR,
            no_prov_dir,
            ignore=shutil.ignore_patterns(PROVENANCE_FILENAME, "__pycache__"),
        )
        assert not (no_prov_dir / PROVENANCE_FILENAME).exists()

        eng, _Session, db = _make_seeded_temp_db(tmp_path, fixture_dir=no_prov_dir, clean=True)
        try:
            rtx4070 = db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4070").first()
            assert rtx4070.score_status is None
            assert rtx4070.score_confidence is None
            assert rtx4070.active_benchmark_source_record_id is None
            assert rtx4070.base_score == 18000

            # Now seed WITH valid provenance registry, mutate a row's provenance metadata, then re-seed WITHOUT registry (clean=False)
            app_main._seed_database_from_dir(db, DATA_DIR, clean=False)
            rtx3060 = db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_3060_12gb").first()
            assert rtx3060.score_status == "PROVISIONAL"
            rtx3060.score_status = "PROVISIONAL"
            rtx3060.score_confidence = "LOW"
            rtx3060.active_benchmark_source_record_id = "obs_test_preserve_01"
            db.commit()

            app_main._seed_database_from_dir(db, no_prov_dir, clean=False)
            db.refresh(rtx3060)
            db.refresh(rtx4070)
            assert rtx3060.score_status == "PROVISIONAL"
            assert rtx3060.score_confidence == "LOW"
            assert rtx3060.active_benchmark_source_record_id == "obs_test_preserve_01"
            assert rtx3060.base_score == 8700
            assert rtx4070.score_status == "PROVISIONAL"
            assert rtx4070.score_confidence == "MEDIUM"
            assert rtx4070.base_score == 18000
        finally:
            db.close()
            eng.dispose()

    def test_provenance_only_seeding_updates_existing_rows_without_altering_specs(self, tmp_path):
        no_prov_dir = tmp_path / "initial_no_prov"
        shutil.copytree(
            DATA_DIR,
            no_prov_dir,
            ignore=shutil.ignore_patterns(PROVENANCE_FILENAME, "__pycache__"),
        )
        prov_only_dir = tmp_path / "prov_only"
        prov_only_dir.mkdir()
        shutil.copy2(DATA_DIR / PROVENANCE_FILENAME, prov_only_dir / PROVENANCE_FILENAME)

        eng, _Session, db = _make_seeded_temp_db(tmp_path, fixture_dir=no_prov_dir, clean=True)
        try:
            # Verify initial NULL state and capture unrelated field + base_score baseline
            before_cpu = {
                r.model_id: (r.name, r.architecture, r.tdp_watts, r.base_score)
                for r in db.query(models.CPUModel).all()
            }
            before_gpu = {
                r.model_id: (r.name, r.architecture, r.vram_gb, r.base_score)
                for r in db.query(models.GPUModel).all()
            }
            assert db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4070").first().score_status is None

            result = app_main._seed_database_from_dir(db, prov_only_dir, clean=False)
            assert result["counts"]["score_provenance"] == 52

            db.expire_all()
            for row in db.query(models.CPUModel).all():
                assert (row.name, row.architecture, row.tdp_watts, row.base_score) == before_cpu[row.model_id]
                exp_status, exp_conf = STAGE3B_ALL_CPU_EXPECTED[row.model_id]
                assert row.score_status == exp_status
                assert row.score_confidence == exp_conf
                assert row.active_benchmark_source_record_id is None

            for row in db.query(models.GPUModel).all():
                assert (row.name, row.architecture, row.vram_gb, row.base_score) == before_gpu[row.model_id]
                exp_status, exp_conf = STAGE3A_ALL_GPU_EXPECTED.get(
                    row.model_id,
                    ("LEGACY_UNVERIFIED", None),
                )
                assert row.score_status == exp_status
                assert row.score_confidence == exp_conf
                assert row.active_benchmark_source_record_id is None
        finally:
            db.close()
            eng.dispose()

    def test_partial_fixture_with_provenance_cpu_only_and_gpu_only(self, tmp_path):
        no_prov_dir = tmp_path / "initial_no_prov"
        shutil.copytree(
            DATA_DIR,
            no_prov_dir,
            ignore=shutil.ignore_patterns(PROVENANCE_FILENAME, "__pycache__"),
        )
        eng, _Session, db = _make_seeded_temp_db(tmp_path, fixture_dir=no_prov_dir, clean=True)
        try:
            # Case 1: cpu_models.json + benchmark_score_provenance.v1.json (CPU fixture only)
            cpu_only_dir = tmp_path / "cpu_only"
            cpu_only_dir.mkdir()
            shutil.copy2(DATA_DIR / "cpu_models.json", cpu_only_dir / "cpu_models.json")
            shutil.copy2(DATA_DIR / PROVENANCE_FILENAME, cpu_only_dir / PROVENANCE_FILENAME)

            app_main._seed_database_from_dir(db, cpu_only_dir, clean=False)
            db.expire_all()
            cpu_anchor = db.query(models.CPUModel).filter(models.CPUModel.model_id == "amd_ryzen_7_7800x3d").first()
            gpu_anchor = db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4070").first()
            assert cpu_anchor.score_status == "PROVISIONAL"
            assert cpu_anchor.score_confidence == "HIGH"
            assert cpu_anchor.base_score == 42000
            assert gpu_anchor.score_status == "PROVISIONAL"
            assert gpu_anchor.score_confidence == "MEDIUM"
            assert gpu_anchor.base_score == 18000

            # Reset metadata back to NULL, then test Case 2: gpu_models.json + registry (GPU fixture only)
            for cls in (models.CPUModel, models.GPUModel):
                db.query(cls).update(
                    {
                        cls.score_status: None,
                        cls.score_confidence: None,
                        cls.active_benchmark_source_record_id: None,
                    }
                )
            db.commit()

            gpu_only_dir = tmp_path / "gpu_only"
            gpu_only_dir.mkdir()
            shutil.copy2(DATA_DIR / "gpu_models.json", gpu_only_dir / "gpu_models.json")
            shutil.copy2(DATA_DIR / PROVENANCE_FILENAME, gpu_only_dir / PROVENANCE_FILENAME)

            app_main._seed_database_from_dir(db, gpu_only_dir, clean=False)
            db.expire_all()
            assert db.query(models.CPUModel).filter(models.CPUModel.model_id == "amd_ryzen_7_7800x3d").first().score_status == "PROVISIONAL"
            assert db.query(models.CPUModel).filter(models.CPUModel.model_id == "intel_i5_12400f").first().score_status == "PROVISIONAL"
            assert db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4070").first().score_status == "PROVISIONAL"
            assert db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4060").first().score_status == "PROVISIONAL"
            assert db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_3060_12gb").first().score_status == "PROVISIONAL"
        finally:
            db.close()
            eng.dispose()

    def test_partial_and_registry_only_invalid_or_missing_db_record_raises_without_partial_writes(self, tmp_path):
        eng, _Session, db = _make_seeded_temp_db(tmp_path)
        try:
            # Mutate one row's status to a marker to verify zero partial writes on failure
            target_cpu = db.query(models.CPUModel).filter(models.CPUModel.model_id == "intel_i5_12400f").first()
            target_cpu.score_status = "LEGACY_UNVERIFIED"
            db.commit()

            # 1. Invalid registry in provenance-only directory -> 422, no partial updates
            bad_prov_only = tmp_path / "bad_prov_only"
            bad_prov_only.mkdir()
            bad_reg = copy.deepcopy(load_score_provenance_file(DATA_DIR / PROVENANCE_FILENAME))
            _find_record(bad_reg, "nv_rtx_4060")["score_status"] = "VERIFIED_BASELINE"
            (bad_prov_only / PROVENANCE_FILENAME).write_text(json.dumps(bad_reg), encoding="utf-8")

            with pytest.raises(HTTPException) as exc_bad:
                app_main._seed_database_from_dir(db, bad_prov_only, clean=False)
            assert exc_bad.value.status_code == 422
            assert db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4060").first().score_status == "PROVISIONAL"

            # 2. Registry present, but a canonical GPU record is missing from DB -> clear 422 error
            db.query(models.GPU).filter(models.GPU.model_id == "nv_rtx_4060").delete()
            db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4060").delete()
            db.commit()

            prov_only_dir = tmp_path / "valid_prov_only"
            prov_only_dir.mkdir()
            shutil.copy2(DATA_DIR / PROVENANCE_FILENAME, prov_only_dir / PROVENANCE_FILENAME)

            with pytest.raises(HTTPException) as exc_missing:
                app_main._seed_database_from_dir(db, prov_only_dir, clean=False)
            assert exc_missing.value.status_code == 422
            assert "nv_rtx_4060" in str(exc_missing.value.detail)
        finally:
            db.close()
            eng.dispose()


class TestScoreProvenanceAPICompatibilityAndInvariance:
    def test_canonical_endpoints_expose_provenance_and_retail_endpoints_unchanged(self, tmp_path):
        eng, _Session, db = _make_seeded_temp_db(tmp_path)
        try:
            cpu_models_resp = app_main.get_cpu_models(db=db)
            gpu_models_resp = app_main.get_gpu_models(db=db)
            assert len(cpu_models_resp) == 29
            assert len(gpu_models_resp) == 23

            anchor_cpu = app_main.get_cpu_model_by_id("amd_ryzen_7_7800x3d", db=db)
            assert isinstance(anchor_cpu, schemas.CPUModelResponse)
            assert anchor_cpu.base_score == 42000
            assert anchor_cpu.score_status == "PROVISIONAL"
            assert anchor_cpu.score_confidence == "HIGH"
            assert anchor_cpu.active_benchmark_source_record_id is None

            stage3b_cpu = app_main.get_cpu_model_by_id("intel_i5_12400f", db=db)
            assert stage3b_cpu.base_score == 19500
            assert stage3b_cpu.score_status == "PROVISIONAL"
            assert stage3b_cpu.score_confidence == "HIGH"
            assert stage3b_cpu.active_benchmark_source_record_id is None

            anchor_gpu = app_main.get_gpu_model_by_id("nv_rtx_4070", db=db)
            assert isinstance(anchor_gpu, schemas.GPUModelResponse)
            assert anchor_gpu.base_score == 18000
            assert anchor_gpu.score_status == "PROVISIONAL"
            assert anchor_gpu.score_confidence == "MEDIUM"
            assert anchor_gpu.active_benchmark_source_record_id is None

            prov_gpu = app_main.get_gpu_model_by_id("nv_rtx_4060", db=db)
            assert prov_gpu.base_score == 10500
            assert prov_gpu.score_status == "PROVISIONAL"
            assert prov_gpu.score_confidence == "MEDIUM"
            assert prov_gpu.active_benchmark_source_record_id is None

            stage3a_gpu = app_main.get_gpu_model_by_id("nv_rtx_3060_12gb", db=db)
            assert stage3a_gpu.base_score == 8700
            assert stage3a_gpu.score_status == "PROVISIONAL"
            assert stage3a_gpu.score_confidence == "MEDIUM"

            # Product endpoints keep existing `score_source` resolution contract and exclude new provenance fields
            cpus_resp = app_main.get_cpus(db=db)
            gpus_resp = app_main.get_gpus(db=db)
            assert cpus_resp
            assert gpus_resp
            assert all(item["score_source"] == "canonical" for item in cpus_resp)
            assert all(item["score_source"] == "canonical" for item in gpus_resp)
            assert "score_status" not in schemas.CPUProductResponse.model_fields
            assert "score_status" not in schemas.GPUProductResponse.model_fields

            # Engine math completely unchanged for anchor pair
            sim = calculate_heuristic_performance(
                gpu_score=anchor_gpu.base_score,
                cpu_score=anchor_cpu.base_score,
                cpu_tdp=anchor_cpu.tdp_watts,
                gpu_tdp=anchor_gpu.tdp_watts,
                cooler_max_tdp=220,
                case_airflow_coef=1.0,
                game_name="Cyberpunk 2077",
                resolution="1080p",
                gpu_vram_gb=anchor_gpu.vram_gb,
            )
            assert sim["predicted_fps"] > 0
            assert sim["telemetry"]["inputs"]["gpu_score"] == 18000
            assert sim["telemetry"]["inputs"]["cpu_score"] == 42000
        finally:
            db.close()
            eng.dispose()

    def test_provenance_registry_endpoint_exposes_live_db_parity_and_observations(self, tmp_path):
        eng, _Session, db = _make_seeded_temp_db(tmp_path)
        try:
            payload = app_main.get_provenance_registry(db=db)
            assert payload["schema_version"] == "1.0.0"
            assert payload["artifact_id"] == "benchmark_score_provenance.v1"

            summary = payload["summary"]
            assert summary["total_models"] == 52
            assert summary["cpu_count"] == 29
            assert summary["gpu_count"] == 23
            assert summary["total_observations"] == 168
            assert summary["status_counts"] == {
                "PROVISIONAL": 52,
                "ENGINE_ANCHOR_UNDOCUMENTED": 0,
                "LEGACY_UNVERIFIED": 0,
                "VERIFIED_BASELINE": 0,
            }
            assert summary["qualification_counts"] == {
                "ELIGIBLE_CANDIDATE": 37,
                "CONDITIONALLY_ELIGIBLE": 122,
                "OBSERVATION_ONLY": 9,
            }
            assert summary["db_total_models"] == 52
            assert summary["db_synced_models"] == 52
            assert summary["db_out_of_sync_models"] == 0

            rec_map = {(r["hardware_category"], r["canonical_model_id"]): r for r in payload["records"]}
            rtx5080 = rec_map[("GPU", "nv_rtx_5080")]
            assert rtx5080["current_base_score"] == 32223
            assert rtx5080["db_present"] is True
            assert rtx5080["db_base_score"] == 32223
            assert rtx5080["db_score_status"] == "PROVISIONAL"
            assert rtx5080["db_score_confidence"] == "HIGH"
            assert rtx5080["db_in_sync"] is True
            assert len(rtx5080["observations"]) == 4

            # Mutate live DB row only to verify read-only endpoint exposes DB-vs-registry divergence cleanly
            row_5080 = db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_5080").first()
            row_5080.base_score = 36000
            row_5080.score_confidence = "MEDIUM"
            db.commit()

            drift_payload = app_main.get_provenance_registry(db=db)
            assert drift_payload["summary"]["db_synced_models"] == 51
            assert drift_payload["summary"]["db_out_of_sync_models"] == 1
            drift_rec = next(r for r in drift_payload["records"] if r["canonical_model_id"] == "nv_rtx_5080")
            assert drift_rec["current_base_score"] == 32223
            assert drift_rec["db_base_score"] == 36000
            assert drift_rec["db_in_sync"] is False
        finally:
            db.close()
            eng.dispose()
