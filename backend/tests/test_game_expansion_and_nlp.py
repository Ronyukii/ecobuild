"""
backend/tests/test_game_expansion_and_nlp.py — Regression tests for 15-game
simulation expansion, multi-resolution scaling, and diverse casual NLP parsing.
"""

from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import models
from app.catalog_seeder import _seed_database_from_dir
from app.database import Base
from app.main import (
    OptimizeRequest,
    SimulationRequest,
    optimize_build_configuration,
    simulate_build_configuration,
)
from app.prompt_parser import parse_user_build_prompt
from app.real_engine import CORE_CALIBRATED_GAMES, GAME_PROFILES, SUPPORTED_RESOLUTIONS


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def mem_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    _seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=True)
    yield db
    db.close()


def test_expanded_game_library_and_simulation_telemetry(mem_db):
    assert len(GAME_PROFILES) == 15
    assert set(CORE_CALIBRATED_GAMES).issubset(GAME_PROFILES.keys())

    req = SimulationRequest(
        cpu_id="i5_12400F",
        mobo_id="b660m_ds3h",
        gpu_id="rtx_4060_twin",
        cooler_id="air_ag400",
        case_id="atx_mesh",
        ram_id="ddr4_16gb",
        psu_id="psu_550w",
        storage_id="ssd_500gb",
        game_name="Black Myth: Wukong",
        resolution="1080p",
        ambient_temp=30.0,
    )
    res = simulate_build_configuration(req, db=mem_db)

    assert res["predicted_fps"] > 0
    assert res["fps_1pct_low"] > 0
    assert set(res["resolution_scaling"].keys()) == set(SUPPORTED_RESOLUTIONS)
    assert (
        res["resolution_scaling"]["1080p"]["predicted_fps"]
        >= res["resolution_scaling"]["1440p"]["predicted_fps"]
        >= res["resolution_scaling"]["4K"]["predicted_fps"]
    )
    assert len(res["all_games_performance"]) == len(GAME_PROFILES)
    by_game = {entry["game"]: entry for entry in res["all_games_performance"]}
    assert set(by_game.keys()) == set(GAME_PROFILES.keys())
    assert by_game["Cyberpunk 2077"]["calibration_status"] == "calibrated_core"
    assert by_game["Black Myth: Wukong"]["calibration_status"] == "reviewer_anchored"


def test_diverse_lazy_nlp_prompt_parsing(mem_db):
    cpus = mem_db.query(models.CPU).filter(models.CPU.is_reference_only == False).all()
    gpus = mem_db.query(models.GPU).filter(models.GPU.is_reference_only == False).all()
    gpu_models = {m.model_id: m for m in mem_db.query(models.GPUModel).all()}
    cpu_models = {m.model_id: m for m in mem_db.query(models.CPUModel).all()}

    cases = [
        ("12400f", {"cpu": "i5_12400F"}),
        ("12400", {"cpu": "i5_12400F"}),
        ("r5 5600", {"cpu": "ryzen_5600"}),
        ("r7 7800 x3d", {"cpu": "ryzen_7800X3D"}),
        ("12400f 4060 3.5k", {"cpu": "i5_12400F", "gpu_mid": "nv_rtx_4060", "budget": 3500.0}),
        ("r5 7500 4070s 1440p wukong", {"cpu": "ryzen_7500F", "gpu_mid": "nv_rtx_4070_super", "res": "1440p", "game": "Black Myth: Wukong"}),
        ("bajet 4k valo compact itx 1tb", {"budget": 4000.0, "game": "Valorant", "ff": "ITX", "storage": 1000}),
        ("4k gaming 5070ti 32gb ram", {"budget": None, "res": "4K", "gpu_mid": "nv_rtx_5070_ti", "ram": 32}),
        ("all amd 1440p apex under RM 5000", {"brand_cpu": "amd", "brand_gpu": "amd", "res": "1440p", "game": "Apex Legends", "budget": 5000.0}),
    ]

    for prompt, expect in cases:
        parsed = parse_user_build_prompt(prompt, cpus, gpus, gpu_models=gpu_models, cpu_models=cpu_models)
        if "cpu" in expect:
            assert parsed["pinned_cpu"] is not None, f"No CPU matched for '{prompt}'"
            assert parsed["pinned_cpu"].cpu_id == expect["cpu"]
        if "gpu_mid" in expect:
            assert parsed["pinned_gpu_model_id"] == expect["gpu_mid"], f"GPU mismatch for '{prompt}'"
        if "budget" in expect:
            assert parsed["extracted_budget"] == expect["budget"], f"Budget mismatch for '{prompt}'"
        if "res" in expect:
            assert parsed["extracted_resolution"] == expect["res"], f"Res mismatch for '{prompt}'"
        if "game" in expect:
            assert parsed["extracted_game"] == expect["game"], f"Game mismatch for '{prompt}'"
        if "ff" in expect:
            assert parsed["form_factor_pref"] == expect["ff"]
        if "storage" in expect:
            assert parsed["storage_capacity_gb"] == expect["storage"]
        if "ram" in expect:
            assert parsed["ram_capacity_gb"] == expect["ram"]
        if "brand_cpu" in expect:
            assert parsed["brand_cpu"] == expect["brand_cpu"]
        if "brand_gpu" in expect:
            assert parsed["brand_gpu"] == expect["brand_gpu"]


def test_optimize_end_to_end_with_lazy_prompt(mem_db):
    res = optimize_build_configuration(OptimizeRequest(prompt="12400f 4060 3.5k"), db=mem_db)
    assert res["cpu"].cpu_id == "i5_12400F"
    assert res["gpu"].model_id == "nv_rtx_4060"
    assert res["total_price_rm"] <= 3500.0
    assert len(res["catalog_game_fps"]) == len(GAME_PROFILES)
    assert res["compatibility"]["is_compatible"] is True
