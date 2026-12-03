"""
backend/tests/test_phase25_batch1_batch2.py

Phase 2.5 Batch 1 + Batch 2 Regression Test Suite:
- Batch 1A: Optional ORM spec columns persist as SQL NULL (no fabricated defaults),
  legacy PostgreSQL/SQLite migrations remove server-side defaults cleanly while
  preserving rows and operational defaults.
- Batch 1B: Canonical CPU/GPU foreign keys enforced in DB and seeder validation,
  orphan detection reports and preserves offending rows before adding constraints.
- Batch 1C: Deterministic multi-platform live pricing (lowest valid LIVE wins
  regardless of DB row order, outlier rejection, ESTIMATED/UNAVAILABLE never
  override LIVE, ScrapedPrice.is_available defaults to False).
- Batch 1D: Development secret read from environment without hardcoded fallback.
- Batch 2A-C: Full hardware names (no truncation), 12 provenanced vs 7 anchor
  classification, live /evaluation/metrics single source of truth ignoring stale
  artifacts, and empty holdout status.
"""

import json
import os
import shutil
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("SQLALCHEMY_DATABASE_URL", "sqlite:///:memory:")

from app import models
from app.compatibility import STATUS_UNVERIFIED, evaluate_build_compatibility
from app.database import enable_sqlite_foreign_keys
from app.evaluate_accuracy import (
    DEFAULT_CALIBRATION_DATASET,
    DEFAULT_HOLDOUT_DATASET,
    PROVENANCE_CALIBRATION_IN_SAMPLE,
    PROVENANCE_INTERNAL_CALIBRATION_ANCHOR,
    _compute_regression_metrics,
    evaluate_dataset,
)
from app import main as app_main
from app import migrations as app_migrations
from app.migrations import (
    OrphanReferenceError,
    SPEC_COLUMNS_TO_DROP_DEFAULT,
    detect_canonical_orphans,
    migrate_postgresql_schema,
    migrate_sqlite_schema,
    plan_postgresql_migrations,
    run_schema_migrations,
)


def _make_sqlite_engine(db_path: Path, enforce_fk: bool = True):
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    if enforce_fk:
        enable_sqlite_foreign_keys(eng)
    return eng


