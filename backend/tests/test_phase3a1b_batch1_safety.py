"""
backend/tests/test_phase3a1b_batch1_safety.py

Phase 3A-1b Batch B1 Regression Suite — Safety Fixes:
1. Confirms real_engine.py HARDWARE_DIMENSIONS fallback for rtx_5070_s_twin
   resolves to 242 mm (matching Batch 5A-1 fixtures) when callers omit gpu_length_mm.
2. Confirms scraper target selection excludes is_reference_only == True CPU and
   GPU products while keeping ordinary retail CPU and GPU products eligible.
"""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Guarantee offline in-memory SQLite before importing app modules.
os.environ["SQLALCHEMY_DATABASE_URL"] = "sqlite:///:memory:"

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import main as app_main
from app import models
from app.real_engine import HARDWARE_DIMENSIONS, check_physical_clearances
from app.scraper import DISCONTINUED_MODELS, select_scrape_targets


@pytest.fixture
def seeded_mem_db():
    """Creates an isolated in-memory SQLite database seeded from production fixtures."""
    mem_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(bind=mem_engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=mem_engine)
    db = Session()
    try:
        app_main._seed_database_from_dir(db, app_main.DATA_DIR, clean=True)
        yield db
    finally:
        db.close()
        mem_engine.dispose()


class TestRtx5070FallbackDimension:
    def test_rtx_5070_twin_fallback_map_matches_fixture(self):
        """HARDWARE_DIMENSIONS fallback map must match the Batch 5A-1 242 mm spec."""
        assert HARDWARE_DIMENSIONS["gpus"]["rtx_5070_s_twin"] == 242

    def test_direct_clearances_without_explicit_gpu_length_resolves_242mm(self):
        """Direct engine fallback (omitting gpu_length_mm) must resolve to 242 mm."""
        compat_res = check_physical_clearances(
            gpu_id="rtx_5070_s_twin",
            cooler_id="air_ag400",
            case_id="matx_mesh",
        )
        assert compat_res["status"] == "COMPATIBLE"
        assert compat_res["is_compatible"] is True
        assert compat_res["metrics"]["gpu_length_mm"] == 242

        # A 235 mm compact limit would pass under stale 228 mm, but must conflict at 242 mm.
        conflict_res = check_physical_clearances(
            gpu_id="rtx_5070_s_twin",
            cooler_id="air_ag400",
            case_id="matx_mesh",
            case_max_gpu_len_mm=235,
        )
        assert conflict_res["status"] == "INCOMPATIBLE"
        assert conflict_res["is_compatible"] is False
        assert conflict_res["metrics"]["gpu_length_mm"] == 242
        assert any("GPU Collision" in msg and "242mm" in msg for msg in conflict_res["conflicts"])

    def test_unrelated_gpu_fallback_dimensions_preserved(self):
        """Updating rtx_5070_s_twin must leave other HARDWARE_DIMENSIONS untouched."""
        assert HARDWARE_DIMENSIONS["gpus"]["rtx_4060_twin"] == 222
        assert HARDWARE_DIMENSIONS["gpus"]["rtx_4060_eagle"] == 272
        assert HARDWARE_DIMENSIONS["gpus"]["rtx_5070_gaming_oc"] == 295

        res_4060 = check_physical_clearances(
            gpu_id="rtx_4060_twin",
            cooler_id="air_ag400",
            case_id="matx_mesh",
        )
        assert res_4060["metrics"]["gpu_length_mm"] == 222


