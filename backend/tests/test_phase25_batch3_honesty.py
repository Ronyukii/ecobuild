"""
backend/tests/test_phase25_batch3_honesty.py

Targeted backend tests for Phase 2.5 Batch 3 honesty remediation:
- /optimize exposes full `compatibility.checks` and removes obsolete Knapsack labels
- /export/bom does not fabricate default temps/stability/VRAM when telemetry keys are omitted
"""

import json
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("SQLALCHEMY_DATABASE_URL", "sqlite:///:memory:")

from app import main as app_main
from app import models


@pytest.fixture
def mem_db():
    mem_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=mem_engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=mem_engine)
    db = Session()
    try:
        app_main.seed_database_from_fixtures(clean=False, db=db)
        yield db
    finally:
        db.close()
        mem_engine.dispose()


def test_optimize_returns_compatibility_checks_and_no_knapsack_claim(mem_db):
    req = app_main.OptimizeRequest(budget=4000, resolution="1080p", ambient_temp=30.0)
    res = app_main.optimize_build_configuration(request=req, db=mem_db)

    compat = res["compatibility"]
    assert compat["overall_status"] in {"COMPATIBLE", "WARNING", "UNVERIFIED", "INCOMPATIBLE"}
    assert isinstance(compat.get("checks"), list)
    assert len(compat["checks"]) == compat["counts"]["total"]
    assert compat["counts"]["total"] >= 16
    assert "knapsack" not in (app_main.optimize_build_configuration.__doc__ or "").lower()
    exec_mode = res["optimizer_telemetry"]["execution_mode"]
    assert "knapsack" not in exec_mode.lower()
    assert exec_mode == "Budget-Driven Branch-and-Bound"


def test_export_bom_omits_fabricated_telemetry_defaults_when_missing(mem_db, monkeypatch):
    def minimal_engine(**kwargs):
        return {
            "predicted_fps": 70,
            "fps_1pct_low": 55,
            "bottleneck_detected": False,
            "bottleneck_severity_pct": 0.0,
            "telemetry": {
                "inputs": {},
                "pipeline_latencies_ms": {},
                "active_penalties": {},
                "final_outputs": {},
                "thermal_assumptions": {},
            },
        }

    monkeypatch.setattr(app_main, "calculate_heuristic_performance", minimal_engine)

    req = app_main.SimulationRequest(
        cpu_id="i5_12400F",
        mobo_id="b660m_ds3h",
        gpu_id="rtx_4060_twin",
        cooler_id="assassin_x120",
        case_id="matx_mesh",
        ram_id="ddr4_16gb",
        psu_id="psu_650w",
        storage_id="ssd_1tb",
        game_name="Cyberpunk 2077",
        resolution="1080p",
        ambient_temp=30.0,
    )
    response = app_main.export_bill_of_materials(request=req, db=mem_db)
    payload = json.loads(response.body.decode("utf-8"))
    tel = payload["system_telemetry"]

    assert tel["frametime_stability_pct"] is None
    assert tel["operating_temp_c"] is None
    assert tel["cpu_temp_c"] is None
    assert tel["gpu_temp_c"] is None
    assert tel["thermal_status"] is None
    assert tel["vram_status"] is None
