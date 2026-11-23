"""
backend/tests/test_phase25_batch4_contracts.py

Phase 2.5 Batch 4A & 4B Regression Suite:
- Batch 4A (AMB-16):
  - Catalog-driven RAM Pareto selection without magic 35mm filter (40mm cooler + 38mm/44mm RAM)
  - Explicit NVMe absence handling (recognized SATA fallback disclosed vs invalid storage 422)
  - Separated optimizer pruning telemetry counters
  - Warning & fallback disclosure in optimizer selection rationales
  - Final compatibility gate enforcement and zero ORM attribute mutation
- Batch 4B (AMB-12 + non-security AMB-17):
  - Explicit Pydantic v2 response schemas on OpenAPI and live ASGI endpoints
  - Nullable spec preservation without coercion
  - Unified pricing metadata & compatibility envelopes across catalog, /optimize, and /export/bom
  - Consistent HTTP 404 on missing components across /simulate, /compare-groundup, and /export/bom
  - HTTP 422 structured infeasibility on /optimize
  - Logging replacement (no print calls in main.py) and honest /analytics/visit error propagation
"""

import asyncio
import os
import sys
from pathlib import Path
from typing import Type

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("SQLALCHEMY_DATABASE_URL", "sqlite:///:memory:")

from app import main as app_main
from app import models, schemas


def _create_seeded_sqlite_db(db_path: Path):
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = Session()
    app_main._seed_database_from_dir(db, app_main.DATA_DIR, clean=True)
    return eng, Session, db


def _minimal_component_set(
    *,
    ram_rows=None,
    storage_rows=None,
    cooler_row=None,
    mobo_row=None,
    psu_row=None,
    case_row=None,
):
    """Creates a minimal, self-contained catalog for deterministic optimizer unit tests."""
    cpu_model = models.CPUModel(
        model_id="cm_test_am5",
        name="Test Ryzen 5",
        brand="AMD",
        architecture="Zen 4",
        socket="AM5",
        tdp_watts=65,
        base_score=25000,
        pcie_gen=5,
        is_reference_only=False,
    )
    gpu_model = models.GPUModel(
        model_id="gm_test_4060",
        name="Test RTX 4060",
        brand="NVIDIA",
        architecture="Ada Lovelace",
        base_score=11000,
        tdp_watts=115,
        vram_gb=8,
        pcie_gen=4,
        pcie_lanes=8,
        power_connector="8-pin",
        min_pcie_cables=1,
        is_reference_only=False,
    )
    cpu = models.CPU(
        cpu_id="cpu_test_r5",
        model_id="cm_test_am5",
        name="Test Ryzen 5",
        brand="AMD",
        socket="AM5",
        tdp_watts=65,
        base_score=25000,
        pcie_gen=5,
        is_reference_only=False,
        price=600.0,
    )
    gpu = models.GPU(
        gpu_id="gpu_test_4060",
        model_id="gm_test_4060",
        name="Test RTX 4060 Dual",
        brand="TestAIB",
        pcie_slot="PCIe_x16",
        pcie_lanes=16,
        tdp_watts=115,
        base_score=11000,
        vram_gb=8,
        length_mm=220,
        fan_count=2,
        slot_thickness=2.0,
        power_connector="8-pin",
        min_pcie_cables=1,
        is_reference_only=False,
        price=1200.0,
    )
    mobo = mobo_row or models.Motherboard(
        mobo_id="mobo_test_b650",
        name="Test B650M",
        socket="AM5",
        form_factor="MATX",
        ram_type="DDR5",
        has_usb_c_header=True,
        max_recommended_cpu_tdp=160,
        vrm_heatsink=True,
        pcie_gen=4,
        m2_slots_count=2,
        price=450.0,
    )
    cooler = cooler_row or models.Cooler(
        cooler_id="cooler_test_40mm",
        name="Test Tower 40mm Clearance",
        socket_list="AM5",
        max_tdp=180,
        type="Air",
        height_mm=150,
        rad_size_mm=None,
        max_ram_clearance_mm=40,
        price=120.0,
    )
    case = case_row or models.Case(
        case_id="case_test_matx",
        name="Test Compact MATX",
        form_factor="MATX",
        airflow_coef=1.05,
        supported_psu_form_factors="ATX",
        max_psu_len_mm=180,
        max_gpu_slots=3.0,
        max_gpu_len_mm=320,
        max_cooler_height_mm=165,
        max_radiator_mm=240,
        has_front_usb_c=True,
        price=200.0,
    )
    psu = psu_row or models.PSU(
        psu_id="psu_test_550w",
        name="Test 550W Bronze",
        wattage=550,
        efficiency="80+ Bronze",
        form_factor="ATX",
        length_mm=140,
        has_12vhpwr=False,
        atx_version="ATX 2.0",
        pcie_8pin_count=2,
        price=220.0,
    )
    rams = ram_rows or [
        models.RAM(
            ram_id="ram_44mm_cheaper",
            name="Tall 32GB RGB 44mm",
            ram_type="DDR5",
            capacity_gb=32,
            speed_mhz=6000,
            height_mm=44,
            channels=2,
            price=250.0,
        ),
        models.RAM(
            ram_id="ram_38mm_valid",
            name="Medium 32GB 38mm",
            ram_type="DDR5",
            capacity_gb=32,
            speed_mhz=6000,
            height_mm=38,
            channels=2,
            price=310.0,
        ),
    ]
    storages = (
        storage_rows
        if storage_rows is not None
        else [
            models.Storage(
                storage_id="ssd_test_nvme",
                name="Test 1TB NVMe M.2",
                type="NVMe_M2",
                capacity_gb=1000,
                price=250.0,
            )
        ]
    )
    return [cpu_model, gpu_model, cpu, gpu, mobo, cooler, case, psu, *rams, *storages]