class TestScraperReferenceOnlyExclusion:
    def test_select_scrape_targets_excludes_seeded_reference_gpu_and_keeps_retail(self, seeded_mem_db):
        """Seeded rtx_4070_dual must never enter live_items or discontinued_gpus."""
        live_items, discontinued_gpus = select_scrape_targets(seeded_mem_db)

        gpu_live_ids = {item[1] for item in live_items if item[0] == "GPU"}
        cpu_live_ids = {item[1] for item in live_items if item[0] == "CPU"}
        discontinued_ids = {gpu.gpu_id for gpu in discontinued_gpus}

        assert "rtx_4070_dual" not in gpu_live_ids
        assert "rtx_4070_dual" not in discontinued_ids

        assert len(gpu_live_ids) == 22
        assert {"rtx_5070_s_twin", "rtx_4060_twin", "arc_b580_limited"}.issubset(gpu_live_ids)
        assert discontinued_ids == DISCONTINUED_MODELS
        assert len(cpu_live_ids) == 29
        assert {"i5_12400F", "ryzen_7800X3D"}.issubset(cpu_live_ids)

    def test_select_scrape_targets_excludes_synthetic_reference_only_cpu_and_gpu(self, seeded_mem_db):
        """Both reference-only CPUs and GPUs must be excluded while ordinary retail remains eligible."""
        seeded_mem_db.add(
            models.CPU(
                cpu_id="ref_cpu_anchor",
                model_id="intel_i5_12400f",
                name="Intel Core i5-12400F (Reference Only)",
                brand="Intel",
                socket="LGA1700",
                tdp_watts=65,
                base_score=19500,
                pcie_gen=5,
                is_reference_only=True,
                price=500.00,
            )
        )
        seeded_mem_db.add(
            models.CPU(
                cpu_id="retail_cpu_sample",
                model_id="intel_i5_12400f",
                name="Intel Core i5-12400F Boxed",
                brand="Intel",
                socket="LGA1700",
                tdp_watts=65,
                base_score=19500,
                pcie_gen=5,
                is_reference_only=False,
                price=510.00,
            )
        )
        seeded_mem_db.add(
            models.GPU(
                gpu_id="ref_gpu_anchor",
                model_id="nv_rtx_4070",
                name="NVIDIA RTX 4070 (Reference Only Anchor)",
                brand="NVIDIA",
                chipset_search_term="RTX 4070",
                pcie_slot="PCIe_x16",
                pcie_lanes=16,
                tdp_watts=200,
                base_score=18000,
                vram_gb=12,
                is_legacy=False,
                is_reference_only=True,
                price=2500.00,
            )
        )
        seeded_mem_db.add(
            models.GPU(
                gpu_id="retail_gpu_sample",
                model_id="nv_rtx_4070",
                name="Retail AIB RTX 4070 12GB",
                brand="MSI",
                chipset_search_term="RTX 4070",
                pcie_slot="PCIe_x16",
                pcie_lanes=16,
                tdp_watts=200,
                base_score=18000,
                vram_gb=12,
                is_legacy=False,
                is_reference_only=False,
                price=2599.00,
            )
        )
        seeded_mem_db.commit()

        live_items, discontinued_gpus = select_scrape_targets(seeded_mem_db)
        gpu_live_ids = {item[1] for item in live_items if item[0] == "GPU"}
        cpu_live_ids = {item[1] for item in live_items if item[0] == "CPU"}
        discontinued_ids = {gpu.gpu_id for gpu in discontinued_gpus}

        assert "ref_cpu_anchor" not in cpu_live_ids
        assert "ref_gpu_anchor" not in gpu_live_ids
        assert "ref_gpu_anchor" not in discontinued_ids

        assert "retail_cpu_sample" in cpu_live_ids
        assert "retail_gpu_sample" in gpu_live_ids
        assert "rtx_4070_dual" not in gpu_live_ids
        assert len(gpu_live_ids) == 23
        assert len(cpu_live_ids) == 30

    def test_select_scrape_targets_preserves_null_is_reference_only_and_excludes_true(self):
        """Legacy schemas with NULL is_reference_only keep NULL rows eligible while excluding TRUE."""
        mem_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        LegacySession = sessionmaker(autocommit=False, autoflush=False, bind=mem_engine)
        db = LegacySession()
        try:
            with mem_engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        CREATE TABLE cpu (
                            cpu_id VARCHAR(50) PRIMARY KEY,
                            model_id VARCHAR(50),
                            name VARCHAR(100) NOT NULL,
                            brand VARCHAR(50),
                            socket VARCHAR(20) NOT NULL,
                            tdp_watts INTEGER NOT NULL,
                            base_score INTEGER NOT NULL,
                            pcie_gen INTEGER,
                            is_reference_only BOOLEAN DEFAULT FALSE,
                            price NUMERIC(7, 2) NOT NULL
                        )
                        """
                    )
                )
                conn.execute(
                    text(
                        """
                        CREATE TABLE gpu (
                            gpu_id VARCHAR(50) PRIMARY KEY,
                            model_id VARCHAR(50),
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
                            is_legacy BOOLEAN DEFAULT FALSE,
                            is_reference_only BOOLEAN DEFAULT FALSE,
                            price NUMERIC(7, 2) NOT NULL
                        )
                        """
                    )
                )

                cpu_rows = [
                    ("cpu_null", "Legacy Null CPU", None),
                    ("cpu_false", "Explicit False CPU", 0),
                    ("cpu_true", "Explicit True CPU", 1),
                ]
                for cpu_id, name, is_ref in cpu_rows:
                    conn.execute(
                        text(
                            """
                            INSERT INTO cpu (
                                cpu_id, model_id, name, brand, socket,
                                tdp_watts, base_score, pcie_gen, is_reference_only, price
                            ) VALUES (
                                :cpu_id, NULL, :name, 'Intel', 'LGA1700',
                                65, 19000, 4, :is_ref, 500.00
                            )
                            """
                        ),
                        {"cpu_id": cpu_id, "name": name, "is_ref": is_ref},
                    )

                gpu_rows = [
                    ("gpu_null_live", "Legacy Null Live GPU", 0, None),
                    ("gpu_false_live", "Explicit False Live GPU", 0, 0),
                    ("gpu_true_live", "Explicit True Live GPU", 0, 1),
                    ("gpu_null_legacy", "Legacy Null Discontinued GPU", 1, None),
                    ("gpu_true_legacy", "Explicit True Discontinued GPU", 1, 1),
                ]
                for gpu_id, name, is_legacy, is_ref in gpu_rows:
                    conn.execute(
                        text(
                            """
                            INSERT INTO gpu (
                                gpu_id, model_id, name, brand, chipset_search_term,
                                pcie_slot, pcie_lanes, tdp_watts, base_score, vram_gb,
                                is_legacy, is_reference_only, price
                            ) VALUES (
                                :gpu_id, NULL, :name, 'NVIDIA', :name,
                                'PCIe_x16', 16, 170, 15000, 8,
                                :is_legacy, :is_ref, 1500.00
                            )
                            """
                        ),
                        {
                            "gpu_id": gpu_id,
                            "name": name,
                            "is_legacy": is_legacy,
                            "is_ref": is_ref,
                        },
                    )

                null_cpu_count = conn.execute(
                    text("SELECT COUNT(*) FROM cpu WHERE is_reference_only IS NULL")
                ).scalar_one()
                null_gpu_count = conn.execute(
                    text("SELECT COUNT(*) FROM gpu WHERE is_reference_only IS NULL")
                ).scalar_one()
                assert null_cpu_count == 1
                assert null_gpu_count == 2

            live_items, discontinued_gpus = select_scrape_targets(db)
            cpu_live_ids = {item[1] for item in live_items if item[0] == "CPU"}
            gpu_live_ids = {item[1] for item in live_items if item[0] == "GPU"}
            discontinued_ids = {gpu.gpu_id for gpu in discontinued_gpus}

            assert cpu_live_ids == {"cpu_null", "cpu_false"}
            assert gpu_live_ids == {"gpu_null_live", "gpu_false_live"}
            assert discontinued_ids == {"gpu_null_legacy"}
            assert "cpu_true" not in cpu_live_ids
            assert "gpu_true_live" not in gpu_live_ids
            assert "gpu_true_live" not in discontinued_ids
            assert "gpu_true_legacy" not in gpu_live_ids
            assert "gpu_true_legacy" not in discontinued_ids
        finally:
            db.close()
            mem_engine.dispose()