# ==============================================================================
# BATCH 1A & 1B: ORM DEFAULTS, FOREIGN KEYS & MIGRATIONS
# ==============================================================================
class TestDatabaseIntegrityAndMigrations:
    def test_optional_orm_specs_remain_sql_null_and_trigger_unverified(self, tmp_path):
        eng = _make_sqlite_engine(tmp_path / "fresh_nulls.db", enforce_fk=True)
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)
        db = Session()
        try:
            cpu_model = models.CPUModel(
                model_id="cm_minimal",
                name="Minimal CPU Model",
                brand="AMD",
                socket="AM5",
                tdp_watts=65,
                base_score=20000,
            )
            gpu_model = models.GPUModel(
                model_id="gm_minimal",
                name="Minimal GPU Model",
                brand="NVIDIA",
                base_score=15000,
                tdp_watts=150,
                vram_gb=12,
            )
            db.add_all([cpu_model, gpu_model])
            db.flush()

            cpu = models.CPU(
                cpu_id="cpu_minimal",
                model_id="cm_minimal",
                name="Minimal CPU",
                socket="AM5",
                tdp_watts=65,
                base_score=20000,
                price=500.0,
            )
            mobo = models.Motherboard(
                mobo_id="mobo_minimal",
                name="Minimal Mobo",
                socket="AM5",
                form_factor="MATX",
                ram_type="DDR5",
                price=450.0,
            )
            gpu = models.GPU(
                gpu_id="gpu_minimal",
                model_id="gm_minimal",
                name="Minimal GPU",
                pcie_slot="PCIe 4.0 x16",
                tdp_watts=150,
                base_score=15000,
                price=1500.0,
            )
            cooler = models.Cooler(
                cooler_id="cooler_minimal",
                name="Minimal Cooler",
                socket_list="AM5",
                max_tdp=120,
                price=100.0,
            )
            case = models.Case(
                case_id="case_minimal",
                name="Minimal Case",
                form_factor="MATX",
                airflow_coef=1.0,
                price=180.0,
            )
            ram = models.RAM(
                ram_id="ram_minimal",
                name="Minimal RAM",
                ram_type="DDR5",
                capacity_gb=16,
                speed_mhz=5600,
                price=220.0,
            )
            storage = models.Storage(
                storage_id="ssd_minimal",
                name="Minimal SSD",
                type="NVMe_M2",
                capacity_gb=1000,
                price=250.0,
            )
            psu = models.PSU(
                psu_id="psu_minimal",
                name="Minimal PSU",
                wattage=650,
                efficiency="80+ Bronze",
                price=230.0,
            )
            scraped = models.ScrapedPrice(
                model_key="gpu_minimal",
                platform="Shopee",
                price_rm=1450.0,
                shipping_rm=0.0,
            )
            db.add_all([cpu, mobo, gpu, cooler, case, ram, storage, psu, scraped])
            db.commit()
            db.expire_all()

            # Operational defaults must remain intact
            assert cpu_model.is_reference_only is False
            assert cpu.is_reference_only is False
            assert gpu_model.is_reference_only is False
            assert gpu.is_reference_only is False
            assert gpu.is_legacy is False
            assert scraped.is_available is False
            assert scraped.data_status == "UNAVAILABLE"

            # Verify raw SQL persistence of NULLs (zero fabricated defaults)
            raw_cpu_model = db.execute(text("SELECT pcie_gen FROM cpu_model WHERE model_id='cm_minimal'")).fetchone()
            raw_cpu = db.execute(text("SELECT pcie_gen FROM cpu WHERE cpu_id='cpu_minimal'")).fetchone()
            raw_mobo = db.execute(text(
                "SELECT has_usb_c_header, max_recommended_cpu_tdp, vrm_heatsink, pcie_gen, m2_slots_count "
                "FROM motherboard WHERE mobo_id='mobo_minimal'"
            )).fetchone()
            raw_gpu_model = db.execute(text(
                "SELECT pcie_gen, pcie_lanes, power_connector, min_pcie_cables "
                "FROM gpu_model WHERE model_id='gm_minimal'"
            )).fetchone()
            raw_gpu = db.execute(text(
                "SELECT pcie_lanes, power_connector, min_pcie_cables FROM gpu WHERE gpu_id='gpu_minimal'"
            )).fetchone()
            raw_cooler = db.execute(text("SELECT max_ram_clearance_mm FROM cooler WHERE cooler_id='cooler_minimal'")).fetchone()
            raw_case = db.execute(text(
                'SELECT supported_psu_form_factors, max_psu_len_mm, max_gpu_slots, has_front_usb_c '
                'FROM "case" WHERE case_id=\'case_minimal\''
            )).fetchone()
            raw_ram = db.execute(text("SELECT height_mm, channels FROM ram WHERE ram_id='ram_minimal'")).fetchone()
            raw_psu = db.execute(text(
                "SELECT form_factor, length_mm, has_12vhpwr, atx_version, pcie_8pin_count "
                "FROM psu WHERE psu_id='psu_minimal'"
            )).fetchone()

            for row in (raw_cpu_model, raw_cpu, raw_mobo, raw_gpu_model, raw_gpu, raw_cooler, raw_case, raw_ram, raw_psu):
                assert all(v is None for v in row), f"Expected all NULL optional specs, got {row}"

            # Compatibility evaluation must treat omitted specs as UNVERIFIED, never compatible
            compat = evaluate_build_compatibility(cpu, mobo, gpu, cooler, case, ram, psu, storage)
            assert compat["overall_status"] == STATUS_UNVERIFIED
            assert compat["is_compatible"] is False
            assert compat["has_unverified"] is True
        finally:
            db.close()
            eng.dispose()

    def test_existing_sqlite_migration_removes_server_defaults_and_adds_fks(self, tmp_path):
        db_path = tmp_path / "legacy_sqlite.db"
        eng = _make_sqlite_engine(db_path, enforce_fk=True)
        try:
            # Create a legacy schema WITH old fabricated server defaults and WITHOUT FKs on cpu/gpu
            with eng.begin() as conn:
                conn.execute(text("""
                    CREATE TABLE cpu_model (
                        model_id VARCHAR(50) PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        brand VARCHAR(20) NOT NULL,
                        architecture VARCHAR(50),
                        socket VARCHAR(20) NOT NULL,
                        tdp_watts INT NOT NULL,
                        base_score INT NOT NULL,
                        pcie_gen INT DEFAULT 4,
                        cores_total INT,
                        threads_total INT,
                        is_reference_only BOOLEAN NOT NULL DEFAULT 0
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE gpu_model (
                        model_id VARCHAR(50) PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        brand VARCHAR(20) NOT NULL,
                        architecture VARCHAR(50),
                        base_score INT NOT NULL,
                        tdp_watts INT NOT NULL,
                        vram_gb INT NOT NULL,
                        bus_width_bits INT,
                        pcie_gen INT DEFAULT 4,
                        pcie_lanes INT DEFAULT 16,
                        power_connector VARCHAR(50) DEFAULT '8-pin',
                        min_pcie_cables INT DEFAULT 1,
                        chipset_search_term VARCHAR(50),
                        is_reference_only BOOLEAN NOT NULL DEFAULT 0
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE cpu (
                        cpu_id VARCHAR(50) PRIMARY KEY,
                        model_id VARCHAR(50),
                        name VARCHAR(100) NOT NULL,
                        brand VARCHAR(50),
                        socket VARCHAR(20) NOT NULL,
                        tdp_watts INT NOT NULL,
                        base_score INT NOT NULL,
                        pcie_gen INT DEFAULT 4,
                        is_reference_only BOOLEAN NOT NULL DEFAULT 0,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE gpu (
                        gpu_id VARCHAR(50) PRIMARY KEY,
                        model_id VARCHAR(50),
                        name VARCHAR(100) NOT NULL,
                        brand VARCHAR(50),
                        chipset_search_term VARCHAR(50),
                        pcie_slot VARCHAR(20) NOT NULL,
                        pcie_lanes INT DEFAULT 16,
                        tdp_watts INT NOT NULL,
                        base_score INT NOT NULL,
                        vram_gb INT,
                        length_mm INT,
                        fan_count INT,
                        slot_thickness NUMERIC(3,1),
                        power_connector VARCHAR(20) DEFAULT '8-pin',
                        min_pcie_cables INT DEFAULT 1,
                        is_legacy BOOLEAN DEFAULT 0,
                        is_reference_only BOOLEAN NOT NULL DEFAULT 0,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE ram (
                        ram_id VARCHAR(50) PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        ram_type VARCHAR(10) NOT NULL,
                        capacity_gb INT NOT NULL,
                        speed_mhz INT NOT NULL,
                        height_mm INT DEFAULT 34,
                        channels INT DEFAULT 2,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE cooler (
                        cooler_id VARCHAR(50) PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        socket_list VARCHAR NOT NULL,
                        max_tdp INT NOT NULL,
                        height_mm INT,
                        type VARCHAR(20),
                        rad_size_mm INT,
                        max_ram_clearance_mm INT DEFAULT 999,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE motherboard (
                        mobo_id VARCHAR(50) PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        socket VARCHAR(20) NOT NULL,
                        form_factor VARCHAR(20) NOT NULL,
                        ram_type VARCHAR(10) NOT NULL,
                        has_usb_c_header BOOLEAN DEFAULT 0,
                        max_recommended_cpu_tdp INT DEFAULT 150,
                        vrm_heatsink BOOLEAN DEFAULT 1,
                        pcie_gen INT DEFAULT 4,
                        m2_slots_count INT DEFAULT 2,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE "case" (
                        case_id VARCHAR(50) PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        form_factor VARCHAR(20) NOT NULL,
                        airflow_coef NUMERIC(3,2) NOT NULL,
                        supported_psu_form_factors VARCHAR(50) DEFAULT 'ATX',
                        max_psu_len_mm INT DEFAULT 180,
                        max_gpu_slots NUMERIC(3,1) DEFAULT 3.0,
                        max_gpu_len_mm INT,
                        max_cooler_height_mm INT,
                        max_radiator_mm INT,
                        has_front_usb_c BOOLEAN DEFAULT 0,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE psu (
                        psu_id VARCHAR(50) PRIMARY KEY,
                        name VARCHAR(100) NOT NULL,
                        wattage INT NOT NULL,
                        efficiency VARCHAR(20) NOT NULL,
                        form_factor VARCHAR(20) DEFAULT 'ATX',
                        length_mm INT DEFAULT 140,
                        has_12vhpwr BOOLEAN DEFAULT 0,
                        atx_version VARCHAR(20) DEFAULT 'ATX 2.0',
                        pcie_8pin_count INT DEFAULT 2,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE scraped_price (
                        price_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        model_key VARCHAR(50) NOT NULL,
                        platform VARCHAR(20) NOT NULL,
                        price_rm NUMERIC(7,2) NOT NULL,
                        shipping_rm NUMERIC(5,2) NOT NULL,
                        is_available BOOLEAN DEFAULT 1,
                        sample_count INT DEFAULT 1,
                        data_status VARCHAR(20) NOT NULL DEFAULT 'UNAVAILABLE',
                        last_verified_at DATETIME
                    );
                """))
                conn.execute(text("INSERT INTO cpu_model VALUES ('cm_1', 'Core i5', 'Intel', 'Alder Lake', 'LGA1700', 65, 19500, 4, 6, 12, 0);"))
                conn.execute(text("INSERT INTO gpu_model VALUES ('gm_1', 'RTX 4060', 'NVIDIA', 'Ada', 10500, 115, 8, 128, 4, 8, '8-pin', 1, 'RTX 4060', 0);"))
                conn.execute(text("INSERT INTO cpu VALUES ('c_legacy', 'cm_1', 'Existing i5', 'Intel', 'LGA1700', 65, 19500, 4, 0, 500.0);"))
                conn.execute(text("INSERT INTO gpu VALUES ('g_legacy', 'gm_1', 'Existing 4060', 'Zotac', 'RTX 4060', 'PCIe 4.0', 8, 115, 10500, 8, 222, 2, 2.0, '8-pin', 1, 0, 0, 1399.0);"))
                conn.execute(text("INSERT INTO ram VALUES ('r_legacy', 'Existing RAM', 'DDR4', 16, 3200, 34, 2, 180.0);"))
                conn.execute(text("INSERT INTO motherboard VALUES ('m_legacy', 'Existing Mobo', 'LGA1700', 'MATX', 'DDR4', 0, 150, 1, 4, 2, 400.0);"))
                conn.execute(text('INSERT INTO "case" VALUES (\'case_legacy\', \'Existing Case\', \'MATX\', 1.0, \'ATX\', 180, 3.0, 320, 160, 240, 0, 200.0);'))
                conn.execute(text("INSERT INTO psu VALUES ('p_legacy', 'Existing PSU', 650, '80+ Bronze', 'ATX', 140, 0, 'ATX 2.0', 2, 250.0);"))

            report = run_schema_migrations(eng, raise_on_orphans=True)
            for rebuilt in ("ram", "cpu", "gpu", "motherboard", "case", "psu", "scraped_price"):
                assert rebuilt in report["rebuilt_tables"]
            assert "fk_cpu_model_id" in report["added_constraints"]
            assert "fk_gpu_model_id" in report["added_constraints"]

            with eng.connect() as conn:
                # 1. Existing records survived intact
                assert conn.execute(text("SELECT name FROM cpu WHERE cpu_id='c_legacy'")).scalar() == "Existing i5"
                assert conn.execute(text("SELECT name FROM gpu WHERE gpu_id='g_legacy'")).scalar() == "Existing 4060"
                assert conn.execute(text("SELECT height_mm FROM ram WHERE ram_id='r_legacy'")).scalar() == 34
                assert conn.execute(text('SELECT max_psu_len_mm FROM "case" WHERE case_id=\'case_legacy\'')).scalar() == 180

                # 2. All legacy spec defaults removed in schema AND on raw SQL insert
                for tbl in ("cpu_model", "gpu_model", "cpu", "gpu", "ram", "cooler", "motherboard", "case", "psu"):
                    dflts = {r[1]: r[4] for r in conn.execute(text(f"PRAGMA table_info('{tbl}')")).fetchall()}
                    for spec_tbl, spec_col in SPEC_COLUMNS_TO_DROP_DEFAULT:
                        if spec_tbl == tbl and spec_col in dflts:
                            assert dflts[spec_col] is None, f"{tbl}.{spec_col} still has default {dflts[spec_col]}"

                conn.execute(text('INSERT INTO "case" (case_id, name, form_factor, airflow_coef, price) VALUES (\'case_new_raw\', \'Raw Case\', \'MATX\', 1.0, 190.0);'))
                raw_case = conn.execute(text('SELECT supported_psu_form_factors, max_psu_len_mm, max_gpu_slots, has_front_usb_c FROM "case" WHERE case_id=\'case_new_raw\'')).fetchone()
                assert raw_case == (None, None, None, None)

                conn.execute(text("INSERT INTO ram (ram_id, name, ram_type, capacity_gb, speed_mhz, price) VALUES ('r_new_raw', 'Raw RAM', 'DDR4', 16, 3200, 150.0);"))
                raw_inserted = conn.execute(text("SELECT height_mm, channels FROM ram WHERE ram_id='r_new_raw'")).fetchone()
                assert raw_inserted == (None, None)

                # 3. ScrapedPrice.is_available server default corrected to 0
                sp_dflts = {r[1]: r[4] for r in conn.execute(text("PRAGMA table_info('scraped_price')")).fetchall()}
                assert str(sp_dflts["is_available"]) in ("0", "false", "FALSE")
                conn.execute(text("INSERT INTO scraped_price (model_key, platform, price_rm, shipping_rm, data_status) VALUES ('g_legacy', 'Shopee', 1000.0, 0.0, 'UNAVAILABLE');"))
                assert conn.execute(text("SELECT is_available FROM scraped_price WHERE model_key='g_legacy'")).scalar() == 0

                # 4. FK constraints are now enforced in migrated SQLite schema
                cpu_fks = conn.execute(text("PRAGMA foreign_key_list('cpu')")).fetchall()
                gpu_fks = conn.execute(text("PRAGMA foreign_key_list('gpu')")).fetchall()
                assert any(r[2] == "cpu_model" and r[3] == "model_id" and r[4] == "model_id" for r in cpu_fks)
                assert any(r[2] == "gpu_model" and r[3] == "model_id" and r[4] == "model_id" for r in gpu_fks)

                with pytest.raises(IntegrityError):
                    conn.execute(text("INSERT INTO gpu (gpu_id, model_id, name, pcie_slot, tdp_watts, base_score, price) VALUES ('g_bad', 'missing_gm', 'Bad', 'PCIe 4.0', 115, 10000, 999.0);"))

            # 5. Re-running migration is idempotent
            report2 = run_schema_migrations(eng, raise_on_orphans=True)
            assert report2["rebuilt_tables"] == []
            assert report2["dropped_defaults"] == []
            assert report2["added_constraints"] == []
        finally:
            eng.dispose()

    def test_postgresql_migration_planner_drops_defaults_and_adds_fks_safely(self):
        legacy_pg_defaults = {
            (tbl, col): "4" for tbl, col in SPEC_COLUMNS_TO_DROP_DEFAULT
        }
        legacy_pg_defaults[("scraped_price", "is_available")] = "true"

        clean_plan = plan_postgresql_migrations(
            existing_defaults=legacy_pg_defaults,
            existing_fks={"cpu": [], "gpu": []},
            orphans={"cpu": [], "gpu": []},
        )
        assert len(clean_plan["dropped_defaults"]) == len(SPEC_COLUMNS_TO_DROP_DEFAULT)
        assert 'ALTER TABLE "case" ALTER COLUMN max_psu_len_mm DROP DEFAULT;' in clean_plan["statements"]
        assert "ALTER TABLE motherboard ALTER COLUMN m2_slots_count DROP DEFAULT;" in clean_plan["statements"]
        assert "ALTER TABLE scraped_price ALTER COLUMN is_available SET DEFAULT FALSE;" in clean_plan["statements"]
        assert "ALTER TABLE cpu ADD CONSTRAINT fk_cpu_model_id FOREIGN KEY (model_id) REFERENCES cpu_model(model_id);" in clean_plan["statements"]
        assert "ALTER TABLE gpu ADD CONSTRAINT fk_gpu_model_id FOREIGN KEY (model_id) REFERENCES gpu_model(model_id);" in clean_plan["statements"]

        orphan_plan = plan_postgresql_migrations(
            existing_defaults={},
            existing_fks={"cpu": [], "gpu": []},
            orphans={"cpu": [{"product_id": "bad_cpu", "model_id": "missing_cm"}], "gpu": []},
        )
        assert "fk_cpu_model_id" in orphan_plan["skipped_constraints"]
        assert "fk_gpu_model_id" in orphan_plan["added_constraints"]

    def test_canonical_fk_and_seeder_reject_invalid_model_references(self, tmp_path):
        db_path = tmp_path / "fk_and_seed.db"
        eng = _make_sqlite_engine(db_path, enforce_fk=True)
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)
        db = Session()
        try:
            # Valid fixture sync works
            app_main._seed_database_from_dir(db, app_main.DATA_DIR, clean=True)
            initial_cpu_count = db.query(models.CPU).count()
            assert initial_cpu_count == 29

            # DB FK rejects direct invalid CPU / GPU insert
            with pytest.raises(IntegrityError):
                db.add(models.CPU(
                    cpu_id="invalid_cpu_direct",
                    model_id="nonexistent_cpu_model",
                    name="Bad CPU",
                    socket="AM4",
                    tdp_watts=65,
                    base_score=10000,
                    price=300.0,
                ))
                db.commit()
            db.rollback()

            with pytest.raises(IntegrityError):
                db.add(models.GPU(
                    gpu_id="invalid_gpu_direct",
                    model_id="nonexistent_gpu_model",
                    name="Bad GPU",
                    pcie_slot="PCIe 4.0 x16",
                    tdp_watts=120,
                    base_score=10000,
                    price=1000.0,
                ))
                db.commit()
            db.rollback()

            # Prepare corrupted temporary fixture dir and ensure clean=True aborts BEFORE deleting DB rows
            bad_dir = tmp_path / "bad_fixtures"
            shutil.copytree(app_main.DATA_DIR, bad_dir)
            gpus_data = json.loads((bad_dir / "gpus.json").read_text(encoding="utf-8"))
            gpus_data[0]["model_id"] = "fake_gpu_model_999"
            bad_gpu_id = gpus_data[0]["gpu_id"]
            (bad_dir / "gpus.json").write_text(json.dumps(gpus_data), encoding="utf-8")

            with pytest.raises(HTTPException) as exc:
                app_main._seed_database_from_dir(db, bad_dir, clean=True)
            assert exc.value.status_code == 422
            detail_str = json.dumps(exc.value.detail)
            assert bad_gpu_id in detail_str
            assert "fake_gpu_model_999" in detail_str
            assert db.query(models.CPU).count() == initial_cpu_count
        finally:
            db.close()
            eng.dispose()

    def test_orphan_detection_reports_and_preserves_rows_without_silent_delete(self, tmp_path):
        db_path = tmp_path / "orphans.db"
        eng = _make_sqlite_engine(db_path, enforce_fk=True)
        try:
            with eng.begin() as conn:
                conn.execute(text("CREATE TABLE cpu_model (model_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, brand VARCHAR(20) NOT NULL, socket VARCHAR(20) NOT NULL, tdp_watts INT NOT NULL, base_score INT NOT NULL, is_reference_only BOOLEAN NOT NULL DEFAULT 0);"))
                conn.execute(text("CREATE TABLE gpu_model (model_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, brand VARCHAR(20) NOT NULL, base_score INT NOT NULL, tdp_watts INT NOT NULL, vram_gb INT NOT NULL, is_reference_only BOOLEAN NOT NULL DEFAULT 0);"))
                conn.execute(text("CREATE TABLE cpu (cpu_id VARCHAR(50) PRIMARY KEY, model_id VARCHAR(50), name VARCHAR(100) NOT NULL, brand VARCHAR(50), socket VARCHAR(20) NOT NULL, tdp_watts INT NOT NULL, base_score INT NOT NULL, pcie_gen INT, is_reference_only BOOLEAN NOT NULL DEFAULT 0, price NUMERIC(7,2) NOT NULL);"))
                conn.execute(text("CREATE TABLE gpu (gpu_id VARCHAR(50) PRIMARY KEY, model_id VARCHAR(50), name VARCHAR(100) NOT NULL, brand VARCHAR(50), chipset_search_term VARCHAR(50), pcie_slot VARCHAR(20) NOT NULL, pcie_lanes INT, tdp_watts INT NOT NULL, base_score INT NOT NULL, vram_gb INT, length_mm INT, fan_count INT, slot_thickness NUMERIC(3,1), power_connector VARCHAR(20), min_pcie_cables INT, is_legacy BOOLEAN DEFAULT 0, is_reference_only BOOLEAN NOT NULL DEFAULT 0, price NUMERIC(7,2) NOT NULL);"))
                conn.execute(text("INSERT INTO cpu VALUES ('orphan_cpu_1', 'missing_cpu_model_x', 'Orphan CPU', 'Intel', 'LGA1700', 65, 19000, NULL, 0, 500.0);"))
                conn.execute(text("INSERT INTO gpu VALUES ('orphan_gpu_1', 'missing_gpu_model_y', 'Orphan GPU', 'Zotac', 'RTX', 'PCIe 4.0', NULL, 120, 10000, 8, 220, 2, 2.0, NULL, NULL, 0, 0, 1200.0);"))

            with eng.connect() as conn:
                orphans = detect_canonical_orphans(conn)
                assert orphans["cpu"] == [{"product_id": "orphan_cpu_1", "model_id": "missing_cpu_model_x"}]
                assert orphans["gpu"] == [{"product_id": "orphan_gpu_1", "model_id": "missing_gpu_model_y"}]

            with pytest.raises(OrphanReferenceError) as exc:
                run_schema_migrations(eng, raise_on_orphans=True)
            assert "orphan_cpu_1" in str(exc.value)
            assert "missing_cpu_model_x" in str(exc.value)
            assert "orphan_gpu_1" in str(exc.value)
            assert "missing_gpu_model_y" in str(exc.value)

            # Non-raising startup mode must skip adding constraints and never delete/rewrite orphans
            non_fatal = run_schema_migrations(eng, raise_on_orphans=False)
            assert set(non_fatal["skipped_constraints"]) == {"fk_cpu_model_id", "fk_gpu_model_id"}
            with eng.connect() as conn:
                assert conn.execute(text("SELECT model_id FROM cpu WHERE cpu_id='orphan_cpu_1'")).scalar() == "missing_cpu_model_x"
                assert conn.execute(text("SELECT model_id FROM gpu WHERE gpu_id='orphan_gpu_1'")).scalar() == "missing_gpu_model_y"
        finally:
            eng.dispose()

    def test_sqlite_parent_rebuild_preserves_child_fks_and_operational_defaults(self, tmp_path):
        db_path = tmp_path / "sqlite_parent_child_fk.db"
        eng = _make_sqlite_engine(db_path, enforce_fk=True)
        try:
            with eng.begin() as conn:
                conn.execute(text("""
                    CREATE TABLE cpu_model (
                        model_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, brand VARCHAR(20) NOT NULL,
                        architecture VARCHAR(50), socket VARCHAR(20) NOT NULL, tdp_watts INT NOT NULL,
                        base_score INT NOT NULL, pcie_gen INT DEFAULT 4, cores_total INT, threads_total INT,
                        is_reference_only BOOLEAN NOT NULL DEFAULT 0
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE gpu_model (
                        model_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, brand VARCHAR(20) NOT NULL,
                        architecture VARCHAR(50), base_score INT NOT NULL, tdp_watts INT NOT NULL, vram_gb INT NOT NULL,
                        bus_width_bits INT, pcie_gen INT DEFAULT 4, pcie_lanes INT DEFAULT 16,
                        power_connector VARCHAR(50) DEFAULT '8-pin', min_pcie_cables INT DEFAULT 1,
                        chipset_search_term VARCHAR(50), is_reference_only BOOLEAN NOT NULL DEFAULT 0
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE cpu (
                        cpu_id VARCHAR(50) PRIMARY KEY, model_id VARCHAR(50) REFERENCES cpu_model(model_id),
                        name VARCHAR(100) NOT NULL, brand VARCHAR(50), socket VARCHAR(20) NOT NULL,
                        tdp_watts INT NOT NULL, base_score INT NOT NULL, pcie_gen INT,
                        is_reference_only BOOLEAN NOT NULL DEFAULT 0, price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE gpu (
                        gpu_id VARCHAR(50) PRIMARY KEY, model_id VARCHAR(50) REFERENCES gpu_model(model_id),
                        name VARCHAR(100) NOT NULL, brand VARCHAR(50), chipset_search_term VARCHAR(50),
                        pcie_slot VARCHAR(20) NOT NULL, pcie_lanes INT, tdp_watts INT NOT NULL,
                        base_score INT NOT NULL, vram_gb INT, length_mm INT, fan_count INT,
                        slot_thickness NUMERIC(3,1), power_connector VARCHAR(20), min_pcie_cables INT,
                        is_legacy BOOLEAN DEFAULT 0, is_reference_only BOOLEAN NOT NULL DEFAULT 0,
                        price NUMERIC(7,2) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE scraped_price (
                        price_id INTEGER PRIMARY KEY AUTOINCREMENT, model_key VARCHAR(50) NOT NULL,
                        platform VARCHAR(20) NOT NULL, price_rm NUMERIC(7,2) NOT NULL, shipping_rm NUMERIC(5,2) NOT NULL,
                        is_available BOOLEAN DEFAULT 1, sample_count INT DEFAULT 1,
                        data_status VARCHAR(20) NOT NULL DEFAULT 'UNAVAILABLE', last_verified_at DATETIME
                    );
                """))
                conn.execute(text("INSERT INTO cpu_model VALUES ('cm_1', 'i5', 'Intel', 'Alder', 'LGA1700', 65, 19500, 4, 6, 12, 0);"))
                conn.execute(text("INSERT INTO gpu_model VALUES ('gm_1', 'RTX 4060', 'NVIDIA', 'Ada', 10500, 115, 8, 128, 4, 16, '8-pin', 1, 'RTX 4060', 0);"))
                conn.execute(text("INSERT INTO cpu VALUES ('c_1', 'cm_1', 'i5 retail', 'Intel', 'LGA1700', 65, 19500, NULL, 0, 500.0);"))
                conn.execute(text("INSERT INTO gpu VALUES ('g_1', 'gm_1', '4060 retail', 'Zotac', 'RTX 4060', 'PCIe 4.0', NULL, 115, 10500, 8, 222, 2, 2.0, NULL, NULL, 0, 0, 1399.0);"))

            with eng.connect() as conn:
                rep = migrate_sqlite_schema(conn, raise_on_orphans=True)
                assert "cpu_model" in rep["rebuilt_tables"]
                assert "gpu_model" in rep["rebuilt_tables"]
                assert "scraped_price" in rep["rebuilt_tables"]
                assert conn.in_transaction() is False
                assert conn.execute(text("PRAGMA foreign_keys;")).scalar() == 1
                conn.commit()

                # Operational SQL defaults preserved across rebuild
                cm_dflt = {r[1]: r[4] for r in conn.execute(text("PRAGMA table_info('cpu_model')")).fetchall()}
                sp_dflt = {r[1]: r[4] for r in conn.execute(text("PRAGMA table_info('scraped_price')")).fetchall()}
                assert cm_dflt["pcie_gen"] is None
                assert str(cm_dflt["is_reference_only"]) in ("0", "false", "FALSE")
                assert str(sp_dflt["is_available"]) in ("0", "false", "FALSE")
                assert str(sp_dflt["sample_count"]) == "1"
                assert "UNAVAILABLE" in str(sp_dflt["data_status"])

                # Child references survived & FKs remain enforced
                assert conn.execute(text("SELECT model_id FROM cpu WHERE cpu_id='c_1'")).scalar() == "cm_1"
                assert conn.execute(text("SELECT model_id FROM gpu WHERE gpu_id='g_1'")).scalar() == "gm_1"
                with pytest.raises(IntegrityError):
                    conn.execute(text("INSERT INTO cpu (cpu_id, model_id, name, socket, tdp_watts, base_score, price) VALUES ('c_bad', 'missing_cm', 'Bad', 'LGA1700', 65, 1000, 100.0);"))
                conn.rollback()

                # Idempotent second run
                rep2 = migrate_sqlite_schema(conn, raise_on_orphans=True)
                assert rep2["rebuilt_tables"] == []
                assert conn.in_transaction() is False
                assert app_migrations._sqlite_get_fk_pragma(conn) is True
        finally:
            eng.dispose()

    def test_sqlite_fk_violation_and_forced_failure_rollback_and_restore_pragma(self, tmp_path, monkeypatch):
        # 1. Database-wide PRAGMA foreign_key_check catches orphan inside transaction and rolls back
        db_fk_fail = tmp_path / "sqlite_fk_check_rollback.db"
        eng1 = _make_sqlite_engine(db_fk_fail, enforce_fk=True)
        try:
            with eng1.connect() as setup_conn:
                app_migrations._sqlite_set_fk_pragma(setup_conn, False)
                with setup_conn.begin():
                    setup_conn.execute(text("CREATE TABLE cpu_model (model_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, brand VARCHAR(20) NOT NULL, architecture VARCHAR(50), socket VARCHAR(20) NOT NULL, tdp_watts INT NOT NULL, base_score INT NOT NULL, pcie_gen INT DEFAULT 4, cores_total INT, threads_total INT, is_reference_only BOOLEAN NOT NULL DEFAULT 0);"))
                    setup_conn.execute(text("CREATE TABLE cpu (cpu_id VARCHAR(50) PRIMARY KEY, model_id VARCHAR(50) REFERENCES cpu_model(model_id), name VARCHAR(100) NOT NULL, brand VARCHAR(50), socket VARCHAR(20) NOT NULL, tdp_watts INT NOT NULL, base_score INT NOT NULL, pcie_gen INT, is_reference_only BOOLEAN NOT NULL DEFAULT 0, price NUMERIC(7,2) NOT NULL);"))
                    setup_conn.execute(text("CREATE TABLE ram (ram_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, ram_type VARCHAR(10) NOT NULL, capacity_gb INT NOT NULL, speed_mhz INT NOT NULL, height_mm INT DEFAULT 34, channels INT DEFAULT 2, price NUMERIC(7,2) NOT NULL);"))
                    setup_conn.execute(text("INSERT INTO cpu VALUES ('c_broken', 'ghost_model', 'Ghost', 'Intel', 'LGA1700', 65, 19000, NULL, 0, 400.0);"))
                    setup_conn.execute(text("INSERT INTO ram VALUES ('r_orig', 'Kit 1', 'DDR4', 16, 3200, 34, 2, 180.0);"))
                app_migrations._sqlite_set_fk_pragma(setup_conn, True)

            # Reconnect on fresh connection where PRAGMA foreign_keys = ON
            with eng1.connect() as conn:
                assert app_migrations._sqlite_get_fk_pragma(conn) is True
                with pytest.raises(RuntimeError) as exc:
                    migrate_sqlite_schema(conn, raise_on_orphans=False)
                assert "foreign_key_check" in str(exc.value)
                assert conn.in_transaction() is False
                assert app_migrations._sqlite_get_fk_pragma(conn) is True

                # Rollback preserved prior defaults & rows with no __migrate_* leftovers
                ram_dflts = {r[1]: r[4] for r in conn.execute(text("PRAGMA table_info('ram')")).fetchall()}
                cm_dflts = {r[1]: r[4] for r in conn.execute(text("PRAGMA table_info('cpu_model')")).fetchall()}
                assert str(ram_dflts["height_mm"]) == "34"
                assert str(cm_dflts["pcie_gen"]) == "4"
                assert conn.execute(text("SELECT name FROM sqlite_master WHERE name LIKE '__migrate_%'")).fetchall() == []
        finally:
            eng1.dispose()

        # 2. Forced mid-migration failure on 2nd table rolls back 1st table rebuild completely
        db_mid_fail = tmp_path / "sqlite_mid_fail_rollback.db"
        eng2 = _make_sqlite_engine(db_mid_fail, enforce_fk=True)
        try:
            with eng2.begin() as conn:
                conn.execute(text("CREATE TABLE ram (ram_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, ram_type VARCHAR(10) NOT NULL, capacity_gb INT NOT NULL, speed_mhz INT NOT NULL, height_mm INT DEFAULT 34, channels INT DEFAULT 2, price NUMERIC(7,2) NOT NULL);"))
                conn.execute(text("CREATE TABLE cooler (cooler_id VARCHAR(50) PRIMARY KEY, name VARCHAR(100) NOT NULL, socket_list VARCHAR NOT NULL, max_tdp INT NOT NULL, height_mm INT, type VARCHAR(20), rad_size_mm INT, max_ram_clearance_mm INT DEFAULT 999, price NUMERIC(7,2) NOT NULL);"))
                conn.execute(text("INSERT INTO ram VALUES ('r1', 'Kit 1', 'DDR4', 16, 3200, 34, 2, 180.0);"))
                conn.execute(text("INSERT INTO cooler VALUES ('cl1', 'Cooler 1', 'AM4', 150, 150, 'Air', NULL, 999, 100.0);"))

            orig_rebuild = app_migrations._rebuild_sqlite_table
            call_count = {"n": 0}

            def failing_on_second(c, table_name, include_fks):
                call_count["n"] += 1
                if call_count["n"] >= 2:
                    raise RuntimeError("Simulated mid-migration crash")
                return orig_rebuild(c, table_name, include_fks)

            monkeypatch.setattr(app_migrations, "_rebuild_sqlite_table", failing_on_second)
            with eng2.connect() as conn:
                with pytest.raises(RuntimeError, match="Simulated mid-migration crash"):
                    migrate_sqlite_schema(conn, raise_on_orphans=True)
                assert conn.in_transaction() is False
                assert app_migrations._sqlite_get_fk_pragma(conn) is True

                ram_dflts = {r[1]: r[4] for r in conn.execute(text("PRAGMA table_info('ram')")).fetchall()}
                cooler_dflts = {r[1]: r[4] for r in conn.execute(text("PRAGMA table_info('cooler')")).fetchall()}
                assert str(ram_dflts["height_mm"]) == "34"
                assert str(cooler_dflts["max_ram_clearance_mm"]) == "999"
                assert conn.execute(text("SELECT name FROM ram WHERE ram_id='r1'")).scalar() == "Kit 1"
                assert conn.execute(text("SELECT name FROM cooler WHERE cooler_id='cl1'")).scalar() == "Cooler 1"
                assert conn.execute(text("SELECT name FROM sqlite_master WHERE name LIKE '__migrate_%'")).fetchall() == []
        finally:
            eng2.dispose()

    def test_postgresql_migration_strict_vs_non_strict_orphan_handling(self, monkeypatch):
        class RecordingResult:
            def __init__(self, rows):
                self._rows = rows

            def fetchall(self):
                return self._rows

        class RecordingPostgresConn:
            def __init__(self):
                self.executed_sql = []
                self.commits = 0
                self.rollbacks = 0
                self._in_tx = True  # simulates SQLAlchemy autobegin during detection

            def in_transaction(self):
                return self._in_tx

            def commit(self):
                self.commits += 1
                self._in_tx = False

            def rollback(self):
                self.rollbacks += 1
                self._in_tx = False

            def execute(self, stmt):
                sql_str = str(stmt)
                self.executed_sql.append(sql_str)
                self._in_tx = True
                if "information_schema.columns" in sql_str:
                    return RecordingResult([
                        ("motherboard", "m2_slots_count", "2"),
                        ("scraped_price", "is_available", "true"),
                    ])
                return RecordingResult([])

        class FakeInspector:
            def has_table(self, _tbl):
                return True

            def get_foreign_keys(self, _tbl):
                return []

        cpu_orphans = {"cpu": [{"product_id": "orphan_c1", "model_id": "missing_cm"}], "gpu": []}
        monkeypatch.setattr(app_migrations, "detect_canonical_orphans", lambda _c: cpu_orphans)
        monkeypatch.setattr(app_migrations, "inspect", lambda _c: FakeInspector())

        # 1. Strict mode raises BEFORE any DDL executes and NEVER commits
        strict_conn = RecordingPostgresConn()
        with pytest.raises(OrphanReferenceError) as exc:
            migrate_postgresql_schema(strict_conn, raise_on_orphans=True)
        assert "orphan_c1" in str(exc.value)
        assert strict_conn.executed_sql == []
        assert strict_conn.commits == 0
        assert strict_conn.rollbacks == 1

        # 2. Non-strict mode skips only fk_cpu_model_id, never deletes/updates rows, applies safe DDL, and commits
        nonstrict_conn = RecordingPostgresConn()
        plan = migrate_postgresql_schema(nonstrict_conn, raise_on_orphans=False)
        assert "fk_cpu_model_id" in plan["skipped_constraints"]
        assert "fk_gpu_model_id" in plan["added_constraints"]
        assert nonstrict_conn.commits == 1
        assert all(not sql.strip().upper().startswith(("DELETE", "UPDATE")) for sql in nonstrict_conn.executed_sql)
        assert any("ALTER TABLE motherboard ALTER COLUMN m2_slots_count DROP DEFAULT;" in s for s in nonstrict_conn.executed_sql)
        assert any("ALTER TABLE scraped_price ALTER COLUMN is_available SET DEFAULT FALSE;" in s for s in nonstrict_conn.executed_sql)
        assert any("ADD CONSTRAINT fk_gpu_model_id" in s for s in nonstrict_conn.executed_sql)
        assert all("ADD CONSTRAINT fk_cpu_model_id" not in s for s in nonstrict_conn.executed_sql)