# ==============================================================================
# BATCH 4A: OPTIMIZER CORRECTNESS & TELEMETRY REGRESSION TESTS
# ==============================================================================
class TestBatch4OptimizerCorrectness:
    def test_ram_pareto_retains_38mm_kit_for_40mm_cooler_without_35mm_cutoff(self, tmp_path):
        db_path = tmp_path / "ram_pareto.db"
        eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        db = Session()
        try:
            # 44mm kit is cheaper (RM 250) than 38mm kit (RM 310), and cooler allows 40mm max.
            # Old magic <= 35mm logic discarded 38mm and failed; Pareto frontier must preserve 38mm.
            db.add_all(_minimal_component_set())
            db.commit()

            res = app_main.optimize_build_configuration(
                app_main.OptimizeRequest(budget=4000, resolution="1080p"),
                db=db,
            )
            assert res["ram"].ram_id == "ram_38mm_valid"
            assert res["ram"].height_mm == 38
            assert res["compatibility"]["is_compatible"] is True
        finally:
            db.close()
            eng.dispose()

    def test_no_nvme_uses_disclosed_sata_fallback_and_never_labels_nvme(self, tmp_path):
        db_path = tmp_path / "sata_fallback.db"
        eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        db = Session()
        try:
            sata_only = [
                models.Storage(
                    storage_id="ssd_sata_500",
                    name="Kingston A400 480GB SATA SSD",
                    type="SATA_SSD",
                    capacity_gb=480,
                    price=140.0,
                )
            ]
            db.add_all(_minimal_component_set(storage_rows=sata_only))
            db.commit()

            res = app_main.optimize_build_configuration(
                app_main.OptimizeRequest(budget=4000, resolution="1080p"),
                db=db,
            )
            st_meta = res["optimizer_telemetry"]["storage_selection"]
            assert st_meta["nvme_storage_available"] is False
            assert st_meta["non_nvme_storage_available"] is True
            assert st_meta["used_non_nvme_fallback"] is True
            assert st_meta["selected_storage_type"] == "SATA_SSD"
            assert res["storage"].storage_id == "ssd_sata_500"

            st_rationale = res["optimizer_telemetry"]["selection_rationales"]["storage"].lower()
            assert "no nvme_m2 drive" in st_rationale
            assert "sata port" in st_rationale
            assert any("no nvme_m2" in d.lower() for d in res["optimizer_telemetry"]["assumptions_and_disclosures"])
        finally:
            db.close()
            eng.dispose()

    def test_zero_m2_mobo_with_nvme_and_sata_in_catalog_discloses_m2_constraint_honestly(self, tmp_path):
        db_path = tmp_path / "zero_m2_with_nvme_and_sata.db"
        eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        db = Session()
        try:
            mobo_no_m2 = models.Motherboard(
                mobo_id="mobo_zero_m2_sata",
                name="Legacy Board Zero M2",
                socket="AM5",
                form_factor="MATX",
                ram_type="DDR5",
                has_usb_c_header=True,
                max_recommended_cpu_tdp=160,
                vrm_heatsink=True,
                pcie_gen=4,
                m2_slots_count=0,
                price=450.0,
            )
            mixed_storages = [
                models.Storage(
                    storage_id="ssd_test_nvme",
                    name="Test 1TB NVMe M.2",
                    type="NVMe_M2",
                    capacity_gb=1000,
                    price=250.0,
                ),
                models.Storage(
                    storage_id="ssd_sata_500",
                    name="Kingston A400 480GB SATA SSD",
                    type="SATA_SSD",
                    capacity_gb=480,
                    price=140.0,
                ),
            ]
            db.add_all(_minimal_component_set(mobo_row=mobo_no_m2, storage_rows=mixed_storages))
            db.commit()

            res = app_main.optimize_build_configuration(
                app_main.OptimizeRequest(budget=4000, resolution="1080p"),
                db=db,
            )
            assert res["storage"].storage_id == "ssd_sata_500"
            assert res["compatibility"]["is_compatible"] is True

            st_meta = res["optimizer_telemetry"]["storage_selection"]
            assert st_meta["nvme_storage_available"] is True
            assert st_meta["non_nvme_storage_available"] is True
            assert st_meta["used_non_nvme_fallback"] is True
            assert st_meta["selected_storage_type"] == "SATA_SSD"

            st_rationale = res["optimizer_telemetry"]["selection_rationales"]["storage"].lower()
            assert "0 m.2 slots" in st_rationale
            assert "sata port" in st_rationale
            assert "no nvme_m2" not in st_rationale

            disclosures = res["optimizer_telemetry"]["assumptions_and_disclosures"]
            assert any("0 m.2 slots" in d.lower() for d in disclosures)
            assert not any("no nvme_m2" in d.lower() for d in disclosures)
        finally:
            db.close()
            eng.dispose()

    def test_no_invalid_storage_substitution_when_storage_incompatible_or_unknown(self, tmp_path):
        # Case 1: Only NVMe drive exists while motherboard has 0 M.2 slots -> HTTP 422 infeasibility
        db_path_1 = tmp_path / "no_m2_slots.db"
        eng1 = create_engine(f"sqlite:///{db_path_1}", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=eng1)
        Session1 = sessionmaker(autocommit=False, autoflush=False, bind=eng1)
        db1 = Session1()
        try:
            mobo_no_m2 = models.Motherboard(
                mobo_id="mobo_zero_m2",
                name="Legacy Board Zero M2",
                socket="AM5",
                form_factor="MATX",
                ram_type="DDR5",
                has_usb_c_header=True,
                max_recommended_cpu_tdp=160,
                vrm_heatsink=True,
                pcie_gen=4,
                m2_slots_count=0,
                price=450.0,
            )
            db1.add_all(_minimal_component_set(mobo_row=mobo_no_m2))
            db1.commit()

            with pytest.raises(HTTPException) as exc1:
                app_main.optimize_build_configuration(
                    app_main.OptimizeRequest(budget=4000, resolution="1080p"),
                    db=db1,
                )
            assert exc1.value.status_code == 422
            assert exc1.value.detail["code"] == "INFEASIBLE_CONFIGURATION"
            assert "storage" in exc1.value.detail["message"].lower()
        finally:
            db1.close()
            eng1.dispose()

        # Case 2: Unrecognized enterprise storage interface only -> HTTP 422, never substituted as SATA/NVMe
        db_path_2 = tmp_path / "unknown_bus.db"
        eng2 = create_engine(f"sqlite:///{db_path_2}", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=eng2)
        Session2 = sessionmaker(autocommit=False, autoflush=False, bind=eng2)
        db2 = Session2()
        try:
            unknown_storage = [
                models.Storage(
                    storage_id="ssd_u2",
                    name="Enterprise U.2 NVMe",
                    type="U2_PROPRIETARY",
                    capacity_gb=1000,
                    price=300.0,
                )
            ]
            db2.add_all(_minimal_component_set(storage_rows=unknown_storage))
            db2.commit()

            with pytest.raises(HTTPException) as exc2:
                app_main.optimize_build_configuration(
                    app_main.OptimizeRequest(budget=4000, resolution="1080p"),
                    db=db2,
                )
            assert exc2.value.status_code == 422
            assert exc2.value.detail["storage_available"]["nvme_m2"] is False
            assert exc2.value.detail["storage_available"]["recognized_non_nvme"] is False
        finally:
            db2.close()
            eng2.dispose()

    def test_pruning_counters_separate_electrical_and_missing_from_physical_clearance(self, tmp_path):
        db_path = tmp_path / "pruning_counters.db"
        eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        db = Session()
        try:
            # 1 GPU with insufficient PSU wattage; zero physical clearance mismatches
            weak_psu = models.PSU(
                psu_id="psu_250w",
                name="Tiny 250W PSU",
                wattage=250,
                efficiency="80+ White",
                form_factor="ATX",
                length_mm=140,
                has_12vhpwr=False,
                atx_version="ATX 2.0",
                pcie_8pin_count=2,
                price=150.0,
            )
            db.add_all(_minimal_component_set(psu_row=weak_psu))
            db.commit()

            with pytest.raises(HTTPException) as exc:
                app_main.optimize_build_configuration(
                    app_main.OptimizeRequest(budget=5000, resolution="1080p"),
                    db=db,
                )
            assert exc.value.status_code == 422
            ps = exc.value.detail["pruning_summary"]
            assert ps["pruned_by_physical_clearance"] == 0
            assert ps["pruned_by_electrical_or_platform"] == 1
            assert ps["pruned_by_compatibility_total"] == (
                ps["pruned_by_physical_clearance"]
                + ps["pruned_by_electrical_or_platform"]
                + ps["pruned_by_missing_specifications"]
            )
        finally:
            db.close()
            eng.dispose()

    def test_selection_rationales_disclose_warnings_and_hardware_dimensions_fallback(self, tmp_path):
        db_path = tmp_path / "disclosures.db"
        eng, _, db = _create_seeded_sqlite_db(db_path)
        try:
            # Budget 8000 / 1440p hits single-channel DDR5 + 16-pin GPU w/ ATX 2.0 adapter or fallback dims
            res = app_main.optimize_build_configuration(
                app_main.OptimizeRequest(budget=8000, resolution="1440p"),
                db=db,
            )
            rationales = res["optimizer_telemetry"]["selection_rationales"]
            disclosures = res["optimizer_telemetry"]["assumptions_and_disclosures"]
            ps = res["optimizer_telemetry"]["search_space_pruning"]

            # Seeded cases omit max_gpu_len_mm etc., so fallback must be disclosed
            assert "HARDWARE_DIMENSIONS fallback" in rationales["chassis_cooler_fit"]
            assert any("HARDWARE_DIMENSIONS" in d for d in disclosures)
            assert "storage" in rationales
            if res["compatibility"]["has_warnings"]:
                assert "compatibility_advisories" in rationales
            assert ps["pruned_by_compatibility_total"] == (
                ps["pruned_by_physical_clearance"]
                + ps["pruned_by_electrical_or_platform"]
                + ps["pruned_by_missing_specifications"]
            )

            # Confirm zero ORM attribute mutation happened on live session objects
            for cls_model in (models.CPU, models.GPU, models.Motherboard, models.Cooler, models.Case, models.RAM, models.PSU, models.Storage):
                for row in db.query(cls_model).all():
                    assert not hasattr(row, "effective_price")
        finally:
            db.close()
            eng.dispose()


