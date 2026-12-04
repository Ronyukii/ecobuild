"""
backend/tests/test_catalog_seeder_isolation.py

Isolation and behavioral-parity tests for `app.catalog_seeder`:
1. Fresh-subprocess import isolation: importing `app.catalog_seeder` must NOT
   import `app.main`, `app.migrations`, `app.scraper`, `apscheduler`, or
   `playwright`, must NOT invoke `MetaData.create_all()`, and must NOT open a
   database connection at import time.
2. Compatibility alias & `/seed` endpoint wiring: `app.main._seed_database_from_dir`
   and `/seed` route remain bound to the extracted seeder with identical outputs.
3. Offline SQLite behavioral parity: full-catalog seeding (`clean=True`/`False`),
   provenance-only seeding + Run #2 idempotency + non-canonical invariance,
   missing-registry preservation, and atomic 422 rollback/no-wipe guarantees on
   invalid registries, invalid canonical FKs, and missing canonical DB rows.
"""

import copy
import json
import os
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Guarantee offline in-memory SQLite before importing app modules.
os.environ["SQLALCHEMY_DATABASE_URL"] = "sqlite:///:memory:"

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import catalog_seeder
from app import main as app_main
from app import models
from app.database import enable_sqlite_foreign_keys
from app.score_provenance import PROVENANCE_FILENAME, load_score_provenance_file

DATA_DIR = BACKEND_DIR / "data"

STAGE3A_GPU_CONFIDENCE = {
    "nv_rtx_4070": "MEDIUM",
    "nv_rtx_4060": "MEDIUM",
    "nv_rtx_4080_super": "HIGH",
    "nv_rtx_5080": "HIGH",
    "amd_rx_7800_xt": "HIGH",
    "intel_arc_b580": "MEDIUM",
    "nv_rtx_5090": "HIGH",
    "nv_rtx_5070_ti": "HIGH",
    "nv_rtx_5070": "HIGH",
    "nv_rtx_4090": "HIGH",
    "nv_rtx_4070_ti_super": "HIGH",
    "nv_rtx_4070_super": "HIGH",
    "nv_rtx_3060_ti": "HIGH",
    "nv_rtx_3060_12gb": "MEDIUM",
    "intel_arc_b570": "MEDIUM",
    "intel_arc_a750": "HIGH",
    "amd_rx_7900_xtx": "MEDIUM",
    "amd_rx_7900_gre": "HIGH",
    "amd_rx_7700_xt": "HIGH",
    "amd_rx_7600_xt": "MEDIUM",
    "amd_rx_7600": "HIGH",
    "amd_rx_6700_xt": "MEDIUM",
    "amd_rx_6600": "HIGH",
}

STAGE3B_CPU_CONFIDENCE = {
    "intel_i3_12100f": "HIGH",
    "intel_i3_13100f": "MEDIUM",
    "intel_i3_14100f": "MEDIUM",
    "intel_i5_12400f": "HIGH",
    "intel_i5_12600kf": "HIGH",
    "intel_i5_13400f": "HIGH",
    "intel_i5_13500": "MEDIUM",
    "intel_i5_13600kf": "HIGH",
    "intel_i5_14400f": "HIGH",
    "intel_i5_14600kf": "HIGH",
    "intel_i7_12700kf": "HIGH",
    "intel_i7_13700kf": "HIGH",
    "intel_i7_14700kf": "HIGH",
    "intel_i9_13900k": "HIGH",
    "intel_i9_14900k": "HIGH",
    "amd_ryzen_5_5500": "HIGH",
    "amd_ryzen_5_5600": "HIGH",
    "amd_ryzen_5_5600x": "HIGH",
    "amd_ryzen_7_5700x": "HIGH",
    "amd_ryzen_7_5700x3d": "MEDIUM",
    "amd_ryzen_7_5800x3d": "HIGH",
    "amd_ryzen_5_7500f": "HIGH",
    "amd_ryzen_5_7600": "HIGH",
    "amd_ryzen_5_7600x": "HIGH",
    "amd_ryzen_7_7700": "HIGH",
    "amd_ryzen_7_7700x": "HIGH",
    "amd_ryzen_7_7800x3d": "HIGH",
    "amd_ryzen_9_7900x3d": "HIGH",
    "amd_ryzen_9_7950x3d": "HIGH",
}

