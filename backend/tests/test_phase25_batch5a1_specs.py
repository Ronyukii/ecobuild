"""
backend/tests/test_phase25_batch5a1_specs.py

Phase 2.5 Batch 5A-1 Regression Suite — Hardware Specification Reconciliation:
1. Intel Arc B580 / B570 retail GPUs report 8 electrical PCIe lanes (matching canonical models)
   while keeping physical PCIe_x16 slot representation.
2. All 15 Intel LGA1700 canonical models and 4 updated retail CPUs report PCIe Gen 5, and
   every retail Intel CPU matches its canonical CPU model on pcie_gen.
3. Motherboard PCIe generation continues to bound effective system PCIe link generation.
4. RTX 4090 Gaming X Trio requires 3x 8-pin adapter inputs and uses 16-pin 12VHPWR; canonical
   gpu_models.json min_pcie_cables remain unchanged.
5. Verified connector labels (16-pin 12VHPWR vs retained 12V-2x6) and generic 16-pin labels
   where AIB specs omit connector generation.
6. ZOTAC RTX 5070 Twin Edge keeps ID 'rtx_5070_s_twin', reports 242mm / 2.0 slots, and
   DB/fixture specs take precedence over protected real_engine.py HARDWARE_DIMENSIONS fallback.
7. Intel Arc B580 and B570 retain accurate PCIe 3.0 x8 throttling warning behavior.
"""

import json
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("SQLALCHEMY_DATABASE_URL", "sqlite:///:memory:")

from app import main as app_main
from app import models
from app.compatibility import (
    STATUS_COMPATIBLE,
    STATUS_INCOMPATIBLE,
    STATUS_WARNING,
    evaluate_build_compatibility,
)


def _create_seeded_db(tmp_path: Path, name: str = "batch5a1.db"):
    db_path = tmp_path / name
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = Session()
    app_main._seed_database_from_dir(db, app_main.DATA_DIR, clean=True)
    return eng, db


def _load_json(filename: str):
    with open(app_main.DATA_DIR / filename, "r", encoding="utf-8") as f:
        return json.load(f)