# ==============================================================================
# BATCH 4B: OPENAPI, ASGI RESPONSE SCHEMAS, PRICING & ERROR CONTRACTS
# ==============================================================================
class TestBatch4ApiContractsAndErrorHandling:
    def test_openapi_spec_declares_schemas_for_prioritized_endpoints(self):
        spec = app_main.app.openapi()
        paths = spec["paths"]
        expected_routes = [
            ("/ping", "get"),
            ("/cpus", "get"),
            ("/gpus", "get"),
            ("/gpu-models", "get"),
            ("/gpu-models/{model_id}", "get"),
            ("/cpu-models", "get"),
            ("/cpu-models/{model_id}", "get"),
            ("/motherboards", "get"),
            ("/coolers", "get"),
            ("/cases", "get"),
            ("/rams", "get"),
            ("/storages", "get"),
            ("/psus", "get"),
            ("/simulate", "post"),
            ("/optimize", "post"),
            ("/export/bom", "post"),
            ("/evaluation/metrics", "get"),
        ]
        for route, method in expected_routes:
            assert route in paths and method in paths[route], f"Missing route {method.upper()} {route}"
            resp_200 = paths[route][method]["responses"]["200"]
            schema = resp_200["content"]["application/json"]["schema"]
            assert schema, f"Empty OpenAPI schema for {method.upper()} {route}"

    def test_asgi_endpoints_match_declared_schemas_and_pricing_compat_contracts(self, tmp_path):
        db_path = tmp_path / "asgi_contract.db"
        eng, Session, seed_db = _create_seeded_sqlite_db(db_path)
        seed_db.add(
            models.ScrapedPrice(
                model_key="i5_12400F",
                platform="Shopee",
                price_rm=495.0,
                shipping_rm=0.0,
                data_status="LIVE",
                is_available=True,
                sample_count=4,
            )
        )
        seed_db.commit()
        seed_db.close()

        def override_get_db():
            s = Session()
            try:
                yield s
            finally:
                s.close()

        app_main.app.dependency_overrides[app_main.get_db] = override_get_db

        async def _exercise():
            transport = httpx.ASGITransport(app=app_main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                r_ping = await client.get("/ping")
                assert r_ping.status_code == 200
                schemas.PingResponse.model_validate(r_ping.json())

                list_checks: list[tuple[str, Type]] = [
                    ("/cpus", schemas.CPUProductResponse),
                    ("/gpus", schemas.GPUProductResponse),
                    ("/gpu-models", schemas.GPUModelResponse),
                    ("/cpu-models", schemas.CPUModelResponse),
                    ("/gpu-models/nv_rtx_4060/products", schemas.GPUProductResponse),
                    ("/cpu-models/intel_i5_12400f/products", schemas.CPUProductResponse),
                    ("/motherboards", schemas.MotherboardProductResponse),
                    ("/coolers", schemas.CoolerProductResponse),
                    ("/cases", schemas.CaseProductResponse),
                    ("/rams", schemas.RAMProductResponse),
                    ("/storages", schemas.StorageProductResponse),
                    ("/psus", schemas.PSUProductResponse),
                ]
                for path, model_cls in list_checks:
                    resp = await client.get(path)
                    assert resp.status_code == 200, f"{path} failed: {resp.text}"
                    rows = resp.json()
                    assert isinstance(rows, list) and len(rows) > 0
                    for row in rows:
                        model_cls.model_validate(row)

                # Standard pricing keys present cleanly on /cpus alongside legacy keys
                cpus_json = (await client.get("/cpus")).json()
                i5_row = next(c for c in cpus_json if c["cpu_id"] == "i5_12400F")
                for key in ("price", "msrp", "market_price", "price_rm", "msrp_rm", "data_status", "is_available", "is_live_price", "best_platform", "price_source", "sample_count"):
                    assert key in i5_row
                assert i5_row["price_rm"] == 495.0
                assert i5_row["is_live_price"] is True
                assert i5_row["sample_count"] == 4

                r_gm = await client.get("/gpu-models/nv_rtx_4060")
                assert r_gm.status_code == 200
                schemas.GPUModelResponse.model_validate(r_gm.json())

                r_cm = await client.get("/cpu-models/intel_i5_12400f")
                assert r_cm.status_code == 200
                schemas.CPUModelResponse.model_validate(r_cm.json())

                sim_payload = {
                    "cpu_id": "i5_12400F",
                    "mobo_id": "b660m_ds3h",
                    "gpu_id": "rtx_4060_twin",
                    "cooler_id": "assassin_x120",
                    "case_id": "matx_mesh",
                    "ram_id": "ddr4_16gb",
                    "psu_id": "psu_650w",
                    "storage_id": "ssd_1tb",
                    "game_name": "Cyberpunk 2077",
                    "resolution": "1080p",
                    "ambient_temp": 30.0,
                }
                r_sim = await client.post("/simulate", json=sim_payload)
                assert r_sim.status_code == 200
                sim_json = r_sim.json()
                schemas.SimulationResponse.model_validate(sim_json)

                r_opt = await client.post("/optimize", json={"budget": 4000, "resolution": "1080p"})
                assert r_opt.status_code == 200
                opt_json = r_opt.json()
                schemas.OptimizeResponse.model_validate(opt_json)
                for p_meta in opt_json["component_pricing"].values():
                    assert {"price_rm", "msrp_rm", "data_status", "is_available", "is_live_price", "best_platform", "price_source", "sample_count"}.issubset(p_meta.keys())

                r_bom = await client.post("/export/bom", json=sim_payload)
                assert r_bom.status_code == 200
                bom_json = r_bom.json()
                schemas.BomExportResponse.model_validate(bom_json)
                assert set(sim_json["compatibility"].keys()) == set(opt_json["compatibility"].keys()) == set(bom_json["compatibility"].keys())

                r_eval = await client.get("/evaluation/metrics")
                assert r_eval.status_code == 200
                schemas.EvaluationMetricsResponse.model_validate(r_eval.json())

                # Consistent 404 for missing requested components across /simulate, /compare-groundup, /export/bom
                bad_sim = dict(sim_payload, gpu_id="nonexistent_gpu_xyz")
                assert (await client.post("/simulate", json=bad_sim)).status_code == 404
                assert (await client.post("/compare-groundup", json=bad_sim)).status_code == 404
                assert (await client.post("/export/bom", json=bad_sim)).status_code == 404

                # Infeasible optimization returns HTTP 422 (not 404)
                r_infeas = await client.post("/optimize", json={"budget": 500, "resolution": "1080p"})
                assert r_infeas.status_code == 422
                infeas_detail = r_infeas.json()["detail"]
                assert infeas_detail["code"] == "INFEASIBLE_CONFIGURATION"
                assert "pruning_summary" in infeas_detail

        try:
            asyncio.run(_exercise())
        finally:
            app_main.app.dependency_overrides.clear()
            eng.dispose()

    def test_nullable_database_fields_preserved_in_api_responses(self, tmp_path):
        db_path = tmp_path / "null_specs.db"
        eng, Session, db = _create_seeded_sqlite_db(db_path)
        try:
            db.execute(text("UPDATE psu SET length_mm = NULL, form_factor = NULL, atx_version = NULL WHERE psu_id = 'psu_550w'"))
            db.execute(text("UPDATE cooler SET rad_size_mm = NULL WHERE cooler_id = 'aio_240'"))
            db.commit()

            psus = app_main.get_psus(db=db)
            target_psu = next(p for p in psus if p["psu_id"] == "psu_550w")
            validated = schemas.PSUProductResponse.model_validate(target_psu)
            assert validated.length_mm is None
            assert validated.form_factor is None
            assert validated.atx_version is None

            coolers = app_main.get_coolers(db=db)
            target_cooler = next(c for c in coolers if c["cooler_id"] == "aio_240")
            assert schemas.CoolerProductResponse.model_validate(target_cooler).rad_size_mm is None
        finally:
            db.close()
            eng.dispose()

    def test_logging_replaces_print_and_analytics_failure_is_not_masked(self, tmp_path):
        main_src = (BACKEND_DIR / "app" / "main.py").read_text(encoding="utf-8")
        assert "print(" not in main_src

        # Simulate DB failure on /analytics/visit -> must return 503 instead of {"status": "ok"}
        class BrokenSession:
            def add(self, _obj):
                pass

            def commit(self):
                raise RuntimeError("simulated DB failure")

            def rollback(self):
                self.rolled_back = True

            def close(self):
                pass

        broken = BrokenSession()

        def override_broken_db():
            yield broken

        app_main.app.dependency_overrides[app_main.get_db] = override_broken_db

        async def _call_analytics():
            transport = httpx.ASGITransport(app=app_main.app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                return await client.post("/analytics/visit")

        try:
            resp = asyncio.run(_call_analytics())
            assert resp.status_code == 503
            assert getattr(broken, "rolled_back", False) is True
        finally:
            app_main.app.dependency_overrides.clear()