# ==============================================================================
# BATCH 1C & 1D: PRICING SELECTION & SECRET CONFIGURATION
# ==============================================================================
class TestPricingAndSecretConfiguration:
    def _new_session(self, tmp_path, name):
        eng = _make_sqlite_engine(tmp_path / name, enforce_fk=False)
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)
        return eng, Session()

    def test_lowest_live_price_wins_regardless_of_insertion_order(self, tmp_path):
        for order_tag, first_row, second_row in [
            ("shopee_cheaper_first", ("Shopee", 1250.0), ("Lazada", 1320.0)),
            ("shopee_cheaper_second", ("Lazada", 1320.0), ("Shopee", 1250.0)),
            ("lazada_cheaper_first", ("Lazada", 1190.0), ("Shopee", 1340.0)),
            ("lazada_cheaper_second", ("Shopee", 1340.0), ("Lazada", 1190.0)),
        ]:
            eng, db = self._new_session(tmp_path, f"{order_tag}.db")
            try:
                expected_platform, expected_price = min([first_row, second_row], key=lambda x: x[1])
                db.add(models.ScrapedPrice(
                    model_key="rtx_4060_twin", platform=first_row[0], price_rm=first_row[1],
                    shipping_rm=0.0, data_status="LIVE", is_available=True, sample_count=3,
                ))
                db.flush()
                db.add(models.ScrapedPrice(
                    model_key="rtx_4060_twin", platform=second_row[0], price_rm=second_row[1],
                    shipping_rm=0.0, data_status="LIVE", is_available=True, sample_count=3,
                ))
                db.commit()

                pmap = app_main.get_effective_price_map(db)
                details = app_main.resolve_price_details("rtx_4060_twin", 1399.0, pmap)
                assert details["is_live_price"] is True
                assert details["is_available"] is True
                assert details["data_status"] == "LIVE"
                assert details["price"] == expected_price
                assert details["best_platform"] == expected_platform
                assert details["platform"] == expected_platform
            finally:
                db.close()
                eng.dispose()

    def test_outliers_estimated_and_unavailable_cannot_override_live_or_default_available(self, tmp_path):
        eng, db = self._new_session(tmp_path, "pricing_edges.db")
        try:
            msrp = 1399.0  # 65% outlier floor = 909.35

            # Case 1: Shopee outlier LIVE (RM 120) inserted alongside valid Lazada LIVE (RM 1350) -> Lazada wins
            db.add(models.ScrapedPrice(
                model_key="gpu_outlier_vs_live", platform="Shopee", price_rm=120.0,
                shipping_rm=0.0, data_status="LIVE", is_available=True,
            ))
            db.add(models.ScrapedPrice(
                model_key="gpu_outlier_vs_live", platform="Lazada", price_rm=1350.0,
                shipping_rm=0.0, data_status="LIVE", is_available=True,
            ))

            # Case 2: Cheaper ESTIMATED inserted after LIVE -> LIVE wins
            db.add(models.ScrapedPrice(
                model_key="gpu_live_vs_est", platform="Lazada", price_rm=1340.0,
                shipping_rm=0.0, data_status="LIVE", is_available=True,
            ))
            db.add(models.ScrapedPrice(
                model_key="gpu_live_vs_est", platform="Shopee", price_rm=1100.0,
                shipping_rm=0.0, data_status="ESTIMATED", is_available=False,
            ))

            # Case 3: Cheaper UNAVAILABLE inserted before LIVE -> LIVE wins
            db.add(models.ScrapedPrice(
                model_key="gpu_unavail_vs_live", platform="Shopee", price_rm=1050.0,
                shipping_rm=0.0, data_status="UNAVAILABLE", is_available=False,
            ))
            db.add(models.ScrapedPrice(
                model_key="gpu_unavail_vs_live", platform="Lazada", price_rm=1360.0,
                shipping_rm=0.0, data_status="LIVE", is_available=True,
            ))

            # Case 4: Omitted is_available on UNAVAILABLE record must default to False
            omitted = models.ScrapedPrice(
                model_key="gpu_omitted_avail", platform="Shopee", price_rm=1150.0,
                shipping_rm=0.0, data_status="UNAVAILABLE",
            )
            db.add(omitted)

            # Case 5: Only outlier below floor -> MSRP fallback, best_platform=None
            db.add(models.ScrapedPrice(
                model_key="gpu_only_outlier", platform="Shopee", price_rm=300.0,
                shipping_rm=0.0, data_status="LIVE", is_available=True,
            ))
            db.commit()

            assert omitted.is_available is False
            pmap = app_main.get_effective_price_map(db)

            d1 = app_main.resolve_price_details("gpu_outlier_vs_live", msrp, pmap)
            assert d1["is_live_price"] is True and d1["price"] == 1350.0 and d1["best_platform"] == "Lazada"

            d2 = app_main.resolve_price_details("gpu_live_vs_est", msrp, pmap)
            assert d2["is_live_price"] is True and d2["price"] == 1340.0 and d2["best_platform"] == "Lazada"

            d3 = app_main.resolve_price_details("gpu_unavail_vs_live", msrp, pmap)
            assert d3["is_live_price"] is True and d3["price"] == 1360.0 and d3["best_platform"] == "Lazada"

            d4 = app_main.resolve_price_details("gpu_omitted_avail", msrp, pmap)
            assert d4["is_live_price"] is False and d4["is_available"] is False and d4["best_platform"] is None and d4["price"] == msrp

            d5 = app_main.resolve_price_details("gpu_only_outlier", msrp, pmap)
            assert d5["is_live_price"] is False and d5["best_platform"] is None and d5["price"] == msrp
        finally:
            db.close()
            eng.dispose()

    def test_dev_secret_read_from_env_without_hardcoded_fallback(self, tmp_path, monkeypatch):
        main_src = (BACKEND_DIR / "app" / "main.py").read_text(encoding="utf-8")
        assert "ecobuild-dev-2026" not in main_src

        eng, db = self._new_session(tmp_path, "secret_test.db")
        try:
            monkeypatch.delenv("ECOBUILD_DEV_SECRET_KEY", raising=False)
            monkeypatch.delenv("DEV_SECRET_KEY", raising=False)
            assert app_main.get_dev_secret_key() is None
            with pytest.raises(HTTPException) as exc_unconfigured:
                app_main.get_developer_dashboard(secret_key="anything", db=db)
            assert exc_unconfigured.value.status_code == 503

            monkeypatch.setenv("ECOBUILD_DEV_SECRET_KEY", "test-secret-xyz")
            with pytest.raises(HTTPException) as exc_wrong:
                app_main.get_developer_dashboard(secret_key="wrong-key", db=db)
            assert exc_wrong.value.status_code == 403

            dashboard = app_main.get_developer_dashboard(secret_key="test-secret-xyz", db=db)
            assert "developer_telemetry" in dashboard
            assert "feedback_reports" in dashboard
        finally:
            db.close()
            eng.dispose()