class TestBatch5a1HardwareSpecifications:
    def test_intel_arc_retail_gpus_report_eight_pcie_lanes_and_match_canonical(self, tmp_path):
        gpus = {g["gpu_id"]: g for g in _load_json("gpus.json")}
        gpu_models = {m["model_id"]: m for m in _load_json("gpu_models.json")}

        for gpu_id, model_id in (
            ("arc_b580_limited", "intel_arc_b580"),
            ("arc_b570_challenger", "intel_arc_b570"),
        ):
            assert gpus[gpu_id]["pcie_slot"] == "PCIe_x16"
            assert gpus[gpu_id]["pcie_lanes"] == 8
            assert gpu_models[model_id]["pcie_lanes"] == 8

        eng, db = _create_seeded_db(tmp_path, "arc_lanes.db")
        try:
            for gpu_id, model_id in (
                ("arc_b580_limited", "intel_arc_b580"),
                ("arc_b570_challenger", "intel_arc_b570"),
            ):
                gpu_row = db.query(models.GPU).filter(models.GPU.gpu_id == gpu_id).first()
                canon_row = db.query(models.GPUModel).filter(models.GPUModel.model_id == model_id).first()
                assert gpu_row.pcie_slot == "PCIe_x16"
                assert gpu_row.pcie_lanes == 8
                assert canon_row.pcie_lanes == 8
        finally:
            db.close()
            eng.dispose()

    def test_intel_lga1700_canonical_and_retail_cpus_report_pcie_gen_5_consistently(self):
        cpus = _load_json("cpus.json")
        cpu_models = {m["model_id"]: m for m in _load_json("cpu_models.json")}

        intel_models = [m for m in cpu_models.values() if m["brand"] == "Intel"]
        assert len(intel_models) == 15
        for model in intel_models:
            assert model["socket"] == "LGA1700"
            assert model["pcie_gen"] == 5, f"{model['model_id']} expected pcie_gen 5"

        retail_by_id = {c["cpu_id"]: c for c in cpus}
        for corrected_id in ("i3_12100F", "i3_13100F", "i3_14100F", "i5_12400F"):
            assert retail_by_id[corrected_id]["pcie_gen"] == 5

        # Every retail CPU in cpus.json must agree with its canonical model on pcie_gen
        for cpu in cpus:
            canon = cpu_models[cpu["model_id"]]
            assert cpu["pcie_gen"] == canon["pcie_gen"], (
                f"CPU {cpu['cpu_id']} pcie_gen ({cpu['pcie_gen']}) != "
                f"canonical {cpu['model_id']} ({canon['pcie_gen']})"
            )

        # Verify AMD CPUs were untouched
        assert retail_by_id["ryzen_5500"]["pcie_gen"] == 3
        assert retail_by_id["ryzen_5600"]["pcie_gen"] == 4
        assert retail_by_id["ryzen_7800X3D"]["pcie_gen"] == 5

    def test_motherboard_limits_effective_pcie_generation(self, tmp_path):
        eng, db = _create_seeded_db(tmp_path, "mobo_pcie_cap.db")
        try:
            cpu_12400f = db.query(models.CPU).filter(models.CPU.cpu_id == "i5_12400F").first()
            mobo_gen4 = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == "b660m_ds3h").first()
            mobo_gen5 = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == "z790_pro_a").first()
            gpu_4060 = db.query(models.GPU).filter(models.GPU.gpu_id == "rtx_4060_twin").first()
            canon_4060 = db.query(models.GPUModel).filter(models.GPUModel.model_id == gpu_4060.model_id).first()
            cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == "assassin_x120").first()
            case = db.query(models.Case).filter(models.Case.case_id == "atx_mesh").first()
            ram_d4 = db.query(models.RAM).filter(models.RAM.ram_id == "ddr4_16gb").first()
            ram_d5 = db.query(models.RAM).filter(models.RAM.ram_id == "ddr5_32gb").first()
            psu = db.query(models.PSU).filter(models.PSU.psu_id == "psu_650w").first()
            storage = db.query(models.Storage).filter(models.Storage.storage_id == "ssd_1tb").first()

            compat_gen4_board = evaluate_build_compatibility(
                cpu_12400f, mobo_gen4, gpu_4060, cooler, case, ram_d4, psu, storage, canonical_gpu=canon_4060
            )
            pcie_chk_gen4 = next(c for c in compat_gen4_board["checks"] if c["check_id"] == "pcie_bandwidth_x8")
            assert pcie_chk_gen4["status"] == STATUS_COMPATIBLE
            assert pcie_chk_gen4["details"]["effective_system_pcie"] == 4
            assert "PCIe 4.0 x8" in pcie_chk_gen4["message"]

            compat_gen5_board = evaluate_build_compatibility(
                cpu_12400f, mobo_gen5, gpu_4060, cooler, case, ram_d5, psu, storage, canonical_gpu=canon_4060
            )
            pcie_chk_gen5 = next(c for c in compat_gen5_board["checks"] if c["check_id"] == "pcie_bandwidth_x8")
            assert pcie_chk_gen5["status"] == STATUS_COMPATIBLE
            assert pcie_chk_gen5["details"]["effective_system_pcie"] == 5
            assert "PCIe 5.0 x8" in pcie_chk_gen5["message"]
        finally:
            db.close()
            eng.dispose()

    def test_rtx_4090_trio_adapter_cable_requirement_and_psu_compatibility(self, tmp_path):
        gpus = {g["gpu_id"]: g for g in _load_json("gpus.json")}
        gpu_models = {m["model_id"]: m for m in _load_json("gpu_models.json")}

        assert gpus["rtx_4090_trio"]["power_connector"] == "16-pin 12VHPWR"
        assert gpus["rtx_4090_trio"]["min_pcie_cables"] == 3

        # Canonical gpu_models.json min_pcie_cables remain untouched in Batch 5A-1
        for model_id in (
            "nv_rtx_5090", "nv_rtx_5080", "nv_rtx_5070_ti", "nv_rtx_5070",
            "nv_rtx_4090", "nv_rtx_4080_super", "nv_rtx_4070_ti_super", "nv_rtx_4070_super",
        ):
            assert gpu_models[model_id]["min_pcie_cables"] == 1

        eng, db = _create_seeded_db(tmp_path, "rtx4090_psu.db")
        try:
            cpu = db.query(models.CPU).filter(models.CPU.cpu_id == "ryzen_7800X3D").first()
            mobo = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == "b650_tomahawk").first()
            gpu = db.query(models.GPU).filter(models.GPU.gpu_id == "rtx_4090_trio").first()
            canon = db.query(models.GPUModel).filter(models.GPUModel.model_id == gpu.model_id).first()
            cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == "aio_360").first()
            case = db.query(models.Case).filter(models.Case.case_id == "phanteks_xt_pro").first()
            ram = db.query(models.RAM).filter(models.RAM.ram_id == "ddr5_32gb").first()
            storage = db.query(models.Storage).filter(models.Storage.storage_id == "ssd_1tb").first()

            # 1) ATX 2.0 850W PSU with 3x 8-pin connectors satisfies 4090 Gaming X Trio via adapter notice
            psu_3x8pin = db.query(models.PSU).filter(models.PSU.psu_id == "psu_850w_seasonic").first()
            compat_3x8 = evaluate_build_compatibility(
                cpu, mobo, gpu, cooler, case, ram, psu_3x8pin, storage, canonical_gpu=canon
            )
            conn_3x8 = next(c for c in compat_3x8["checks"] if c["check_id"] == "gpu_psu_power_connectors")
            assert conn_3x8["status"] == STATUS_WARNING
            assert "3x 8-pin adapter" in conn_3x8["message"]
            assert compat_3x8["is_compatible"] is True

            # 2) ATX 2.0 PSU with only 2x 8-pin connectors fails compatibility check
            psu_2x8pin = models.PSU(
                psu_id="psu_850w_only_2x8",
                name="Test 850W ATX 2.0 (2x 8-pin)",
                wattage=850,
                efficiency="Gold",
                form_factor="ATX",
                length_mm=140,
                has_12vhpwr=False,
                atx_version="ATX 2.0",
                pcie_8pin_count=2,
                price=500.0,
            )
            compat_2x8 = evaluate_build_compatibility(
                cpu, mobo, gpu, cooler, case, ram, psu_2x8pin, storage, canonical_gpu=canon
            )
            conn_2x8 = next(c for c in compat_2x8["checks"] if c["check_id"] == "gpu_psu_power_connectors")
            assert conn_2x8["status"] == STATUS_INCOMPATIBLE
            assert compat_2x8["is_compatible"] is False

            # 3) Native 16-pin ATX 3.0 PSU succeeds without adapter warning
            psu_native = db.query(models.PSU).filter(models.PSU.psu_id == "psu_850w_msi_gl").first()
            compat_native = evaluate_build_compatibility(
                cpu, mobo, gpu, cooler, case, ram, psu_native, storage, canonical_gpu=canon
            )
            conn_native = next(c for c in compat_native["checks"] if c["check_id"] == "gpu_psu_power_connectors")
            assert conn_native["status"] == STATUS_COMPATIBLE
        finally:
            db.close()
            eng.dispose()

    def test_nvidia_connector_labels_match_verified_vs_generic_rules(self, tmp_path):
        gpus = {g["gpu_id"]: g for g in _load_json("gpus.json")}

        assert gpus["rtx_4090_trio"]["power_connector"] == "16-pin 12VHPWR"
        assert gpus["rtx_4070_s_twin"]["power_connector"] == "16-pin 12VHPWR"

        for generic_id in ("rtx_4080_s_gaming_oc", "rtx_4070_ti_s_tuf", "rtx_4070_s_gaming_oc"):
            assert gpus[generic_id]["power_connector"] == "16-pin"

        for rtx50_id in (
            "rtx_5090_strix",
            "rtx_5090_gaming_trio",
            "rtx_5080_gaming_oc",
            "rtx_5080_ventus",
            "rtx_5070_ti_tuf",
            "rtx_5070_s_twin",
            "rtx_5070_gaming_oc",
        ):
            assert gpus[rtx50_id]["power_connector"] == "12V-2x6"

        # Confirm compatibility engine recognizes both '16-pin 12VHPWR' and generic '16-pin' as 16-pin power
        eng, db = _create_seeded_db(tmp_path, "connector_compat.db")
        try:
            cpu = db.query(models.CPU).filter(models.CPU.cpu_id == "ryzen_7800X3D").first()
            mobo = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == "b650_tomahawk").first()
            cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == "aio_360").first()
            case = db.query(models.Case).filter(models.Case.case_id == "phanteks_xt_pro").first()
            ram = db.query(models.RAM).filter(models.RAM.ram_id == "ddr5_32gb").first()
            psu_native = db.query(models.PSU).filter(models.PSU.psu_id == "psu_850w_msi_gl").first()
            storage = db.query(models.Storage).filter(models.Storage.storage_id == "ssd_1tb").first()

            for gpu_id in ("rtx_4090_trio", "rtx_4080_s_gaming_oc", "rtx_4070_ti_s_tuf", "rtx_4070_s_twin", "rtx_4070_s_gaming_oc"):
                gpu = db.query(models.GPU).filter(models.GPU.gpu_id == gpu_id).first()
                compat = evaluate_build_compatibility(cpu, mobo, gpu, cooler, case, ram, psu_native, storage)
                conn_chk = next(c for c in compat["checks"] if c["check_id"] == "gpu_psu_power_connectors")
                assert conn_chk["status"] == STATUS_COMPATIBLE
                assert conn_chk["details"].get("psu_has_12vhpwr") is True
        finally:
            db.close()
            eng.dispose()

    def test_rtx_5070_s_twin_dimensions_and_precedence_over_fallback(self, tmp_path):
        gpus = {g["gpu_id"]: g for g in _load_json("gpus.json")}
        twin_json = gpus["rtx_5070_s_twin"]
        assert twin_json["gpu_id"] == "rtx_5070_s_twin"
        assert twin_json["model_id"] == "nv_rtx_5070"
        assert twin_json["length_mm"] == 242
        assert twin_json["slot_thickness"] == 2.0

        eng, db = _create_seeded_db(tmp_path, "rtx5070_dims.db")
        try:
            gpu = db.query(models.GPU).filter(models.GPU.gpu_id == "rtx_5070_s_twin").first()
            assert gpu.length_mm == 242
            assert float(gpu.slot_thickness) == 2.0

            cpu = db.query(models.CPU).filter(models.CPU.cpu_id == "i5_12400F").first()
            mobo = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == "b660m_ds3h").first()
            cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == "assassin_x120").first()
            ram = db.query(models.RAM).filter(models.RAM.ram_id == "ddr4_16gb").first()
            psu = db.query(models.PSU).filter(models.PSU.psu_id == "psu_650w").first()
            storage = db.query(models.Storage).filter(models.Storage.storage_id == "ssd_1tb").first()

            # Synthetic 235mm compact case: 242mm fixture length must conflict (228mm fallback must NOT override)
            tight_case = models.Case(
                case_id="case_235mm_tight",
                name="Tight 235mm Test Case",
                form_factor="MATX",
                airflow_coef=0.95,
                supported_psu_form_factors="ATX",
                max_psu_len_mm=180,
                max_gpu_slots=2.0,
                max_gpu_len_mm=235,
                max_cooler_height_mm=160,
                max_radiator_mm=240,
                has_front_usb_c=True,
                price=250.0,
            )
            compat = evaluate_build_compatibility(
                cpu, mobo, gpu, cooler, tight_case, ram, psu, storage
            )
            len_chk = next(c for c in compat["checks"] if c["check_id"] == "gpu_case_length")
            slot_chk = next(c for c in compat["checks"] if c["check_id"] == "gpu_case_slot_thickness")

            assert len_chk["status"] == STATUS_INCOMPATIBLE
            assert len_chk["details"]["gpu_length_mm"] == 242
            assert slot_chk["status"] == STATUS_COMPATIBLE
            assert slot_chk["details"]["gpu_slot_thickness"] == 2.0

            # Optimizer must also respect DB 242mm length rather than 228mm fallback when tight_case is in DB
            db.query(models.GPU).filter(models.GPU.gpu_id != "rtx_5070_s_twin").delete()
            db.query(models.Case).delete()
            db.add(tight_case)
            db.commit()

            try:
                app_main.optimize_build_configuration(
                    app_main.OptimizeRequest(budget=6000, resolution="1080p"),
                    db=db,
                )
                raise AssertionError("Expected HTTPException(422) because 242mm GPU exceeds 235mm case")
            except app_main.HTTPException as exc:
                assert exc.status_code == 422
                assert exc.detail["pruning_summary"]["pruned_by_physical_clearance"] >= 1
        finally:
            db.close()
            eng.dispose()

    def test_arc_b580_and_b570_pcie3_x8_warning_behavior(self, tmp_path):
        eng, db = _create_seeded_db(tmp_path, "arc_pcie3_warn.db")
        try:
            cpu_p3 = db.query(models.CPU).filter(models.CPU.cpu_id == "ryzen_5500").first()
            mobo_p3 = db.query(models.Motherboard).filter(models.Motherboard.mobo_id == "a520m_k").first()
            cooler = db.query(models.Cooler).filter(models.Cooler.cooler_id == "assassin_x120").first()
            case = db.query(models.Case).filter(models.Case.case_id == "matx_mesh").first()
            ram = db.query(models.RAM).filter(models.RAM.ram_id == "ddr4_16gb").first()
            psu = db.query(models.PSU).filter(models.PSU.psu_id == "psu_650w").first()
            storage = db.query(models.Storage).filter(models.Storage.storage_id == "ssd_1tb").first()

            for gpu_id in ("arc_b580_limited", "arc_b570_challenger"):
                gpu = db.query(models.GPU).filter(models.GPU.gpu_id == gpu_id).first()
                canon = db.query(models.GPUModel).filter(models.GPUModel.model_id == gpu.model_id).first()
                compat = evaluate_build_compatibility(
                    cpu_p3, mobo_p3, gpu, cooler, case, ram, psu, storage, canonical_gpu=canon
                )
                pcie_chk = next(c for c in compat["checks"] if c["check_id"] == "pcie_bandwidth_x8")
                assert pcie_chk["status"] == STATUS_WARNING
                assert "PCIe 3.0 x8 Bandwidth Throttling" in pcie_chk["message"]
                assert pcie_chk["details"]["gpu_lanes"] == 8
                assert compat["is_compatible"] is True
        finally:
            db.close()
            eng.dispose()
