"""
backend/app/catalog_seeder.py — Isolated Catalog & Score Provenance Seeder.

Provides `seed_database_from_dir` (and compatibility alias `_seed_database_from_dir`)
without importing `app.main`, running `Base.metadata.create_all()`, executing schema
migrations, or starting FastAPI, APScheduler, or Playwright scraping pipelines.
"""

import json
import logging
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import models
from .score_provenance import (
    ScoreProvenanceValidationError,
    load_and_validate_score_provenance,
)

logger = logging.getLogger(__name__)


def seed_database_from_dir(db: Session, data_dir: Path, clean: bool = False) -> dict:
    """
    Validates canonical model referential integrity first, seeds canonical parent
    tables before dependent products, and safely upserts fixtures without silent coercion.
    """
    fixtures = [
        ("cpu_models.json", models.CPUModel, "model_id"),
        ("gpu_models.json", models.GPUModel, "model_id"),
        ("cpus.json", models.CPU, "cpu_id"),
        ("gpus.json", models.GPU, "gpu_id"),
        ("motherboards.json", models.Motherboard, "mobo_id"),
        ("coolers.json", models.Cooler, "cooler_id"),
        ("cases.json", models.Case, "case_id"),
        ("rams.json", models.RAM, "ram_id"),
        ("storages.json", models.Storage, "storage_id"),
        ("psus.json", models.PSU, "psu_id"),
    ]

    loaded_fixtures = {}
    for filename, _model_cls, _id_attr in fixtures:
        filepath = data_dir / filename
        if filepath.exists():
            with open(filepath, "r", encoding="utf-8") as f:
                loaded_fixtures[filename] = json.load(f)

    # 1. Load & validate canonical CPU/GPU model identities BEFORE modifying database state
    valid_cpu_model_ids = {
        item["model_id"]
        for item in loaded_fixtures.get("cpu_models.json", [])
        if item.get("model_id")
    }
    valid_gpu_model_ids = {
        item["model_id"]
        for item in loaded_fixtures.get("gpu_models.json", [])
        if item.get("model_id")
    }
    if not clean:
        if "cpu_models.json" not in loaded_fixtures:
            valid_cpu_model_ids.update(r[0] for r in db.query(models.CPUModel.model_id).all())
        if "gpu_models.json" not in loaded_fixtures:
            valid_gpu_model_ids.update(r[0] for r in db.query(models.GPUModel.model_id).all())

    invalid_references = []
    for cpu_item in loaded_fixtures.get("cpus.json", []):
        cpu_id = cpu_item.get("cpu_id")
        model_id = cpu_item.get("model_id")
        if not model_id or model_id not in valid_cpu_model_ids:
            invalid_references.append({
                "category": "CPU",
                "product_id": cpu_id,
                "model_id": model_id,
            })

    for gpu_item in loaded_fixtures.get("gpus.json", []):
        gpu_id = gpu_item.get("gpu_id")
        model_id = gpu_item.get("model_id")
        if not model_id or model_id not in valid_gpu_model_ids:
            invalid_references.append({
                "category": "GPU",
                "product_id": gpu_id,
                "model_id": model_id,
            })

    if invalid_references:
        summary = ", ".join(
            f"{ref['category']} '{ref['product_id']}' -> unknown model_id '{ref['model_id']}'"
            for ref in invalid_references
        )
        raise HTTPException(
            status_code=422,
            detail={
                "message": f"Catalog referential integrity validation failed: {summary}",
                "invalid_references": invalid_references,
            },
        )

    # 1b. Validate optional score provenance registry BEFORE modifying database state
    cpu_fixture = loaded_fixtures.get("cpu_models.json")
    gpu_fixture = loaded_fixtures.get("gpu_models.json")
    if clean:
        cpu_models_for_prov = list(cpu_fixture or [])
        gpu_models_for_prov = list(gpu_fixture or [])
    else:
        fixture_cpu_ids = {
            item.get("model_id")
            for item in (cpu_fixture or [])
            if isinstance(item, dict) and isinstance(item.get("model_id"), str)
        }
        fixture_gpu_ids = {
            item.get("model_id")
            for item in (gpu_fixture or [])
            if isinstance(item, dict) and isinstance(item.get("model_id"), str)
        }
        cpu_models_for_prov = list(cpu_fixture or []) + [
            row for row in db.query(models.CPUModel).all() if row.model_id not in fixture_cpu_ids
        ]
        gpu_models_for_prov = list(gpu_fixture or []) + [
            row for row in db.query(models.GPUModel).all() if row.model_id not in fixture_gpu_ids
        ]

    try:
        provenance_map = load_and_validate_score_provenance(
            data_dir=data_dir,
            cpu_models=cpu_models_for_prov,
            gpu_models=gpu_models_for_prov,
        )
    except ScoreProvenanceValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "message": str(exc),
                "errors": exc.errors,
            },
        )

    # 2. Clean in child-before-parent order so FK constraints are respected
    if clean:
        for _, model_cls, _ in reversed(fixtures):
            db.query(model_cls).delete()
        db.query(models.ScrapedPrice).delete()
        db.commit()

    counts = {}
    provenance_columns = (
        "score_status",
        "score_confidence",
        "active_benchmark_source_record_id",
    )

    # 3. Seed parent canonical models first and flush before dependent products
    for filename, model_cls, id_attr in fixtures:
        if filename not in loaded_fixtures:
            filepath = data_dir / filename
            logger.warning("[Seeder Warning] Fixture not found: %s", filepath)
            continue

        items = loaded_fixtures[filename]
        valid_columns = {c.name for c in model_cls.__table__.columns}
        is_canonical_model_fixture = filename in ("cpu_models.json", "gpu_models.json")
        synced_count = 0

        for item in items:
            # Keep only columns defined in ORM schema without fabricating missing values
            filtered_item = {k: v for k, v in item.items() if k in valid_columns}
            if is_canonical_model_fixture:
                # Never overwrite provenance metadata directly from hardware fixtures;
                # Step 3b applies validated registry metadata when present and preserves
                # existing DB metadata when the provenance registry is absent.
                for prov_col in provenance_columns:
                    filtered_item.pop(prov_col, None)

            existing = db.query(model_cls).filter(getattr(model_cls, id_attr) == filtered_item[id_attr]).first()
            if existing:
                for k, v in filtered_item.items():
                    setattr(existing, k, v)
            else:
                db.add(model_cls(**filtered_item))
            synced_count += 1

        if is_canonical_model_fixture:
            db.flush()

        counts[filename.replace(".json", "")] = synced_count

    # 3b. Dedicated canonical provenance metadata update (independent of fixture file presence)
    if provenance_map is not None:
        canonical_cls_by_category = {
            "CPU": models.CPUModel,
            "GPU": models.GPUModel,
        }
        missing_canonical_models = []
        canonical_updates = []
        for (prov_category, canonical_model_id), prov_meta in provenance_map.items():
            target_cls = canonical_cls_by_category[prov_category]
            target_row = (
                db.query(target_cls)
                .filter(target_cls.model_id == canonical_model_id)
                .first()
            )
            if target_row is None:
                missing_canonical_models.append(
                    {"category": prov_category, "model_id": canonical_model_id}
                )
                continue
            canonical_updates.append((target_row, prov_meta))

        if missing_canonical_models:
            db.rollback()
            missing_summary = ", ".join(
                f"{m['category']} '{m['model_id']}'" for m in missing_canonical_models
            )
            raise HTTPException(
                status_code=422,
                detail={
                    "message": (
                        "Cannot apply score provenance; missing canonical database "
                        f"record(s): {missing_summary}"
                    ),
                    "missing_canonical_models": missing_canonical_models,
                },
            )

        for target_row, prov_meta in canonical_updates:
            target_row.score_status = prov_meta["score_status"]
            target_row.score_confidence = prov_meta["score_confidence"]
            target_row.active_benchmark_source_record_id = prov_meta[
                "active_benchmark_source_record_id"
            ]
        counts["score_provenance"] = len(canonical_updates)

    db.commit()
    return {
        "message": "Catalog synced successfully!",
        "clean_wipe": clean,
        "counts": counts,
    }


_seed_database_from_dir = seed_database_from_dir