# ==============================================================================
# BATCH 2: EVALUATION CONTRACT, PROVENANCE HONESTY & STALE GUARD
# ==============================================================================
class TestEvaluationContractAndProvenance:
    def test_full_hardware_names_preserved_without_truncation(self, tmp_path):
        eval_res = evaluate_dataset(dataset_path=DEFAULT_CALIBRATION_DATASET, offline=True)
        for case in eval_res["cases"]:
            assert case["hardware"] == f"{case['cpu_name']} + {case['gpu_name']}"

        # Explicit regression test with long synthetic CPU & GPU names (> 40 chars each)
        custom_data = tmp_path / "custom_data"
        shutil.copytree(BACKEND_DIR / "data", custom_data)
        long_cpu_name = "AMD Ryzen 9 7950X3D 16-Core Workstation Edition Processor"
        long_gpu_name = "ASUS ROG Strix GeForce RTX 4080 SUPER OC 16GB GDDR6X White Edition"

        cpus = json.loads((custom_data / "cpus.json").read_text(encoding="utf-8"))
        cpus[0]["name"] = long_cpu_name
        (custom_data / "cpus.json").write_text(json.dumps(cpus), encoding="utf-8")

        gpus = json.loads((custom_data / "gpus.json").read_text(encoding="utf-8"))
        gpus[0]["name"] = long_gpu_name
        (custom_data / "gpus.json").write_text(json.dumps(gpus), encoding="utf-8")

        bench_file = tmp_path / "long_name_bench.json"
        bench_file.write_text(
            json.dumps([
                {
                    "id": "VAL-LONG",
                    "dataset_role": "calibration_in_sample",
                    "measurement_origin": "direct_measurement",
                    "cpu_id": cpus[0]["cpu_id"],
                    "gpu_id": gpus[0]["gpu_id"],
                    "game_name": "Cyberpunk 2077",
                    "resolution": "1080p",
                    "ref_avg_fps": 100.0,
                    "ref_1pct_low": 80.0,
                    "provenance": {
                        "source_title": "Hardware Unboxed",
                        "publisher": "Hardware Unboxed",
                        "preset": "Ultra",
                        "test_method": "Bench",
                        "eligibility": "calibration_only",
                    },
                }
            ]),
            encoding="utf-8",
        )

        res = evaluate_dataset(dataset_path=bench_file, offline=True, data_dir=custom_data)
        assert res["cases"][0]["hardware"] == f"{long_cpu_name} + {long_gpu_name}"
        assert long_cpu_name in res["cases"][0]["hardware"]
        assert long_gpu_name in res["cases"][0]["hardware"]

    def test_provenance_distinction_12_vs_7_and_active_holdout(self):
        eval_res = evaluate_dataset(dataset_path=DEFAULT_CALIBRATION_DATASET, offline=True)
        prov = eval_res["provenance_summary"]
        assert prov["total_cases"] == 19
        assert prov["provenanced_calibration_cases"] == 12
        assert prov["internal_calibration_anchors"] == 7
        assert prov["holdout_cases"] == 12
        assert prov["holdout_status"] == "ACTIVE — 12 independent holdout cases"

        expected_anchors = {"VAL-05", "VAL-06", "VAL-07", "VAL-13", "VAL-14", "VAL-16", "VAL-19"}
        actual_anchors = {c["id"] for c in eval_res["cases"] if c["provenance_class"] == PROVENANCE_INTERNAL_CALIBRATION_ANCHOR}
        actual_prov = {c["id"] for c in eval_res["cases"] if c["provenance_class"] == PROVENANCE_CALIBRATION_IN_SAMPLE}
        assert actual_anchors == expected_anchors
        assert len(actual_prov) == 12

        holdout = json.loads(DEFAULT_HOLDOUT_DATASET.read_text(encoding="utf-8"))
        assert len(holdout) == 12

    def test_evaluation_endpoint_matches_evaluator_and_ignores_stale_artifact(self, tmp_path, monkeypatch):
        temp_data = tmp_path / "data"
        shutil.copytree(BACKEND_DIR / "data", temp_data)

        # Plant a deliberately stale/poisoned evaluation_results.json on disk
        stale_payload = {
            "metadata": {"sample_size": 12, "engine_version": "STALE-OLD"},
            "metrics": {
                "average_fps": {"mae": 999.0, "rmse": 999.0, "mape": 99.99, "r2": 0.1111},
                "fps_1pct_low": {"mae": 999.0, "rmse": 999.0, "mape": 99.99, "r2": 0.1111},
            },
            "cases": [],
        }
        (temp_data / "evaluation_results.json").write_text(json.dumps(stale_payload), encoding="utf-8")

        eng = _make_sqlite_engine(tmp_path / "eval_api.db", enforce_fk=True)
        models.Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng, autocommit=False, autoflush=False)
        db = Session()
        try:
            app_main._seed_database_from_dir(db, temp_data, clean=True)
            monkeypatch.setattr(app_main, "DATA_DIR", temp_data)

            api_payload = app_main.get_evaluation_metrics(db=db)
            offline_eval = evaluate_dataset(
                dataset_path=temp_data / "calibration_dataset.json",
                offline=True,
                data_dir=temp_data,
                holdout_path=temp_data / "validation_holdout_dataset.json",
            )

            assert api_payload["metadata"]["sample_size"] == 19
            assert api_payload["metadata"]["sample_size"] == offline_eval["sample_size"]
            assert api_payload["provenance_summary"] == offline_eval["provenance_summary"]
            assert api_payload["metrics"]["average_fps"]["mae"] == offline_eval["avg_metrics"]["mae"]
            assert api_payload["metrics"]["average_fps"]["mape"] == offline_eval["avg_metrics"]["mape"]
            assert api_payload["metrics"]["average_fps"]["r2"] == offline_eval["avg_metrics"]["r2"]
            assert api_payload["metrics"]["fps_1pct_low"]["mae"] == offline_eval["low_metrics"]["mae"]
            assert api_payload["metrics"]["fps_1pct_low"]["mape"] == offline_eval["low_metrics"]["mape"]
            assert api_payload["metrics"]["fps_1pct_low"]["r2"] == offline_eval["low_metrics"]["r2"]
            assert [c["hardware"] for c in api_payload["cases"]] == [c["hardware"] for c in offline_eval["cases"]]
            assert api_payload["disclosures"]["holdout_status"] == "ACTIVE — 12 independent holdout cases"

            holdout_api_payload = app_main.get_holdout_evaluation_metrics(db=db)
            holdout_offline_eval = evaluate_dataset(
                dataset_path=temp_data / "validation_holdout_dataset.json",
                offline=True,
                data_dir=temp_data,
                holdout_path=temp_data / "validation_holdout_dataset.json",
            )
            assert holdout_api_payload["metadata"]["sample_size"] == 12
            assert holdout_api_payload["metadata"]["sample_size"] == holdout_offline_eval["sample_size"]
            assert holdout_api_payload["metrics"]["average_fps"]["mae"] == holdout_offline_eval["avg_metrics"]["mae"]
            assert holdout_api_payload["metrics"]["fps_1pct_low"]["mae"] == holdout_offline_eval["low_metrics"]["mae"]
            assert [c["id"] for c in holdout_api_payload["cases"]] == [c["id"] for c in holdout_offline_eval["cases"]]
        finally:
            db.close()
            eng.dispose()

    def test_empty_and_zero_variance_regression_metrics_return_none(self):
        empty = _compute_regression_metrics([], [])
        assert empty == {"mae": None, "rmse": None, "mape": None, "r2": None, "n": 0}

        zero_var = _compute_regression_metrics([60.0, 60.0, 60.0], [58.0, 62.0, 60.0])
        assert zero_var["n"] == 3
        assert zero_var["mae"] == 1.33
        assert zero_var["mape"] == 2.22
        assert zero_var["r2"] is None

        # Existing 19 calibration metrics remain exact
        live_19 = evaluate_dataset(dataset_path=DEFAULT_CALIBRATION_DATASET, offline=True)
        assert live_19["avg_metrics"] == {"mae": 30.32, "rmse": 50.4, "mape": 11.56, "r2": 0.9053, "n": 19}
        assert live_19["low_metrics"] == {"mae": 33.84, "rmse": 59.62, "mape": 17.54, "r2": 0.6703, "n": 19}