STAGE3B_ALL_MODEL_CONFIDENCE = {
    **STAGE3A_GPU_CONFIDENCE,
    **STAGE3B_CPU_CONFIDENCE,
}


def _make_sqlite_session(db_path: Path):
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    enable_sqlite_foreign_keys(eng)
    models.Base.metadata.create_all(bind=eng)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = SessionLocal()
    return eng, db


def _snapshot_canonical_models(db):
    cpu_rows = [
        (
            r.model_id,
            r.name,
            r.brand,
            r.architecture,
            r.socket,
            r.tdp_watts,
            r.base_score,
            r.pcie_gen,
            r.cores_total,
            r.threads_total,
            r.is_reference_only,
            r.score_status,
            r.score_confidence,
            r.active_benchmark_source_record_id,
        )
        for r in db.query(models.CPUModel).order_by(models.CPUModel.model_id).all()
    ]
    gpu_rows = [
        (
            r.model_id,
            r.name,
            r.brand,
            r.architecture,
            r.base_score,
            r.tdp_watts,
            r.vram_gb,
            r.bus_width_bits,
            r.pcie_gen,
            r.pcie_lanes,
            r.power_connector,
            r.min_pcie_cables,
            r.chipset_search_term,
            r.is_reference_only,
            r.score_status,
            r.score_confidence,
            r.active_benchmark_source_record_id,
        )
        for r in db.query(models.GPUModel).order_by(models.GPUModel.model_id).all()
    ]
    return {"cpu_model": cpu_rows, "gpu_model": gpu_rows}


def _snapshot_non_canonical_counts_and_prices(db):
    non_canonical_models = (
        ("cpu", models.CPU),
        ("gpu", models.GPU),
        ("motherboard", models.Motherboard),
        ("cooler", models.Cooler),
        ("case", models.Case),
        ("ram", models.RAM),
        ("storage", models.Storage),
        ("psu", models.PSU),
    )
    counts = {name: db.query(cls).count() for name, cls in non_canonical_models}
    prices = [
        (
            r.price_id,
            r.model_key,
            r.platform,
            str(r.price_rm),
            str(r.shipping_rm),
            r.is_available,
            r.sample_count,
            r.data_status,
        )
        for r in db.query(models.ScrapedPrice).order_by(models.ScrapedPrice.price_id).all()
    ]
    return {"counts": counts, "scraped_price": prices}


class TestCatalogSeederImportIsolation:
    def test_import_isolation_in_fresh_subprocess(self):
        env = os.environ.copy()
        # Unreachable PostgreSQL port: proves zero TCP/DB connection attempts on import
        env["SQLALCHEMY_DATABASE_URL"] = "postgresql+psycopg://nobody:bad@127.0.0.1:1/unreachable_db"
        existing_pypath = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = (
            f"{BACKEND_DIR}{os.pathsep}{existing_pypath}" if existing_pypath else str(BACKEND_DIR)
        )

        probe_script = "\n".join(
            [
                "import sys",
                "from sqlalchemy.schema import MetaData",
                "def _forbid_create_all(*args, **kwargs):",
                "    raise AssertionError('MetaData.create_all() must not run on catalog_seeder import')",
                "MetaData.create_all = _forbid_create_all",
                "import app.catalog_seeder as cs",
                "assert cs.seed_database_from_dir is cs._seed_database_from_dir",
                "forbidden_prefixes = ('app.main', 'app.migrations', 'app.scraper', 'apscheduler', 'playwright', 'uvicorn')",
                "leaked = sorted(m for m in sys.modules if any(m == p or m.startswith(p + '.') for p in forbidden_prefixes))",
                "assert not leaked, f'Forbidden startup modules imported: {leaked}'",
                "print('ISOLATION_OK')",
            ]
        )

        proc = subprocess.run(
            [sys.executable, "-c", probe_script],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, (
            f"Fresh subprocess import isolation failed (rc={proc.returncode}):\n"
            f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
        )
        assert "ISOLATION_OK" in proc.stdout

    def test_compatibility_alias_identity_and_seed_endpoint_wiring(self, tmp_path):
        assert catalog_seeder._seed_database_from_dir is catalog_seeder.seed_database_from_dir
        assert app_main._seed_database_from_dir is catalog_seeder.seed_database_from_dir

        # Verify FastAPI /seed POST route remains wired to seed_database_from_fixtures
        seed_routes = [
            route
            for route in app_main.app.routes
            if getattr(route, "path", None) == "/seed" and "POST" in getattr(route, "methods", set())
        ]
        assert len(seed_routes) == 1
        assert seed_routes[0].endpoint is app_main.seed_database_from_fixtures

        eng1, db1 = _make_sqlite_session(tmp_path / "via_endpoint.sqlite")
        eng2, db2 = _make_sqlite_session(tmp_path / "via_seeder.sqlite")
        try:
            endpoint_result = app_main.seed_database_from_fixtures(clean=False, db=db1)
            direct_result = catalog_seeder.seed_database_from_dir(
                db=db2, data_dir=app_main.DATA_DIR, clean=False
            )
            assert endpoint_result == direct_result
            assert endpoint_result["counts"]["cpu_models"] == 29
            assert endpoint_result["counts"]["gpu_models"] == 23
            assert endpoint_result["counts"]["score_provenance"] == 52
            assert _snapshot_canonical_models(db1) == _snapshot_canonical_models(db2)
            assert (
                _snapshot_non_canonical_counts_and_prices(db1)
                == _snapshot_non_canonical_counts_and_prices(db2)
            )
        finally:
            db1.close()
            db2.close()
            eng1.dispose()
            eng2.dispose()


class TestIsolatedSeederBehaviorParity:
    def test_full_catalog_seeding_clean_true_and_false(self, tmp_path):
        eng, db = _make_sqlite_session(tmp_path / "full_seed.sqlite")
        try:
            res_clean = catalog_seeder.seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=True)
            assert res_clean["message"] == "Catalog synced successfully!"
            assert res_clean["clean_wipe"] is True
            assert res_clean["counts"]["cpu_models"] == 29
            assert res_clean["counts"]["gpu_models"] == 23
            assert res_clean["counts"]["score_provenance"] == 52

            cpus = db.query(models.CPUModel).all()
            gpus = db.query(models.GPUModel).all()
            assert len(cpus) == 29
            assert len(gpus) == 23

            all_rows = cpus + gpus
            anchors = [r for r in all_rows if r.score_status == "ENGINE_ANCHOR_UNDOCUMENTED"]
            provisional = [r for r in all_rows if r.score_status == "PROVISIONAL"]
            legacy = [r for r in all_rows if r.score_status == "LEGACY_UNVERIFIED"]
            assert anchors == []
            assert {r.model_id: r.score_confidence for r in provisional} == STAGE3B_ALL_MODEL_CONFIDENCE
            rtx_4070 = next(r for r in gpus if r.model_id == "nv_rtx_4070")
            assert rtx_4070.score_status == "PROVISIONAL"
            assert rtx_4070.base_score == 18000
            r7_7800x3d = next(r for r in cpus if r.model_id == "amd_ryzen_7_7800x3d")
            assert r7_7800x3d.score_status == "PROVISIONAL"
            assert r7_7800x3d.base_score == 42000
            assert len(legacy) == 0
            assert all(r.score_confidence is None for r in anchors + legacy)
            assert all(r.active_benchmark_source_record_id is None for r in all_rows)

            snap_after_clean = _snapshot_canonical_models(db)
            res_upsert = catalog_seeder.seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=False)
            assert res_upsert["clean_wipe"] is False
            assert res_upsert["counts"] == res_clean["counts"]
            assert _snapshot_canonical_models(db) == snap_after_clean
        finally:
            db.close()
            eng.dispose()

    def test_provenance_only_seeding_idempotency_and_invariance(self, tmp_path):
        no_prov_dir = tmp_path / "no_prov_fixtures"
        shutil.copytree(
            DATA_DIR,
            no_prov_dir,
            ignore=shutil.ignore_patterns(PROVENANCE_FILENAME, "__pycache__"),
        )
        prov_only_dir = tmp_path / "prov_only"
        prov_only_dir.mkdir()
        shutil.copy2(DATA_DIR / PROVENANCE_FILENAME, prov_only_dir / PROVENANCE_FILENAME)

        eng, db = _make_sqlite_session(tmp_path / "prov_only.sqlite")
        try:
            catalog_seeder.seed_database_from_dir(db=db, data_dir=no_prov_dir, clean=True)
            db.add(
                models.ScrapedPrice(
                    model_key="nv_rtx_4060",
                    platform="lazada",
                    price_rm=Decimal("1399.00"),
                    shipping_rm=Decimal("0.00"),
                    is_available=True,
                    sample_count=3,
                    data_status="LIVE",
                )
            )
            db.commit()

            pre_canonical_specs = {
                "cpu": [r[:-3] for r in _snapshot_canonical_models(db)["cpu_model"]],
                "gpu": [r[:-3] for r in _snapshot_canonical_models(db)["gpu_model"]],
            }
            pre_non_canonical = _snapshot_non_canonical_counts_and_prices(db)

            # Run #1: provenance-only population
            res1 = catalog_seeder.seed_database_from_dir(db=db, data_dir=prov_only_dir, clean=False)
            assert res1 == {
                "message": "Catalog synced successfully!",
                "clean_wipe": False,
                "counts": {"score_provenance": 52},
            }

            db.expire_all()
            post_run1_canonical = _snapshot_canonical_models(db)
            assert {
                "cpu": [r[:-3] for r in post_run1_canonical["cpu_model"]],
                "gpu": [r[:-3] for r in post_run1_canonical["gpu_model"]],
            } == pre_canonical_specs
            assert _snapshot_non_canonical_counts_and_prices(db) == pre_non_canonical

            all_models = db.query(models.CPUModel).all() + db.query(models.GPUModel).all()
            provisional_models = [r for r in all_models if r.score_status == "PROVISIONAL"]
            assert sum(1 for r in all_models if r.score_status == "ENGINE_ANCHOR_UNDOCUMENTED") == 0
            assert {r.model_id: r.score_confidence for r in provisional_models} == STAGE3B_ALL_MODEL_CONFIDENCE
            assert sum(1 for r in all_models if r.score_status == "LEGACY_UNVERIFIED") == 0
            assert all(
                r.score_confidence is None
                for r in all_models
                if r.score_status != "PROVISIONAL"
            )
            assert all(r.active_benchmark_source_record_id is None for r in all_models)

            # Run #2: idempotency check
            res2 = catalog_seeder.seed_database_from_dir(db=db, data_dir=prov_only_dir, clean=False)
            assert res2 == res1
            db.expire_all()
            assert _snapshot_canonical_models(db) == post_run1_canonical
            assert _snapshot_non_canonical_counts_and_prices(db) == pre_non_canonical
        finally:
            db.close()
            eng.dispose()

    def test_missing_registry_preserves_existing_metadata(self, tmp_path):
        no_prov_dir = tmp_path / "no_prov_fixtures"
        shutil.copytree(
            DATA_DIR,
            no_prov_dir,
            ignore=shutil.ignore_patterns(PROVENANCE_FILENAME, "__pycache__"),
        )

        eng, db = _make_sqlite_session(tmp_path / "preserve_meta.sqlite")
        try:
            catalog_seeder.seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=True)
            rtx4060 = db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4060").first()
            rtx4060.score_status = "PROVISIONAL"
            rtx4060.score_confidence = "LOW"
            rtx4060.active_benchmark_source_record_id = "obs_preserve_isolation_01"
            db.commit()

            res = catalog_seeder.seed_database_from_dir(db=db, data_dir=no_prov_dir, clean=False)
            assert "score_provenance" not in res["counts"]

            db.expire_all()
            rtx4060_after = db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4060").first()
            assert rtx4060_after.score_status == "PROVISIONAL"
            assert rtx4060_after.score_confidence == "LOW"
            assert rtx4060_after.active_benchmark_source_record_id == "obs_preserve_isolation_01"
        finally:
            db.close()
            eng.dispose()

    def test_invalid_registry_rejected_atomically_for_clean_false_and_true(self, tmp_path):
        eng, db = _make_sqlite_session(tmp_path / "invalid_reg.sqlite")
        try:
            catalog_seeder.seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=True)
            baseline_canonical = _snapshot_canonical_models(db)
            baseline_other = _snapshot_non_canonical_counts_and_prices(db)

            bad_dir = tmp_path / "bad_reg_dir"
            shutil.copytree(DATA_DIR, bad_dir, ignore=shutil.ignore_patterns("__pycache__"))
            bad_reg = copy.deepcopy(load_score_provenance_file(bad_dir / PROVENANCE_FILENAME))
            for rec in bad_reg["records"]:
                if rec["canonical_model_id"] == "nv_rtx_4060":
                    rec["current_base_score"] = 99999
                    break
            (bad_dir / PROVENANCE_FILENAME).write_text(json.dumps(bad_reg), encoding="utf-8")

            for clean_flag in (False, True):
                with pytest.raises(HTTPException) as exc_info:
                    catalog_seeder.seed_database_from_dir(db=db, data_dir=bad_dir, clean=clean_flag)
                assert exc_info.value.status_code == 422

            db.expire_all()
            assert _snapshot_canonical_models(db) == baseline_canonical
            assert _snapshot_non_canonical_counts_and_prices(db) == baseline_other
        finally:
            db.close()
            eng.dispose()

    def test_invalid_canonical_reference_rejected_without_destructive_changes(self, tmp_path):
        eng, db = _make_sqlite_session(tmp_path / "invalid_fk.sqlite")
        try:
            catalog_seeder.seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=True)
            baseline_canonical = _snapshot_canonical_models(db)
            baseline_other = _snapshot_non_canonical_counts_and_prices(db)

            bad_fk_dir = tmp_path / "bad_fk_dir"
            shutil.copytree(DATA_DIR, bad_fk_dir, ignore=shutil.ignore_patterns("__pycache__"))
            gpus_payload = json.loads((bad_fk_dir / "gpus.json").read_text(encoding="utf-8"))
            gpus_payload[0]["model_id"] = "nonexistent_gpu_model_id"
            (bad_fk_dir / "gpus.json").write_text(json.dumps(gpus_payload), encoding="utf-8")

            for clean_flag in (False, True):
                with pytest.raises(HTTPException) as exc_info:
                    catalog_seeder.seed_database_from_dir(db=db, data_dir=bad_fk_dir, clean=clean_flag)
                assert exc_info.value.status_code == 422
                assert "invalid_references" in exc_info.value.detail

            db.expire_all()
            assert _snapshot_canonical_models(db) == baseline_canonical
            assert _snapshot_non_canonical_counts_and_prices(db) == baseline_other
        finally:
            db.close()
            eng.dispose()

    def test_missing_canonical_db_row_rejected_without_partial_writes(self, tmp_path):
        eng, db = _make_sqlite_session(tmp_path / "missing_canon_row.sqlite")
        try:
            catalog_seeder.seed_database_from_dir(db=db, data_dir=DATA_DIR, clean=True)

            # Remove one GPU canonical model + dependents and set marker on one CPU model
            db.query(models.GPU).filter(models.GPU.model_id == "nv_rtx_4060").delete()
            db.query(models.GPUModel).filter(models.GPUModel.model_id == "nv_rtx_4060").delete()
            marker_cpu = db.query(models.CPUModel).filter(models.CPUModel.model_id == "intel_i5_12400f").first()
            marker_cpu.score_status = "PROVISIONAL"
            marker_cpu.score_confidence = "LOW"
            db.commit()

            prov_only_dir = tmp_path / "prov_only_missing_row"
            prov_only_dir.mkdir()
            shutil.copy2(DATA_DIR / PROVENANCE_FILENAME, prov_only_dir / PROVENANCE_FILENAME)

            with pytest.raises(HTTPException) as exc_info:
                catalog_seeder.seed_database_from_dir(db=db, data_dir=prov_only_dir, clean=False)
            assert exc_info.value.status_code == 422
            assert "nv_rtx_4060" in str(exc_info.value.detail)

            db.expire_all()
            after_cpu = db.query(models.CPUModel).filter(models.CPUModel.model_id == "intel_i5_12400f").first()
            assert after_cpu.score_status == "PROVISIONAL"
            assert after_cpu.score_confidence == "LOW"
        finally:
            db.close()
            eng.dispose()
